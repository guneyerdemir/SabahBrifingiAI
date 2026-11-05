"""
Sabah Brifingi AI — Asimetrik Kriptografik (Ed25519) Lisanslama ve Donanım Doğrulama Modülü
Windows MachineGuid ve donanım kimliği parmak izi ile tek bilgisayar yetkilendirmesi sağlar.
Özel imzalama anahtarı YALNIZCA üretici tarafında tutulur; istemci uygulamada yalnızca açık anahtar (public key) bulunur.
"""

import os
import sys
import json
import base64
import hashlib
import platform
import uuid
from pathlib import Path
from datetime import datetime, date
from typing import Dict, Any, Optional

from cryptography.hazmat.primitives.asymmetric import ed25519
from cryptography.hazmat.primitives import serialization
from cryptography.exceptions import InvalidSignature

from backend.app.core.config import STORAGE_DIR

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


def get_license_file_path() -> Path:
    """Lisans dosyasının kaydedileceği yerel yol."""
    return STORAGE_DIR / "license.lic"


def save_license(license_key_or_token: str, client_name: str = "Lisanslı Müşteri") -> bool:
    """Geçerli imzalı lisansı doğrular ve yerel depolamaya kaydeder."""
    hw_id = get_formatted_hardware_id()
    verification = verify_license_key(hw_id, license_key_or_token)
    if not verification["valid"]:
        return False

    lic_data = verification["license_data"]
    lic_file = get_license_file_path()
    try:
        with open(lic_file, "w", encoding="utf-8") as f:
            json.dump(lic_data, f, indent=2, ensure_ascii=False)
        return True
    except Exception:
        return False


def check_current_license() -> Dict[str, Any]:
    """Mevcut bilgisayardaki kayıtlı lisans dosyasının geçerliliğini denetler."""
    hw_id = get_formatted_hardware_id()
    lic_file = get_license_file_path()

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
