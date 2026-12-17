"""
Sabah Brifingi AI — Asimetrik Lisanslama Güvenlik Testleri
Asimetrik Ed25519 imza doğrulaması, sahtecilik koruması, donanım kimliği izolasyonu
ve yetkisiz bypass engellemesini denetler.
"""

import json
from datetime import date, timedelta
import pytest
from cryptography.hazmat.primitives.asymmetric import ed25519
from cryptography.hazmat.primitives import serialization

import backend.app.core.licensing as licensing_mod
import scripts.lisans_uretici as lisans_uretici_mod
from backend.app.core.licensing import (
    get_formatted_hardware_id,
    verify_license_key,
    verify_license_signature,
    decode_license_token,
    encode_license_token
)
from scripts.lisans_uretici import sign_license


@pytest.fixture(autouse=True)
def _ephemeral_ed25519_keypair(monkeypatch):
    """
    Testlerde yerel .vendor_keys/ özel anahtarına bağımlı olmadan (CI ve temiz ortamlarda da)
    gerçek Ed25519 imzalama/doğrulama yapabilmek için bellek içi geçici anahtar çifti kullanır.
    """
    priv = ed25519.Ed25519PrivateKey.generate()
    pub_hex = priv.public_key().public_bytes(
        serialization.Encoding.Raw,
        serialization.PublicFormat.Raw
    ).hex()
    monkeypatch.setattr(licensing_mod, "VENDOR_PUBLIC_KEY_HEX", pub_hex)
    monkeypatch.setattr(lisans_uretici_mod, "get_or_create_vendor_private_key", lambda: priv)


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


# =============================================================================
# PAKET A: 15 GÜNLÜK ÜCRETSİZ DENEME, MÜŞTERİ KAYDI & KISITLI MOD TESTLERİ
# =============================================================================

def test_clean_install_requires_registration_without_password_or_license(tmp_path):
    """Temiz kurulumda ne lisans ne deneme kaydı varsa REGISTRATION_REQUIRED dönmeli."""
    from backend.app.core.licensing import get_effective_access_state, VENDOR_SUPPORT_EMAIL

    state = get_effective_access_state(storage_dir=tmp_path)
    assert state["mode"] == "REGISTRATION_REQUIRED"
    assert state["can_launch"] is False
    assert state["is_licensed"] is False
    assert state["days_remaining"] == 15
    assert state["support_email"] == "guneyerdemir@gmail.com"
    assert VENDOR_SUPPORT_EMAIL == "guneyerdemir@gmail.com"


def test_trial_registration_validation_rejects_incomplete_or_unconsented(tmp_path):
    """Eksik firma/yetkili/telefon/geçersiz e-posta veya KVKK onaysız kayıt reddedilmeli."""
    import pytest
    from backend.app.core.licensing import start_trial_registration

    with pytest.raises(ValueError, match="Firma Adı"):
        start_trial_registration("A", "Ahmet Yılmaz", "0532 111 22 33", "a@firma.com", True, storage_dir=tmp_path)
    with pytest.raises(ValueError, match="Yetkili"):
        start_trial_registration("Örnek A.Ş.", "A", "0532 111 22 33", "a@firma.com", True, storage_dir=tmp_path)
    with pytest.raises(ValueError, match="Telefon"):
        start_trial_registration("Örnek A.Ş.", "Ahmet Yılmaz", "123", "a@firma.com", True, storage_dir=tmp_path)
    with pytest.raises(ValueError, match="E-posta"):
        start_trial_registration("Örnek A.Ş.", "Ahmet Yılmaz", "0532 111 22 33", "hatali-mail", True, storage_dir=tmp_path)
    with pytest.raises(ValueError, match="onayını"):
        start_trial_registration("Örnek A.Ş.", "Ahmet Yılmaz", "0532 111 22 33", "a@firma.com", False, storage_dir=tmp_path)


