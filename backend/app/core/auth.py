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
import logging
from datetime import datetime, timedelta
from typing import Optional, List, Dict, Any
from pydantic import BaseModel

from fastapi import Depends, HTTPException, Header, Query, status
from sqlalchemy.orm import Session

from backend.app.core.config import settings
from backend.app.models.base import get_db
from backend.app.models.retail import RetailUser, RetailTenant, Branch

security_logger = logging.getLogger("sabahbrifingi.security.audit")


def log_security_violation(
    event_type: str,
    user: Optional["AuthenticatedUser"] = None,
    details: Optional[Dict[str, Any]] = None
) -> None:
    """Yetkisiz erişim ve izolasyon ihlali girişimlerini denetlenebilir formatta loglar."""
    payload = {
        "event": event_type,
        "user_id": user.id if user else "ANONYMOUS",
        "username": user.username if user else "ANONYMOUS",
        "tenant_id": user.tenant_id if user else None,
        "role": user.role if user else None,
        "details": details or {}
    }
    security_logger.warning("SECURITY_AUDIT_VIOLATION | %s", json.dumps(payload, ensure_ascii=False, default=str))


class TokenPayload(BaseModel):
    user_id: str
    tenant_id: str
    username: str
    role: str
    exp: int
    authorized_branch_ids: Optional[List[str]] = None


class AuthenticatedUser(BaseModel):
    id: str
    tenant_id: str
    username: str
    full_name: str
    role: str
    branch_id: Optional[str] = None
    authorized_branch_ids: Optional[List[str]] = None

    @property
    def user_id(self) -> str:
        """current_user.user_id ve AuthenticatedUser.id arasındaki uyuşmazlığı gideren uyumluluk özelliği."""
        return self.id

    def get_authorized_branch_ids(self) -> Optional[List[str]]:
        """
        Kullanıcının yetkili olduğu şube kimliklerini döner.
        None -> HQ / kiracı genelinde tüm aktif şubelere yetkili.
        List[str] -> Yalnızca belirtilen şubelere erişim yetkili.
        """
        if self.authorized_branch_ids is not None:
            combined: List[str] = []
            for bid in self.authorized_branch_ids:
                if bid and bid not in combined:
                    combined.append(bid)
            if self.branch_id and self.branch_id not in combined:
                combined.append(self.branch_id)
            return combined
        if self.branch_id:
            return [self.branch_id]
        return None

    def is_branch_authorized(self, branch_id: str) -> bool:
        """Kullanıcının hedef şubeye erişim yetkisi olup olmadığını doğrular."""
        allowed = self.get_authorized_branch_ids()
        if allowed is None:
            return True
        return branch_id in allowed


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
    expires_minutes: int = 1440,
    authorized_branch_ids: Optional[List[str]] = None
) -> str:
    """HMAC-SHA256 ile imzalı kompakt JWT/erişim token'ı üretir."""
    exp = int((datetime.utcnow() + timedelta(minutes=expires_minutes)).timestamp())
    header = {"alg": "HS256", "typ": "JWT"}
    payload: Dict[str, Any] = {
        "user_id": user_id,
        "tenant_id": tenant_id,
        "username": username,
        "role": role,
        "exp": exp
    }
    if authorized_branch_ids is not None:
        payload["authorized_branch_ids"] = list(authorized_branch_ids)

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

        # Sunucu imzalı çoklu şube yetkisi varsa yalnızca kullanıcının kendi tenant'ındaki şubeleri kabul et
        verified_branches: Optional[List[str]] = None
        if payload.authorized_branch_ids is not None:
            valid_rows = db.query(Branch.id).filter(
                Branch.tenant_id == user.tenant_id,
                Branch.id.in_(payload.authorized_branch_ids),
                Branch.is_active == True
            ).all()
            verified_branches = [r[0] for r in valid_rows]
            if user.branch_id and user.branch_id not in verified_branches:
                verified_branches.append(user.branch_id)

        return AuthenticatedUser(
            id=user.id,
            tenant_id=user.tenant_id,
            username=user.username,
            full_name=user.full_name,
            role=user.role,
            branch_id=user.branch_id,
            authorized_branch_ids=verified_branches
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
    Eksik tenant_id varsayılan olarak reddedilir.
    İstemciden `tenant_id` gönderilmişse, doğrulanmış kullanıcının tenant_id'si ile birebir eşleşmek ZORUNDADIR.
    Farklı bir kiracının verisine erişim teşebbüsleri kesinlikle 403 Forbidden ile engellenir ve loglanır.
    """
    if not current_user.tenant_id or not current_user.tenant_id.strip():
        log_security_violation(
            "MISSING_TENANT_ID",
            user=current_user,
            details={"client_tenant_id": client_tenant_id}
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Güvenlik İhlali: Eksik işletme (tenant) kimliği ile hassas işlem yapılamaz."
        )

    if client_tenant_id is not None and client_tenant_id.strip() != current_user.tenant_id.strip():
        log_security_violation(
            "CROSS_TENANT_ACCESS_ATTEMPT",
            user=current_user,
            details={"requested_tenant_id": client_tenant_id}
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Güvenlik İhlali: Farklı bir işletmenin ({client_tenant_id}) verisine erişim yetkiniz bulunmamaktadır."
        )
    return current_user.tenant_id.strip()


def assert_branch_access(
    current_user: AuthenticatedUser,
    branch_id: Optional[str],
    action: str = "branch_access",
    require_branch_id: bool = True
) -> Optional[str]:
    """
    Şube bazlı erişim kontrol kapısı.
    - `require_branch_id=True` iken eksik/boş branch_id varsayılan olarak 403 ile reddedilir.
    - Kullanıcının yetkili şubeleri dışındaki şube erişimleri 403 ile engellenir ve denetim loguna yazılır.
    """
    cleaned = (branch_id or "").strip() if branch_id is not None else ""
    if not cleaned:
        if require_branch_id:
            log_security_violation(
                "MISSING_BRANCH_ID",
                user=current_user,
                details={"action": action}
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Güvenlik İhlali: Eksik şube kimliği (branch_id) ile hassas işlem yapılamaz."
            )
        return None

    if not current_user.is_branch_authorized(cleaned):
        allowed = current_user.get_authorized_branch_ids()
        log_security_violation(
            "UNAUTHORIZED_BRANCH_ACCESS",
            user=current_user,
            details={"action": action, "requested_branch_id": cleaned, "authorized_branches": allowed}
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Yetkisiz şube: '{cleaned}' şubesi için yetkiniz bulunmamaktadır."
        )
    return cleaned


def require_roles(allowed_roles: List[str]):
    """Rol tabanlı erişim kontrol bağımlılığı üretir. OWNER her zaman ADMIN ve MANAGER yetkilerini kapsar."""
    effective_roles = set(allowed_roles)
    if "ADMIN" in effective_roles or "MANAGER" in effective_roles:
        effective_roles.add("OWNER")

    def role_checker(current_user: AuthenticatedUser = Depends(get_current_user)):
        if current_user.role not in effective_roles:
            log_security_violation(
                "UNAUTHORIZED_ROLE_ACCESS",
                user=current_user,
                details={"required_roles": allowed_roles}
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Bu işlem için yetkiniz yetersizdir. Gerekli Roller: {', '.join(allowed_roles)}"
            )
        return current_user
    return role_checker

