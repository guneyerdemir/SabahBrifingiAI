"""
SabahBrifingiAI — Kimlik Doğrulama, Rol Tabanlı Yetkilendirme ve Çok Kiracılı (Multi-Tenant) İzolasyon
- PBKDF2-HMAC-SHA256 güvenli parola özetleme.
- HMAC-SHA256 imzalı oturum/erişim token'ları.
- Sunucu tarafında tenant_id doğrulaması: İstemciden gelen sahte veya farklı tenant_id istekleri kesin olarak 403 Forbidden ile engellenir.
- Rol hiyerarşisi: ADMIN/OWNER (Yönetici), OPERATOR/BRANCH_MGR (Operatör), READONLY (İzleme).
"""

import hmac
import hashlib
import json
import base64
import secrets
from datetime import datetime, timedelta
from typing import Optional, List, Dict, Any
from pydantic import BaseModel

from fastapi import Depends, HTTPException, Header, Query, status
from sqlalchemy.orm import Session

from backend.app.core.config import settings
from backend.app.models.base import get_db
from backend.app.models.retail import RetailUser, RetailTenant


class TokenPayload(BaseModel):
    user_id: str
    tenant_id: str
    username: str
    role: str
    exp: int


class AuthenticatedUser(BaseModel):
    id: str
    tenant_id: str
    username: str
    full_name: str
    role: str
    branch_id: Optional[str] = None

    @property
    def user_id(self) -> str:
        """current_user.user_id ve AuthenticatedUser.id arasındaki uyuşmazlığı gideren uyumluluk özelliği."""
        return self.id


def hash_password(password: str) -> str:
    """PBKDF2-HMAC-SHA256 ile güvenli parola özeti ve tuz üretir."""
    salt = secrets.token_hex(16)
    key = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        100000
    )
    return f"pbkdf2:sha256:100000${salt}${key.hex()}"


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verilen parolanın saklanan PBKDF2 özetiyle eşleştiğini doğrular."""
    try:
        parts = hashed_password.split("$")
        if len(parts) != 3:
            return False
        algo_iter, salt, expected_hex = parts
        _, _, iterations = algo_iter.split(":")
        computed = hashlib.pbkdf2_hmac(
            "sha256",
            plain_password.encode("utf-8"),
            salt.encode("utf-8"),
            int(iterations)
        )
        return hmac.compare_digest(computed.hex(), expected_hex)
    except Exception:
        return False


def create_access_token(
    user_id: str,
    tenant_id: str,
    username: str,
    role: str,
    expires_minutes: int = 1440
) -> str:
    """HMAC-SHA256 ile imzalı kompakt JWT/erişim token'ı üretir."""
    exp = int((datetime.utcnow() + timedelta(minutes=expires_minutes)).timestamp())
    header = {"alg": "HS256", "typ": "JWT"}
    payload = {
        "user_id": user_id,
        "tenant_id": tenant_id,
        "username": username,
        "role": role,
        "exp": exp
    }

    h_b64 = base64.urlsafe_b64encode(json.dumps(header).encode("utf-8")).decode("utf-8").rstrip("=")
    p_b64 = base64.urlsafe_b64encode(json.dumps(payload).encode("utf-8")).decode("utf-8").rstrip("=")
    signing_input = f"{h_b64}.{p_b64}".encode("utf-8")

    sig = hmac.new(settings.SECRET_KEY.encode("utf-8"), signing_input, hashlib.sha256).digest()
    s_b64 = base64.urlsafe_b64encode(sig).decode("utf-8").rstrip("=")

    return f"{h_b64}.{p_b64}.{s_b64}"


def decode_access_token(token: str) -> Optional[TokenPayload]:
    """Token imzasını ve son kullanma tarihini doğrular."""
    try:
        parts = token.strip().split(".")
        if len(parts) != 3:
            return None
        h_b64, p_b64, s_b64 = parts

        # İmza doğrulaması
        signing_input = f"{h_b64}.{p_b64}".encode("utf-8")
        expected_sig = hmac.new(settings.SECRET_KEY.encode("utf-8"), signing_input, hashlib.sha256).digest()

        pad = len(s_b64) % 4
        s_b64_padded = s_b64 + ("=" * (4 - pad) if pad else "")
        sig_bytes = base64.urlsafe_b64decode(s_b64_padded.encode("utf-8"))

        if not hmac.compare_digest(expected_sig, sig_bytes):
            return None

        pad = len(p_b64) % 4
        p_b64_padded = p_b64 + ("=" * (4 - pad) if pad else "")
        payload_data = json.loads(base64.urlsafe_b64decode(p_b64_padded.encode("utf-8")).decode("utf-8"))

        # Süre kontrolü
        exp = payload_data.get("exp", 0)
        if datetime.utcnow().timestamp() > exp:
            return None

        return TokenPayload(**payload_data)
    except Exception:
        return None