def test_trial_15_days_active_lead_payload_and_no_reset_on_reregister(tmp_path):
    """
    15 günlük deneme şifre/donanım kodu istemeden başlamalı, guneyerdemir@gmail.com için
    mailto + metin üretmeli, tüm özellikler açık olmalı ve tekrar kayıtta süre sıfırlanmamalı.
    """
    from datetime import datetime
    from backend.app.core.licensing import (
        start_trial_registration,
        get_effective_access_state,
        is_feature_allowed,
        RESTRICTED_FEATURES_ON_EXPIRED_TRIAL,
    )

    t0 = datetime(2026, 12, 1, 9, 0, 0)
    res = start_trial_registration(
        company_name="Anadolu Gurme A.Ş.",
        contact_name="Mehmet Demir",
        phone="0532 555 44 33",
        email="mehmet@anadolugurme.com.tr",
        kvkk_accepted=True,
        storage_dir=tmp_path,
        now=t0,
    )
    assert res["status"] == "TRIAL_ACTIVE"
    assert res["days_remaining"] == 15
    assert res["notification"]["support_email"] == "guneyerdemir@gmail.com"
    assert res["notification"]["mailto_url"].startswith("mailto:guneyerdemir@gmail.com?")
    assert "Anadolu Gurme A.Ş." in res["lead_payload"]["formatted_text"]
    assert "Mehmet Demir" in res["lead_payload"]["formatted_text"]
    assert "0532 555 44 33" in res["lead_payload"]["formatted_text"]
    assert "mehmet@anadolugurme.com.tr" in res["lead_payload"]["formatted_text"]

    # 5. günde tüm özellikler açık kalmalı (10 gün kaldı)
    t5 = t0 + timedelta(days=5)
    state_day5 = get_effective_access_state(storage_dir=tmp_path, now=t5)
    assert state_day5["mode"] == "TRIAL_ACTIVE"
    assert state_day5["days_remaining"] == 10
    assert state_day5["restricted_mode"] is False
    for feat in RESTRICTED_FEATURES_ON_EXPIRED_TRIAL:
        assert is_feature_allowed(feat, state_day5) is True

    # Tekrar kayıt çağırmak bitiş tarihini ileri atamamalı (süre sıfırlama engeli)
    res2 = start_trial_registration(
        company_name="Anadolu Gurme A.Ş.",
        contact_name="Mehmet Demir",
        phone="0532 555 44 33",
        email="mehmet@anadolugurme.com.tr",
        kvkk_accepted=True,
        storage_dir=tmp_path,
        now=t0 + timedelta(days=10),
    )
    assert res2["expires_at"] == res["expires_at"]
    assert res2["days_remaining"] == 5


def test_trial_expiry_restricts_features_and_full_license_unlocks_immediately(tmp_path):
    """
    15 gün dolunca salt okunur açılış (can_launch=True) sürer ancak excel_upload, pdf_export,
    ai_analysis ve folder_watcher devre dışı kalır. Ed25519 lisans girilince anında açılır.
    """
    from datetime import datetime
    from backend.app.core.licensing import (
        start_trial_registration,
        get_effective_access_state,
        is_feature_allowed,
        save_license,
        RESTRICTED_FEATURES_ON_EXPIRED_TRIAL,
    )

    t0 = datetime(2026, 12, 1, 9, 0, 0)
    start_trial_registration(
        company_name="Ege Şarküteri Ltd.",
        contact_name="Ayşe Kaya",
        phone="0542 333 22 11",
        email="ayse@egesarkuteri.com",
        kvkk_accepted=True,
        storage_dir=tmp_path,
        now=t0,
    )

    # 16. gün: süre doldu -> Kısıtlı Mod
    t16 = t0 + timedelta(days=16)
    expired_state = get_effective_access_state(storage_dir=tmp_path, now=t16)
    assert expired_state["mode"] == "TRIAL_EXPIRED"
    assert expired_state["can_launch"] is True
    assert expired_state["restricted_mode"] is True
    assert expired_state["days_remaining"] == 0
    assert "guneyerdemir@gmail.com" in expired_state["warning_message"]
    for feat in RESTRICTED_FEATURES_ON_EXPIRED_TRIAL:
        assert is_feature_allowed(feat, expired_state) is False
    # Salt okunur görüntüleme özelliği (kısıtlı listede olmayanlar) açık kalır
    assert is_feature_allowed("read_dashboard", expired_state) is True

    # Satın alma sonrası Ed25519 lisans anahtarı girilince tam sürüm anında aktif olur
    hwid = get_formatted_hardware_id()
    token = sign_license(hwid, "Ege Şarküteri Ltd.", "KURUMSAL (FAZ 2)", phase2_unlocked=True)
    assert save_license(token, "Ege Şarküteri Ltd.", storage_dir=tmp_path) is True

    unlocked_state = get_effective_access_state(storage_dir=tmp_path, now=t16)
    assert unlocked_state["mode"] == "LICENSED"
    assert unlocked_state["is_licensed"] is True
    assert unlocked_state["restricted_mode"] is False
    for feat in RESTRICTED_FEATURES_ON_EXPIRED_TRIAL:
        assert is_feature_allowed(feat, unlocked_state) is True


