"""
SabahBrifingiAI — Windows EXE Paketleme, Temiz Kurulum ve Hassas Veri Taraması Testleri (Öncelik 7)
Tüm simülasyonlar izole geçici klasörlerde (tmp_path) çalışır; gerçek veritabanına ve yedeklere dokunmaz.
"""

import re
import sqlite3
from pathlib import Path
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.app.core.config import resolve_data_dir, Settings
from backend.app.core.backup_service import create_database_backup, restore_database_backup
from backend.app.models.base import Base
from backend.app.models.retail import RetailTenant, Branch

ROOT_DIR = Path(__file__).resolve().parent.parent.parent


def test_01_frozen_clean_install_uses_persistent_user_data_dir_outside_install_folder(tmp_path):
    """Frozen EXE modunda kullanıcı verisi uygulama kurulum klasörü dışında (%LOCALAPPDATA%) tutulmalı."""
    program_files_dir = tmp_path / "ProgramFiles" / "SabahBrifingiAI"
    local_app_data = tmp_path / "Users" / "Musteri" / "AppData" / "Local"
    program_files_dir.mkdir(parents=True)
    local_app_data.mkdir(parents=True)

    resolved = resolve_data_dir(
        is_frozen=True,
        base_dir=program_files_dir,
        env={"LOCALAPPDATA": str(local_app_data)}
    )
    assert resolved == local_app_data / "SabahBrifingiAI" / "data"
    assert not resolved.resolve().is_relative_to(program_files_dir.resolve())

    # SABAH_DATA_DIR override da desteklenmeli
    custom_dir = tmp_path / "CustomEnterpriseData"
    resolved_custom = resolve_data_dir(
        is_frozen=True,
        base_dir=program_files_dir,
        env={"LOCALAPPDATA": str(local_app_data), "SABAH_DATA_DIR": str(custom_dir)}
    )
    assert resolved_custom == custom_dir.resolve()


def test_02_clean_install_first_run_restart_and_upgrade_persistence(tmp_path):
    """
    Temiz kurulum -> İlk çalıştırma -> Temiz DB oluşturma -> Kapatıp yeniden başlatma
    -> Uygulama güncelleme (v1 -> v2) -> Backup & Restore döngüsünün veri bütünlüğü doğrulaması.
    """
    install_v1 = tmp_path / "ProgramFiles" / "SabahBrifingiAI_v1"
    install_v2 = tmp_path / "ProgramFiles" / "SabahBrifingiAI_v2"
    local_app_data = tmp_path / "LocalAppData"
    install_v1.mkdir(parents=True)
    install_v2.mkdir(parents=True)
    local_app_data.mkdir(parents=True)

    # 1. İlk Çalıştırma (v1): Kalıcı veri dizini oluştur ve temiz boş DB başlat
    data_dir_v1 = resolve_data_dir(is_frozen=True, base_dir=install_v1, env={"LOCALAPPDATA": str(local_app_data)})
    storage_dir = data_dir_v1 / "storage"
    backup_dir = data_dir_v1 / "backups"
    storage_dir.mkdir(parents=True, exist_ok=True)
    backup_dir.mkdir(parents=True, exist_ok=True)

    db_file = storage_dir / "clean_install_app.db"
    db_url = f"sqlite:///{db_file}"

    eng1 = create_engine(db_url, connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=eng1)
    S1 = sessionmaker(bind=eng1)
    s1 = S1()
    s1.add(RetailTenant(id="T-CLEAN-1", code="CLEAN_CO", name="Temiz Kurulum İşletmesi"))
    s1.add(Branch(id="BR-CLEAN-1", tenant_id="T-CLEAN-1", code="MRK", name="Merkez Şube"))
    s1.commit()
    s1.close()
    eng1.dispose()

    # 2. Yeniden Başlatma: Kayıtların korunduğunu doğrula
    eng2 = create_engine(db_url, connect_args={"check_same_thread": False})
    S2 = sessionmaker(bind=eng2)
    s2 = S2()
    assert s2.query(RetailTenant).filter(RetailTenant.id == "T-CLEAN-1").count() == 1
    assert s2.query(Branch).filter(Branch.id == "BR-CLEAN-1").count() == 1
    s2.close()
    eng2.dispose()

    # 3. Backup & Restore senaryosu (izole backup_dir)
    bk = create_database_backup(custom_tag="CLEAN_SIM", target_db_url=db_url, backup_dir=backup_dir)
    assert bk["status"] == "SUCCESS"
    assert Path(bk["backup_file"]).exists()

    # Kaydı silerek arıza simüle et ve yedekten kurtar
    conn = sqlite3.connect(str(db_file))
    conn.execute("DELETE FROM branches WHERE id='BR-CLEAN-1';")
    conn.commit()
    conn.close()

    restore_res = restore_database_backup(
        bk["backup_file"],
        target_db_url=db_url,
        backup_dir=backup_dir,
        allowed_backup_dir=backup_dir
    )
    assert restore_res["status"] == "RESTORED"

    # 4. Uygulama Güncellemesi (v2 yeni kurulum klasörü -> aynı kalıcı kullanıcı verisine bağlanır)
    data_dir_v2 = resolve_data_dir(is_frozen=True, base_dir=install_v2, env={"LOCALAPPDATA": str(local_app_data)})
    assert data_dir_v2 == data_dir_v1

    eng3 = create_engine(f"sqlite:///{data_dir_v2 / 'storage' / 'clean_install_app.db'}", connect_args={"check_same_thread": False})
    S3 = sessionmaker(bind=eng3)
    s3 = S3()
    assert s3.query(Branch).filter(Branch.id == "BR-CLEAN-1").count() == 1
    s3.close()
    eng3.dispose()


