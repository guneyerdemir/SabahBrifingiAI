"""
Sabah Brifingi AI — Asimetrik Lisanslama Güvenlik Testleri
Asimetrik Ed25519 imza doğrulaması, sahtecilik koruması, donanım kimliği izolasyonu
ve yetkisiz bypass engellemesini denetler.
"""

import json
from datetime import date, timedelta
from backend.app.core.licensing import (
    get_formatted_hardware_id,
    verify_license_key,
    verify_license_signature,
    decode_license_token,
    encode_license_token
)
from scripts.lisans_uretici import sign_license


def test_valid_ed25519_license():
    """Geçerli imzalı lisansın başarıyla doğrulanmasını test eder."""
    hwid = get_formatted_hardware_id()
    token = sign_license(hwid, "Firma A.Ş.", "KURUMSAL (FAZ 2)", phase2_unlocked=True)
    res = verify_license_key(hwid, token)

    assert res["valid"] is True
    assert res["phase2_unlocked"] is True
    assert res["tier"] == "KURUMSAL (FAZ 2)"
    assert res["error"] is None


def test_wrong_hardware_id_rejected():
    """Farklı bir cihaza ait lisans anahtarının reddedilmesini test eder."""
    current_hwid = get_formatted_hardware_id()
    other_hwid = "SB-AAAA-BBBB-CCCC-DDDD"
    token = sign_license(other_hwid, "Başka Firma", "STANDART (FAZ 1)", phase2_unlocked=False)
    res = verify_license_key(current_hwid, token)

    assert res["valid"] is False
    assert "bu bilgisayara ait değil" in res["error"]


def test_tampered_payload_rejected():
    """Lisans içeriği değiştirildiğinde imza doğrulamasının başarısız olmasını test eder."""
    hwid = get_formatted_hardware_id()
    token = sign_license(hwid, "Firma Test", "STANDART (FAZ 1)", phase2_unlocked=False)
    data = decode_license_token(token)

    # Sahtecilik: standart lisansı kurumsala yükseltme girişimi
    data["phase2_unlocked"] = True
    tampered_token = encode_license_token(data)

    res = verify_license_key(hwid, tampered_token)
    assert res["valid"] is False
    assert "Lisans imzası geçersiz" in res["error"]


def test_expired_license_rejected():
    """Süresi dolmuş lisansın reddedilmesini test eder."""
    hwid = get_formatted_hardware_id()
    yesterday = (date.today() - timedelta(days=1)).strftime("%Y-%m-%d")
    token = sign_license(hwid, "Süresi Dolan Firma", "STANDART (FAZ 1)", expires_at=yesterday)

    res = verify_license_key(hwid, token)
    assert res["valid"] is False
    assert "süresi dolmuştur" in res["error"]


def test_emergency_master_key_bypass_eliminated():
    """Eski sabit bypass/master anahtarların artık kabul edilmediğini doğrular."""
    hwid = get_formatted_hardware_id()
    res = verify_license_key(hwid, "SBAI-MASTER-EMERGENCY-2026")
    assert res["valid"] is False