def test_trial_tampering_and_clock_rollback_fail_closed(tmp_path):
    """trial_state.json dosyası düzenlenirse veya sistem saati geriye alınırsa kısıtlı moda geçmeli."""
    from datetime import datetime
    from backend.app.core.licensing import (
        start_trial_registration,
        get_trial_status,
        get_effective_access_state,
        get_trial_file_path,
    )

    t0 = datetime(2026, 12, 1, 9, 0, 0)
    start_trial_registration(
        company_name="Güvenlik Test A.Ş.",
        contact_name="Ali Veli",
        phone="0505 111 22 33",
        email="ali@guvenliktest.com",
        kvkk_accepted=True,
        storage_dir=tmp_path,
        now=t0,
    )

    # 1. Saat geriye alma tespiti: önce 5. günde görül, sonra 2. güne geri çek
    t5 = t0 + timedelta(days=5)
    assert get_trial_status(storage_dir=tmp_path, now=t5)["status"] == "TRIAL_ACTIVE"

    t2 = t0 + timedelta(days=2)
    clock_res = get_trial_status(storage_dir=tmp_path, now=t2)
    assert clock_res["status"] == "CLOCK_TAMPERED"
    assert get_effective_access_state(storage_dir=tmp_path, now=t2)["mode"] == "TRIAL_EXPIRED"

    # 2. Dosya üzerinde expires_at kurcalama tespiti (HMAC başarısız olmalı)
    trial_file = get_trial_file_path(tmp_path)
    raw = json.loads(trial_file.read_text(encoding="utf-8"))
    raw["expires_at"] = "2099-12-31T23:59:59"
    trial_file.write_text(json.dumps(raw), encoding="utf-8")

    tamper_res = get_trial_status(storage_dir=tmp_path, now=t5)
    assert tamper_res["status"] == "TRIAL_TAMPERED"
    assert get_effective_access_state(storage_dir=tmp_path, now=t5)["mode"] == "TRIAL_EXPIRED"


def test_lead_notification_webhook_and_offline_fallback(monkeypatch):
    """Webhook ayarlıysa POST dener; başarısız olursa çökmeden OFFLINE_FALLBACK + mailto döner."""
    from backend.app.core.licensing import build_lead_contact_payload, send_lead_notification

    payload = build_lead_contact_payload(
        company_name="Test Firma",
        contact_name="Yetkili Kişi",
        phone="0530 000 11 22",
        email="yetkili@testfirma.com",
    )

    # 1. Webhook yok -> MAILTO_READY
    res_mailto = send_lead_notification(payload, webhook_url="")
    assert res_mailto["delivered_via"] == "MAILTO_READY"
    assert res_mailto["support_email"] == "guneyerdemir@gmail.com"

    # 2. Mock HTTPS webhook -> WEBHOOK
    import httpx
    class _FakeResp:
        status_code = 200
    class _FakeClient:
        def __init__(self, *a, **kw): pass
        def __enter__(self): return self
        def __exit__(self, *a): pass
        def post(self, url, json=None):
            assert url == "https://example.invalid/lead"
            assert json["support_email"] == "guneyerdemir@gmail.com"
            return _FakeResp()

    monkeypatch.setattr(httpx, "Client", _FakeClient)
    res_hook = send_lead_notification(payload, webhook_url="https://example.invalid/lead")
    assert res_hook["delivered_via"] == "WEBHOOK"
    assert res_hook["success"] is True

    # 3. Ağ hatası -> OFFLINE_FALLBACK
    class _BrokenClient:
        def __init__(self, *a, **kw): pass
        def __enter__(self): return self
        def __exit__(self, *a): pass
        def post(self, url, json=None):
            raise RuntimeError("No internet")

    monkeypatch.setattr(httpx, "Client", _BrokenClient)
    res_off = send_lead_notification(payload, webhook_url="https://example.invalid/lead")
    assert res_off["delivered_via"] == "OFFLINE_FALLBACK"
    assert res_off["success"] is False
    assert res_off["mailto_url"].startswith("mailto:guneyerdemir@gmail.com?")

