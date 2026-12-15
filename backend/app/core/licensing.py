"""
Sabah Brifingi AI — Asimetrik Kriptografik (Ed25519) Lisanslama ve Donanım Doğrulama Modülü
Windows MachineGuid ve donanım kimliği parmak izi ile tek bilgisayar yetkilendirmesi sağlar.
Özel imzalama anahtarı YALNIZCA üretici tarafında tutulur; istemci uygulamada yalnızca açık anahtar (public key) bulunur.
"""

import os
import sys
import json
import hmac
import math
import base64
import hashlib
import platform
import uuid
import urllib.parse
from pathlib import Path
from datetime import datetime, date, timedelta
from typing import Dict, Any, Optional, Tuple

from cryptography.hazmat.primitives.asymmetric import ed25519
from cryptography.hazmat.primitives import serialization
from cryptography.exceptions import InvalidSignature

from backend.app.core.config import STORAGE_DIR

# Üretici iletişim & deneme süresi politikası
VENDOR_SUPPORT_EMAIL = os.environ.get("SBAI_VENDOR_EMAIL", "guneyerdemir@gmail.com")
VENDOR_LEAD_WEBHOOK_URL = os.environ.get("SBAI_LEAD_WEBHOOK_URL", "")
TRIAL_DURATION_DAYS = 15
RESTRICTED_FEATURES_ON_EXPIRED_TRIAL = (
    "excel_upload",
    "pdf_export",
    "ai_analysis",
    "folder_watcher",
)

# Üretici Açık Doğrulama Anahtarı (Ed25519 Public Key - Hex)
# Gizli imzalama anahtarı istemciye ASLA dahil edilmez.
VENDOR_PUBLIC_KEY_HEX = os.environ.get(
    "SBAI_LICENSE_PUBLIC_KEY",
    "24004ced67cc86bdff8351b3ec1a0b5e019765ab9db7505bdc36ed5460278358"
)

_HWID_SALT = "SABAH_BRIFINGI_AI_HWID_ED25519_V2"


def get_hardware_raw_id() -> str:
    """Windows Registry MachineGuid ve sistem özelliklerinden tekil donanım parmak izi üretir."""
    raw_parts = []

    # 1. Windows MachineGuid
    if sys.platform.startswith("win"):
        try:
            import winreg
            key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Cryptography")
            guid, _ = winreg.QueryValueEx(key, "MachineGuid")
            if guid:
                raw_parts.append(str(guid).strip())
        except Exception:
            pass

    # 2. MAC Adresi (Node)
    try:
        node = uuid.getnode()
        raw_parts.append(str(node))
    except Exception:
        pass

    # 3. Bilgisayar Adı ve Donanım Mimarisi
    raw_parts.append(platform.node())
    raw_parts.append(platform.machine())

    combined = "|".join(raw_parts) + _HWID_SALT
    return hashlib.sha256(combined.encode("utf-8")).hexdigest()


def get_formatted_hardware_id() -> str:
    """Kullanıcıya gösterilecek 16 karakterlik donanım kimliği: SB-XXXX-YYYY-ZZZZ-WWWW"""
    raw = get_hardware_raw_id()
    s = raw[:16].upper()
    return f"SB-{s[0:4]}-{s[4:8]}-{s[8:12]}-{s[12:16]}"