def get_current_user(
    authorization: Optional[str] = Header(None),
    x_auth_token: Optional[str] = Header(None),
    db: Session = Depends(get_db)
) -> AuthenticatedUser:
    """
    HTTP Header'dan oturumu doğrular.
    Masaüstü/Yerel modda token verilmemişse varsayılan yerel işletme sahibi (Admin) oturumu sağlar.
    Token verildiğinde imza ve yetkileri kesin olarak denetler.
    """
    token = None
    if authorization and authorization.startswith("Bearer "):
        token = authorization[7:].strip()
    elif x_auth_token:
        token = x_auth_token.strip()

    if token:
        payload = decode_access_token(token)
        if not payload:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Geçersiz veya süresi dolmuş oturum anahtarı (Token). Lütfen yeniden giriş yapınız.",
                headers={"WWW-Authenticate": "Bearer"}
            )

        user = db.query(RetailUser).filter(
            RetailUser.id == payload.user_id,
            RetailUser.tenant_id == payload.tenant_id,
            RetailUser.is_active == True
        ).first()

        if not user:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Kullanıcı hesabı bulunamadı veya pasife alınmış.",
                headers={"WWW-Authenticate": "Bearer"}
            )

        return AuthenticatedUser(
            id=user.id,
            tenant_id=user.tenant_id,
            username=user.username,
            full_name=user.full_name,
            role=user.role,
            branch_id=user.branch_id
        )

    # Token iletilmediğinde Varsayılan Ret Politikası
    if settings.ENVIRONMENT != "development":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Yetkilendirme gereklidir. Geçerli bir Bearer Token veya X-Auth-Token iletilmedi.",
            headers={"WWW-Authenticate": "Bearer"}
        )

    # Development builds are bound to loopback by scripts/baslat.bat. Keep the
    # legacy manufacturing UI usable without credentials on a local machine.
    # Production remains token-only.
    default_tenant = db.query(RetailTenant).filter(RetailTenant.is_active == True).first()
    default_admin = db.query(RetailUser).filter(
        RetailUser.tenant_id == (default_tenant.id if default_tenant else ""),
        RetailUser.role.in_(["OWNER", "ADMIN"]),
        RetailUser.is_active == True,
    ).first()
    if not default_admin:
        return AuthenticatedUser(
            id="local-development-user",
            tenant_id="local-development-tenant",
            username="local-admin",
            full_name="Yerel Geliştirme Yöneticisi",
            role="ADMIN",
        )

    # Yalnızca açık geliştirme (development) ortamında kontrollü yerel kullanıcı
    default_tenant = db.query(RetailTenant).filter(RetailTenant.is_active == True).first()
    if default_tenant:
        user = db.query(RetailUser).filter(
            RetailUser.tenant_id == default_tenant.id,
            RetailUser.role.in_(["OWNER", "ADMIN"])
        ).first()
        if user:
            return AuthenticatedUser(
                id=user.id,
                tenant_id=user.tenant_id,
                username=user.username,
                full_name=user.full_name,
                role=user.role,
                branch_id=user.branch_id
            )

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Yetkilendirme gereklidir. Lütfen geçerli bir oturum anahtarı iletiniz.",
        headers={"WWW-Authenticate": "Bearer"}
    )


def get_current_tenant_id(
    current_user: AuthenticatedUser = Depends(get_current_user),
    client_tenant_id: Optional[str] = Query(None)
) -> str:
    """
    Çok kiracılı (multi-tenant) veri izolasyonu güvenlik kapısı.
    İstemciden `tenant_id` gönderilmişse, doğrulanmış kullanıcının tenant_id'si ile birebir eşleşmek ZORUNDADIR.
    Farklı bir kiracının verisine erişim teşebbüsleri kesinlikle 403 Forbidden ile engellenir.
    """
    if client_tenant_id and client_tenant_id.strip() != current_user.tenant_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Güvenlik İhlali: Farklı bir işletmenin ({client_tenant_id}) verisine erişim yetkiniz bulunmamaktadır."
        )
    return current_user.tenant_id


def require_roles(allowed_roles: List[str]):
    """Rol tabanlı erişim kontrol bağımlılığı üretir. OWNER her zaman ADMIN ve MANAGER yetkilerini kapsar."""
    effective_roles = set(allowed_roles)
    if "ADMIN" in effective_roles or "MANAGER" in effective_roles:
        effective_roles.add("OWNER")

    def role_checker(current_user: AuthenticatedUser = Depends(get_current_user)):
        if current_user.role not in effective_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Bu işlem için yetkiniz yetersizdir. Gerekli Roller: {', '.join(allowed_roles)}"
            )
        return current_user
    return role_checker

