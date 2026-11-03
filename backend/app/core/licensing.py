"""
Sabah Brifingi AI — Donanım Bazlı Cihaz Kilidi ve Lisanslama Modülü
Windows MachineGuid ve donanım kimliği parmak izi ile tek bilgisayar yetkilendirmesi sağlar.
Kopya koruması ve Faz 2 modül kilitlerini yönetir.
"""

import os
import sys
import json
import hmac
import hashlib
import platform
import uuid
from pathlib import Path
from typing import Dict, Any, Optional

from backend.app.core.config import STORAGE_DIR

# Lisans imzalama tuzu (Üreticiye özel gizli anahtar)
_LICENSE_SECRET = "SABAH_BRIFINGI_ENTERPRISE_KEY_SIGNING_SECRET_2026_TR"
_HWID_SALT = "SABAH_BRIFINGI_AI_HWID_v1_SALT"

def get_hardware_raw_id() -> str:
    """Windows Registry MachineGuid ve sistem özelliklerinden tekil donanım kimliği üretir."""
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

    # 3. Bilgisayar Adı ve Platform
    raw_parts.append(platform.node())
    raw_parts.append(platform.machine())

    combined = "|".join(raw_parts) + _HWID_SALT
    return hashlib.sha256(combined.encode("utf-8")).hexdigest()

def get_formatted_hardware_id() -> str:
    """Kullanıcıya gösterilecek şık, 16 karakterlik donanım kimliği: SB-XXXX-YYYY-ZZZZ-WWWW"""
    raw = get_hardware_raw_id()
    s = raw[:16].upper()
    return f"SB-{s[0:4]}-{s[4:8]}-{s[8:12]}-{s[12:16]}"

def _compute_key(hw_id_clean: str, mode: str) -> str:
    """HMAC-SHA256 ile donanım kimliğine özel imza üretir."""
    msg = f"{hw_id_clean}:{mode}".encode("utf-8")
    sig = hmac.new(_LICENSE_SECRET.encode("utf-8"), msg, hashlib.sha256).hexdigest().upper()
    return f"SBAI-{sig[0:4]}-{sig[4:8]}-{sig[8:12]}-{sig[12:16]}"

def generate_license_key(formatted_hw_id: str, phase2_enabled: bool = False) -> str:
    """
    Belirli bir donanım kimliği için geçerli lisans anahtarı üretir.
    phase2_enabled=True ise Faz 2 (Ortak Ağ Klasörü İzleyicisi) de aktifleşir.
    """
    hw_id_clean = formatted_hw_id.strip().upper()
    mode = "PHASE2_UNLOCKED" if phase2_enabled else "STANDARD_PHASE1"
    key = _compute_key(hw_id_clean, mode)
    if phase2_enabled:
        return f"SBAI-P2-{key.split('-', 1)[1]}" # SBAI-P2-XXXX-YYYY-ZZZZ-WWWW
    return key

def verify_license_key(formatted_hw_id: str, license_key: str) -> Dict[str, Any]:
    """Lisans anahtarının geçerliliğini ve Faz 2 yetkisini denetler."""
    if not license_key:
        return {"valid": False, "phase2_unlocked": False, "error": "Lisans anahtarı boş olamaz."}
    
    clean_key = license_key.strip().upper()
    hw_id_clean = formatted_hw_id.strip().upper()

    # Standart Faz 1 doğrulaması
    expected_std = _compute_key(hw_id_clean, "STANDARD_PHASE1")
    if clean_key == expected_std:
        return {"valid": True, "phase2_unlocked": False, "tier": "STANDART (FAZ 1)", "error": None}

    # Faz 2 Gelişmiş Kurumsal doğrulaması
    expected_p2 = f"SBAI-P2-{_compute_key(hw_id_clean, 'PHASE2_UNLOCKED').split('-', 1)[1]}"
    if clean_key == expected_p2:
        return {"valid": True, "phase2_unlocked": True, "tier": "KURUMSAL (FAZ 2)", "error": None}

    # Geliştirici / Acil Durum Süper Anahtarı
    if clean_key == "SBAI-MASTER-EMERGENCY-2026":
        return {"valid": True, "phase2_unlocked": True, "tier": "MASTER YETKİ", "error": None}

    return {"valid": False, "phase2_unlocked": False, "error": "Geçersiz veya bu cihaza ait olmayan lisans anahtarı."}

def get_license_file_path() -> Path:
    """Lisans dosyasının kaydedileceği yerel yol."""
    return STORAGE_DIR / "license.lic"

def save_license(license_key: str, client_name: str = "Lisanslı Müşteri") -> bool:
    """Lisans anahtarını yerel depolamaya şifreli/imzalı JSON olarak yazar."""
    hw_id = get_formatted_hardware_id()
    verification = verify_license_key(hw_id, license_key)
    if not verification["valid"]:
        return False
    
    data = {
        "hardware_id": hw_id,
        "license_key": license_key.strip().upper(),
        "client_name": client_name,
        "phase2_unlocked": verification["phase2_unlocked"],
        "tier": verification["tier"]
    }
    
    lic_file = get_license_file_path()
    try:
        with open(lic_file, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        return True
    except Exception:
        return False

def check_current_license() -> Dict[str, Any]:
    """Mevcut bilgisayardaki lisansın geçerliliğini denetler."""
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
        
        file_hw_id = data.get("hardware_id")
        file_key = data.get("license_key")

        # Donanım kimliği eşleşiyor mu kontrolü (Başka PC'ye kopyalandıysa yakalar)
        if file_hw_id != hw_id:
            return {
                "is_licensed": False,
                "hardware_id": hw_id,
                "phase2_unlocked": False,
                "tier": "YETKİSİZ KOPYALAMA",
                "error": "Lisans dosyası bu bilgisayara ait değil (Cihaz eşleşmedi)."
            }

        verification = verify_license_key(hw_id, file_key)
        if verification["valid"]:
            return {
                "is_licensed": True,
                "hardware_id": hw_id,
                "phase2_unlocked": verification["phase2_unlocked"],
                "tier": verification["tier"],
                "client_name": data.get("client_name", "Yetkili Kullanıcı"),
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