def canonical_payload_bytes(payload: Dict[str, Any]) -> bytes:
    """İmzalama ve doğrulama için tutarlı, sıralı JSON baytları üretir."""
    clean = {k: v for k, v in payload.items() if k != "signature"}
    return json.dumps(clean, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def get_public_key() -> ed25519.Ed25519PublicKey:
    """Hex formatındaki açık anahtarı Ed25519PublicKey nesnesine dönüştürür."""
    pub_bytes = bytes.fromhex(VENDOR_PUBLIC_KEY_HEX)
    return ed25519.Ed25519PublicKey.from_public_bytes(pub_bytes)


def verify_license_signature(license_data: Dict[str, Any]) -> bool:
    """Lisans verisinin üzerindeki Ed25519 imzasını açık anahtarla doğrular."""
    sig_hex = license_data.get("signature")
    if not sig_hex or not isinstance(sig_hex, str):
        return False

    try:
        sig_bytes = bytes.fromhex(sig_hex)
        data_bytes = canonical_payload_bytes(license_data)
        pub_key = get_public_key()
        pub_key.verify(sig_bytes, data_bytes)
        return True
    except (InvalidSignature, ValueError, Exception):
        return False


def encode_license_token(payload: Dict[str, Any]) -> str:
    """İmzalı lisans verisini tek satırlık base64 aktivasyon anahtarına dönüştürür."""
    data_json = json.dumps(payload, ensure_ascii=False)
    b64 = base64.urlsafe_b64encode(data_json.encode("utf-8")).decode("utf-8")
    return f"SBAI-LIC-{b64}"


def decode_license_token(token: str) -> Optional[Dict[str, Any]]:
    """Tek satırlık SBAI-LIC-... aktivasyon anahtarını JSON sözlüğe çevirir."""
    clean = token.strip()
    if clean.startswith("SBAI-LIC-"):
        clean = clean[len("SBAI-LIC-"):]
    try:
        json_bytes = base64.urlsafe_b64decode(clean.encode("utf-8"))
        return json.loads(json_bytes.decode("utf-8"))
    except Exception:
        # Doğrudan JSON formatında girilmiş olabilir
        try:
            return json.loads(token)
        except Exception:
            return None


def verify_license_key(formatted_hw_id: str, license_key_or_token: str) -> Dict[str, Any]:
    """
    Lisans anahtarının / token'ının asimetrik imzasını, donanım eşleşmesini ve geçerlilik süresini denetler.
    Hiçbir sabit master anahtar veya bypass kabul edilmez.
    """
    if not license_key_or_token:
        return {"valid": False, "phase2_unlocked": False, "error": "Lisans anahtarı boş olamaz."}

    data = decode_license_token(license_key_or_token)
    if not data or not isinstance(data, dict):
        return {"valid": False, "phase2_unlocked": False, "error": "Geçersiz lisans formatı veya bozuk anahtar verisi."}

    # 1. Kriptografik İmza Doğrulaması (Ed25519 Asimetrik)
    if not verify_license_signature(data):
        return {"valid": False, "phase2_unlocked": False, "error": "Lisans imzası geçersiz veya değiştirilmiş (Yetkisiz müdahale)."}

    # 2. Donanım Kimliği Denetimi
    lic_hwid = str(data.get("hardware_id", "")).strip().upper()
    req_hwid = formatted_hw_id.strip().upper()
    if lic_hwid != req_hwid:
        return {
            "valid": False,
            "phase2_unlocked": False,
            "error": f"Lisans bu bilgisayara ait değil (Lisans HWID: {lic_hwid}, Cihaz: {req_hwid})."
        }

    # 3. Son Geçerlilik Tarihi Denetimi
    expires_at = data.get("expires_at", "LIFETIME")
    if expires_at and expires_at != "LIFETIME":
        try:
            exp_date = datetime.strptime(expires_at, "%Y-%m-%d").date()
            if date.today() > exp_date:
                return {
                    "valid": False,
                    "phase2_unlocked": False,
                    "error": f"Lisans süresi dolmuştur (Son geçerlilik: {expires_at})."
                }
        except Exception:
            return {"valid": False, "phase2_unlocked": False, "error": "Lisans son geçerlilik tarihi formatı geçersiz."}

    tier = data.get("tier", "STANDART (FAZ 1)")
    p2 = bool(data.get("phase2_unlocked", False))
    return {
        "valid": True,
        "phase2_unlocked": p2,
        "tier": tier,
        "client_name": data.get("client_name", "Lisanslı Müşteri"),
        "license_data": data,
        "error": None
    }


def get_license_file_path(storage_dir: Optional[Path] = None) -> Path:
    """Lisans dosyasının kaydedileceği yerel yol."""
    base = Path(storage_dir) if storage_dir is not None else STORAGE_DIR
    return base / "license.lic"


def get_trial_file_path(storage_dir: Optional[Path] = None) -> Path:
    """15 günlük deneme ve müşteri kayıt dosyasının yerel yolu."""
    base = Path(storage_dir) if storage_dir is not None else STORAGE_DIR
    return base / "trial_state.json"


def _compute_trial_hmac(data: Dict[str, Any], hw_id: str) -> str:
    """Deneme dosyasında tarih/süre kurcalamasını engellemek için cihaza bağlı HMAC-SHA256 üretir."""
    clean = {k: v for k, v in data.items() if k != "integrity_hmac"}
    canonical = json.dumps(clean, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    key = f"{_HWID_SALT}:{hw_id.strip().upper()}:TRIAL_V1".encode("utf-8")
    return hmac.new(key, canonical, hashlib.sha256).hexdigest()


def build_lead_contact_payload(
    company_name: str,
    contact_name: str,
    phone: str,
    email: str,
    request_type: str = "15_GUNLUK_DENEME_BASLANGICI",
    hw_id: Optional[str] = None
) -> Dict[str, Any]:
    """Satıcıya (guneyerdemir@gmail.com) iletilecek standart müşteri/lisans talep paketini oluşturur."""
    device_id = (hw_id or get_formatted_hardware_id()).strip().upper()
    now_str = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S UTC")

    body_text = (
        f"Sabah Brifingi AI — Yeni Kurulum / Lisans Talebi\n"
        f"==================================================\n"
        f"Talep Türü       : {request_type}\n"
        f"Firma Adı        : {company_name.strip()}\n"
        f"Yetkili Adı      : {contact_name.strip()}\n"
        f"Telefon          : {phone.strip()}\n"
        f"E-posta          : {email.strip()}\n"
        f"Donanım Kimliği  : {device_id}\n"
        f"Tarih (UTC)      : {now_str}\n"
        f"==================================================\n"
    )
    subject = f"Sabah Brifingi AI — {request_type} ({company_name.strip()})"
    mailto_url = (
        f"mailto:{VENDOR_SUPPORT_EMAIL}"
        f"?subject={urllib.parse.quote(subject)}"
        f"&body={urllib.parse.quote(body_text)}"
    )

    return {
        "request_type": request_type,
        "company_name": company_name.strip(),
        "contact_name": contact_name.strip(),
        "phone": phone.strip(),
        "email": email.strip(),
        "hardware_id": device_id,
        "requested_at": now_str,
        "support_email": VENDOR_SUPPORT_EMAIL,
        "formatted_text": body_text,
        "mailto_url": mailto_url,
    }


def send_lead_notification(
    registration_payload: Dict[str, Any],
    webhook_url: Optional[str] = None
) -> Dict[str, Any]:
    """
    Müşteri/lisans talep bilgilerini yapılandırılmış HTTPS webhook üzerinden satıcıya iletir.
    Webhook tanımlı değilse veya internet yoksa çevrimdışı/mailto yedek bilgisi döner.
    """
    target_url = (webhook_url or os.environ.get("SBAI_LEAD_WEBHOOK_URL") or VENDOR_LEAD_WEBHOOK_URL or "").strip()
    if target_url and target_url.startswith(("https://", "http://")):
        try:
            import httpx
            outbound = {
                "request_type": registration_payload.get("request_type"),
                "company_name": registration_payload.get("company_name"),
                "contact_name": registration_payload.get("contact_name"),
                "phone": registration_payload.get("phone"),
                "email": registration_payload.get("email"),
                "hardware_id": registration_payload.get("hardware_id"),
                "requested_at": registration_payload.get("requested_at"),
                "support_email": VENDOR_SUPPORT_EMAIL,
            }
            with httpx.Client(timeout=5.0) as client:
                resp = client.post(target_url, json=outbound)
                if 200 <= resp.status_code < 300:
                    return {
                        "delivered_via": "WEBHOOK",
                        "success": True,
                        "status_code": resp.status_code,
                        "support_email": VENDOR_SUPPORT_EMAIL,
                        "mailto_url": registration_payload.get("mailto_url", ""),
                        "formatted_text": registration_payload.get("formatted_text", ""),
                    }
        except Exception as exc:
            return {
                "delivered_via": "OFFLINE_FALLBACK",
                "success": False,
                "error": str(exc),
                "support_email": VENDOR_SUPPORT_EMAIL,
                "mailto_url": registration_payload.get("mailto_url", ""),
                "formatted_text": registration_payload.get("formatted_text", ""),
            }

    return {
        "delivered_via": "MAILTO_READY",
        "success": True,
        "support_email": VENDOR_SUPPORT_EMAIL,
        "mailto_url": registration_payload.get("mailto_url", ""),
        "formatted_text": registration_payload.get("formatted_text", ""),
    }


def start_trial_registration(
    company_name: str,
    contact_name: str,
    phone: str,
    email: str,
    kvkk_accepted: bool = True,
    storage_dir: Optional[Path] = None,
    now: Optional[datetime] = None,
    webhook_url: Optional[str] = None
) -> Dict[str, Any]:
    """
    İlk kurulumda şifre/donanım kodu istemeden 15 günlük deneme sürümünü başlatır
    ve firma/yetkili bilgilerini cihaza bağlı bütünlük imzasıyla kaydeder.
    Aynı cihazda daha önce başlatılmış denemenin bitiş tarihini sıfırlamaz.
    """
    c_name = (company_name or "").strip()
    p_name = (contact_name or "").strip()
    tel = (phone or "").strip()
    mail = (email or "").strip()

    if len(c_name) < 2:
        raise ValueError("Lütfen geçerli bir Firma Adı giriniz.")
    if len(p_name) < 2:
        raise ValueError("Lütfen Yetkili Adı Soyadı bilgisini giriniz.")
    if len(tel) < 7:
        raise ValueError("Lütfen geçerli bir Telefon Numarası giriniz.")
    if "@" not in mail or "." not in mail.split("@")[-1]:
        raise ValueError("Lütfen geçerli bir E-posta adresi giriniz.")
    if not kvkk_accepted:
        raise ValueError("Devam edebilmek için iletişim ve aydınlatma onayını işaretlemeniz gerekmektedir.")

    hw_id = get_formatted_hardware_id()
    now_dt = now or datetime.utcnow()
    trial_file = get_trial_file_path(storage_dir)
    trial_file.parent.mkdir(parents=True, exist_ok=True)

    # Eğer bu cihazda zaten geçerli bir deneme kaydı varsa başlangıç/bitiş tarihini KORU (süre sıfırlama engeli)
    started_at = now_dt
    expires_at = now_dt + timedelta(days=TRIAL_DURATION_DAYS)
    if trial_file.exists():
        try:
            existing = json.loads(trial_file.read_text(encoding="utf-8"))
            if existing.get("hardware_id") == hw_id and existing.get("started_at") and existing.get("expires_at"):
                started_at = datetime.fromisoformat(existing["started_at"])
                expires_at = datetime.fromisoformat(existing["expires_at"])
        except Exception:
            pass

    trial_data: Dict[str, Any] = {
        "hardware_id": hw_id,
        "company_name": c_name,
        "contact_name": p_name,
        "phone": tel,
        "email": mail,
        "kvkk_accepted": True,
        "trial_days": TRIAL_DURATION_DAYS,
        "started_at": started_at.isoformat(),
        "expires_at": expires_at.isoformat(),
        "last_seen_at": max(now_dt, started_at).isoformat(),
    }
    trial_data["integrity_hmac"] = _compute_trial_hmac(trial_data, hw_id)
    trial_file.write_text(json.dumps(trial_data, indent=2, ensure_ascii=False), encoding="utf-8")

    lead_payload = build_lead_contact_payload(
        company_name=c_name,
        contact_name=p_name,
        phone=tel,
        email=mail,
        request_type="15_GUNLUK_DENEME_BASLANGICI",
        hw_id=hw_id
    )
    delivery = send_lead_notification(lead_payload, webhook_url=webhook_url)

    status_info = get_trial_status(storage_dir=storage_dir, now=now_dt)
    return {
        **status_info,
        "lead_payload": lead_payload,
        "notification": delivery,
    }


def get_trial_status(
    storage_dir: Optional[Path] = None,
    now: Optional[datetime] = None
) -> Dict[str, Any]:
    """Mevcut 15 günlük deneme sürümünün durumunu, kalan gününü ve kurcalama kontrolünü döner."""
    hw_id = get_formatted_hardware_id()
    now_dt = now or datetime.utcnow()
    trial_file = get_trial_file_path(storage_dir)

    if not trial_file.exists():
        return {
            "status": "NOT_STARTED",
            "trial_active": False,
            "days_remaining": TRIAL_DURATION_DAYS,
            "started_at": None,
            "expires_at": None,
            "registration": None,
            "hardware_id": hw_id,
            "error": None,
        }

    try:
        data = json.loads(trial_file.read_text(encoding="utf-8"))
    except Exception as exc:
        return {
            "status": "TRIAL_TAMPERED",
            "trial_active": False,
            "days_remaining": 0,
            "started_at": None,
            "expires_at": None,
            "registration": None,
            "hardware_id": hw_id,
            "error": f"Deneme dosyası okunamadı: {exc}",
        }

    registration = {
        "company_name": data.get("company_name", ""),
        "contact_name": data.get("contact_name", ""),
        "phone": data.get("phone", ""),
        "email": data.get("email", ""),
    }

    # Bütünlük (HMAC) ve cihaz kimliği doğrulaması
    stored_hmac = str(data.get("integrity_hmac", ""))
    expected_hmac = _compute_trial_hmac(data, hw_id)
    if data.get("hardware_id") != hw_id or not hmac.compare_digest(stored_hmac, expected_hmac):
        return {
            "status": "TRIAL_TAMPERED",
            "trial_active": False,
            "days_remaining": 0,
            "started_at": data.get("started_at"),
            "expires_at": data.get("expires_at"),
            "registration": registration,
            "hardware_id": hw_id,
            "error": "Deneme süresi kaydı doğrulama hatası (farklı cihaz veya müdahale tespit edildi).",
        }

    try:
        started_at = datetime.fromisoformat(data["started_at"])
        expires_at = datetime.fromisoformat(data["expires_at"])
        last_seen_at = datetime.fromisoformat(data.get("last_seen_at") or data["started_at"])
    except Exception:
        return {
            "status": "TRIAL_TAMPERED",
            "trial_active": False,
            "days_remaining": 0,
            "started_at": None,
            "expires_at": None,
            "registration": registration,
            "hardware_id": hw_id,
            "error": "Deneme tarih bilgisi geçersiz.",
        }

    # Sistem saatini geriye alma koruması (1 saatten fazla geriye alınmışsa)
    if now_dt < last_seen_at - timedelta(hours=1):
        return {
            "status": "CLOCK_TAMPERED",
            "trial_active": False,
            "days_remaining": 0,
            "started_at": started_at.isoformat(),
            "expires_at": expires_at.isoformat(),
            "registration": registration,
            "hardware_id": hw_id,
            "error": "Sistem saatinde geriye alma tespit edildi. Lütfen saatinizi düzeltin veya lisans anahtarı girin.",
        }

    # Son görülme zamanını ileri taşı
    if now_dt > last_seen_at:
        data["last_seen_at"] = now_dt.isoformat()
        data["integrity_hmac"] = _compute_trial_hmac(data, hw_id)
        try:
            trial_file.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        except Exception:
            pass

    remaining_seconds = (expires_at - now_dt).total_seconds()
    if remaining_seconds > 0:
        days_rem = max(1, int(math.ceil(remaining_seconds / 86400.0)))
        return {
            "status": "TRIAL_ACTIVE",
            "trial_active": True,
            "days_remaining": days_rem,
            "started_at": started_at.isoformat(),
            "expires_at": expires_at.isoformat(),
            "registration": registration,
            "hardware_id": hw_id,
            "error": None,
        }

    return {
        "status": "TRIAL_EXPIRED",
        "trial_active": False,
        "days_remaining": 0,
        "started_at": started_at.isoformat(),
        "expires_at": expires_at.isoformat(),
        "registration": registration,
        "hardware_id": hw_id,
        "error": f"{TRIAL_DURATION_DAYS} günlük ücretsiz deneme süreniz dolmuştur.",
    }


def save_license(
    license_key_or_token: str,
    client_name: str = "Lisanslı Müşteri",
    storage_dir: Optional[Path] = None
) -> bool:
    """Geçerli imzalı lisansı doğrular ve yerel depolamaya kaydeder."""
    hw_id = get_formatted_hardware_id()
    verification = verify_license_key(hw_id, license_key_or_token)
    if not verification["valid"]:
        return False

    lic_data = verification["license_data"]
    lic_file = get_license_file_path(storage_dir)
    lic_file.parent.mkdir(parents=True, exist_ok=True)
    try:
        with open(lic_file, "w", encoding="utf-8") as f:
            json.dump(lic_data, f, indent=2, ensure_ascii=False)
        return True
    except Exception:
        return False


def check_current_license(storage_dir: Optional[Path] = None) -> Dict[str, Any]:
    """Mevcut bilgisayardaki kayıtlı lisans dosyasının geçerliliğini denetler."""
    hw_id = get_formatted_hardware_id()
    lic_file = get_license_file_path(storage_dir)

    if not lic_file.exists():
        return {
            "is_licensed": False,
            "hardware_id": hw_id,
            "phase2_unlocked": False,
            "tier": "LİSANSSIZ",
            "error": "Lisans dosyası bulunamadı. Lütfen cihazı yetkilendiriniz."
        }

    try:
        with open(lic_file, "r", encoding="utf-8") as f:
            data = json.load(f)

        token = encode_license_token(data)
        verification = verify_license_key(hw_id, token)

        if verification["valid"]:
            return {
                "is_licensed": True,
                "hardware_id": hw_id,
                "phase2_unlocked": verification["phase2_unlocked"],
                "tier": verification["tier"],
                "client_name": verification.get("client_name", "Yetkili Müşteri"),
                "error": None
            }
        else:
            return {
                "is_licensed": False,
                "hardware_id": hw_id,
                "phase2_unlocked": False,
                "tier": "GEÇERSİZ",
                "error": verification["error"]
            }
    except Exception as e:
        return {
            "is_licensed": False,
            "hardware_id": hw_id,
            "phase2_unlocked": False,
            "tier": "OKUMA HATASI",
            "error": f"Lisans dosyası okunamadı: {str(e)}"
        }


def get_effective_access_state(
    storage_dir: Optional[Path] = None,
    now: Optional[datetime] = None
) -> Dict[str, Any]:
    """
    Uygulama başlangıcı ve özellik kısıtlamaları için tek doğruluk kaynağı:
    - LICENSED: Tam sürüm, kısıtlama yok.
    - TRIAL_ACTIVE: 15 günlük deneme aktif, tüm özellikler açık.
    - TRIAL_EXPIRED: Süre doldu (veya müdahale); salt okunur görüntüleme açık,
      yeni veri yükleme / PDF / AI / otomatik klasör izleme devre dışı.
    - REGISTRATION_REQUIRED: İlk kurulum — firma & yetkili bilgisi alıp 15 günlük denemeyi başlatır.
    """
    lic = check_current_license(storage_dir=storage_dir)
    trial = get_trial_status(storage_dir=storage_dir, now=now)

    if lic.get("is_licensed"):
        return {
            "mode": "LICENSED",
            "is_licensed": True,
            "can_launch": True,
            "restricted_mode": False,
            "restricted_features": [],
            "days_remaining": None,
            "tier": lic.get("tier", "STANDART"),
            "client_name": lic.get("client_name", "Yetkili Müşteri"),
            "hardware_id": lic["hardware_id"],
            "registration": trial.get("registration"),
            "support_email": VENDOR_SUPPORT_EMAIL,
            "warning_message": None,
        }

    if trial["status"] == "TRIAL_ACTIVE":
        return {
            "mode": "TRIAL_ACTIVE",
            "is_licensed": False,
            "can_launch": True,
            "restricted_mode": False,
            "restricted_features": [],
            "days_remaining": trial["days_remaining"],
            "expires_at": trial["expires_at"],
            "tier": f"15 GÜNLÜK DENEME ({trial['days_remaining']} gün kaldı)",
            "client_name": (trial.get("registration") or {}).get("company_name") or "Deneme Kullanıcısı",
            "hardware_id": trial["hardware_id"],
            "registration": trial.get("registration"),
            "support_email": VENDOR_SUPPORT_EMAIL,
            "warning_message": None,
        }

    if trial["status"] in ("TRIAL_EXPIRED", "TRIAL_TAMPERED", "CLOCK_TAMPERED"):
        return {
            "mode": "TRIAL_EXPIRED",
            "is_licensed": False,
            "can_launch": True,
            "restricted_mode": True,
            "restricted_features": list(RESTRICTED_FEATURES_ON_EXPIRED_TRIAL),
            "days_remaining": 0,
            "expires_at": trial.get("expires_at"),
            "tier": "DENEME SÜRESİ DOLDU (KISITLI MOD)",
            "client_name": (trial.get("registration") or {}).get("company_name") or "Deneme Kullanıcısı",
            "hardware_id": trial["hardware_id"],
            "registration": trial.get("registration"),
            "support_email": VENDOR_SUPPORT_EMAIL,
            "warning_message": (
                f"{TRIAL_DURATION_DAYS} günlük deneme süreniz dolmuştur. "
                "Mevcut verilerinizi salt okunur görüntüleyebilirsiniz; ancak yeni Excel/CSV yükleme, "
                "A4 PDF raporu oluşturma, AI değerlendirme ve otomatik klasör izleme devre dışı bırakılmıştır. "
                f"Tam sürümü etkinleştirmek için {VENDOR_SUPPORT_EMAIL} adresinden lisans anahtarınızı talep ediniz."
            ),
        }

    return {
        "mode": "REGISTRATION_REQUIRED",
        "is_licensed": False,
        "can_launch": False,
        "restricted_mode": False,
        "restricted_features": [],
        "days_remaining": TRIAL_DURATION_DAYS,
        "expires_at": None,
        "tier": "İLK KURULUM",
        "client_name": "",
        "hardware_id": lic["hardware_id"],
        "registration": None,
        "support_email": VENDOR_SUPPORT_EMAIL,
        "warning_message": None,
    }


def is_feature_allowed(feature_key: str, access_state: Optional[Dict[str, Any]] = None) -> bool:
    """Belirtilen özelliğin aktif lisans/deneme durumuna göre kullanılabilir olup olmadığını döner."""
    state = access_state if access_state is not None else get_effective_access_state()
    if state.get("mode") in ("LICENSED", "TRIAL_ACTIVE"):
        return True
    return feature_key not in set(state.get("restricted_features") or RESTRICTED_FEATURES_ON_EXPIRED_TRIAL)