def test_03_missing_env_config_uses_safe_defaults():
    """Konfigürasyon (.env) dosyası eksik olsa bile güvenli varsayılanlarla çökmeden açılmalı."""
    cfg = Settings(_env_file=None)
    assert cfg.PROJECT_NAME
    assert cfg.SECRET_KEY and len(cfg.SECRET_KEY) >= 32
    assert cfg.SECRET_KEY != "local-secret-key-change-in-production-sabah-brifingi"
    assert cfg.DATABASE_URL.startswith(("sqlite:///", "postgresql://"))


def test_04_packaging_manifest_excludes_developer_db_backups_and_secrets():
    """
    SabahBrifingiAI.spec ve scripts/derle_exe.bat hassas veri taraması:
    - Geliştirici veritabanı (sabah_brifingi.db) datas listesinde bulunmamalı.
    - Tüm data/ klasörü veya data/backups kopyalanmamalı.
    - Özel imza anahtarı, .env, .machine_secret_key veya .lic pakete eklenmemeli.
    """
    spec_text = (ROOT_DIR / "SabahBrifingiAI.spec").read_text(encoding="utf-8")
    bat_text = (ROOT_DIR / "scripts" / "derle_exe.bat").read_text(encoding="utf-8")

    # Spec içinde datas tuple'ında sabah_brifingi.db veya backups olmamalı
    assert re.search(r'\(\s*str\(.*sabah_brifingi\.db.*\)', spec_text) is None, "Geliştirici DB spec datas içine dahil edilmiş!"
    assert "data/backups" not in spec_text.replace("\\", "/") or "ASLA pakete dahil edilmez" in spec_text
    assert "private_key" not in spec_text.lower()
    assert "license.lic" not in spec_text.lower()
    assert "backend.app.core.auth" in spec_text
    assert "backend.app.adapters.erp.api_adapter" in spec_text
    assert "backend.app.analytics.retail_kpi_engine" in spec_text

    # derle_exe.bat tüm data klasörünü kopyalamamalı
    assert 'xcopy /E /I /Y "data"' not in bat_text
    assert "sabah_brifingi.db" in bat_text and "exit /b 1" in bat_text  # Hijyen engeli mevcut


def test_05_ci_workflow_present_and_contains_security_gates():
    """GitHub Actions CI dosyasının yerel olarak hazır olduğunu ve güvenlik kapılarını içerdiğini doğrular."""
    ci_path = ROOT_DIR / ".github" / "workflows" / "ci.yml"
    assert ci_path.exists()
    ci_text = ci_path.read_text(encoding="utf-8")
    assert "SABAH_ENV: test" in ci_text
    assert "test_tenant_isolation_and_auth.py" in ci_text
    assert "test_fefo_and_stock_integrity.py" in ci_text
    assert "test_hybrid_ai_and_privacy.py" in ci_text
    assert "test_erp_integration_security.py" in ci_text
    assert "test_disaster_recovery_and_backup.py" in ci_text
    assert "test_packaging_and_clean_install.py" in ci_text
    assert "OPENAI_API_KEY" not in ci_text


def test_06_desktop_data_service_clean_empty_db_has_no_name_errors(monkeypatch):
    """Temiz boş veritabanında masaüstü DataService metotları NameError veya çökme olmadan çalışmalı."""
    from datetime import date
    from sqlalchemy.pool import StaticPool
    import desktop.data_service as ds_mod
    from desktop.data_service import DataService

    eng = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool
    )
    Base.metadata.create_all(bind=eng)
    IsoSession = sessionmaker(autocommit=False, autoflush=False, bind=eng)
    monkeypatch.setattr(ds_mod, "SessionLocal", IsoSession)

    try:
        DataService.set_demo_mode(False)
        today = date.today()
        assert DataService.get_machine_attainments(today) == []
        assert DataService.get_downtime_distribution(today) == []
        assert DataService.get_retail_category_breakdown(today) == []
        briefing = DataService.get_retail_briefing(today)
        assert briefing["total_branches_count"] == 0
        mfg_rep = DataService.get_manufacturing_briefing(today)
        assert "report_date" in mfg_rep
    finally:
        eng.dispose()


def test_07_inno_setup_installer_script_and_build_helper_hygiene():
    """Paket B: Inno Setup Türkçe kurulum betiği ve setup derleyici güvenlik/hijyen kontrolü."""
    iss_path = ROOT_DIR / "installer" / "SabahBrifingiAI.iss"
    bat_path = ROOT_DIR / "scripts" / "derle_setup.bat"
    assert iss_path.exists(), "installer/SabahBrifingiAI.iss bulunamadı!"
    assert bat_path.exists(), "scripts/derle_setup.bat bulunamadı!"

    iss_text = iss_path.read_text(encoding="utf-8")
    bat_text = bat_path.read_text(encoding="utf-8")

    # Türkçe dil, admin şifresiz kurulum, masaüstü kısayolu, satıcı e-postası ve hassas dosya hariç tutma
    assert "Turkish.isl" in iss_text
    assert "PrivilegesRequired=lowest" in iss_text
    assert "desktopicon" in iss_text
    assert "{autodesktop}" in iss_text
    assert "guneyerdemir@gmail.com" in iss_text
    assert "*.db" in iss_text and "*.lic" in iss_text and "*.key" in iss_text
    assert "backups" in iss_text and "test_data" in iss_text

    # Setup derleyici scriptinde ISCC denetimi ve Inno Setup kurulum rehberi
    assert "ISCC.exe" in bat_text
    assert "SabahBrifingiAI.iss" in bat_text
    assert "JRSoftware.InnoSetup" in bat_text
