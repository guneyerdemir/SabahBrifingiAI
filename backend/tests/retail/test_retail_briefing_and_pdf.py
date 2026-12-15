"""
SabahBrifingiAI Retail Edition — Paket 4 Sabah Brifingi, AI ve PDF Testleri
Çok şubeli brifing üretimini, eksik veri kontrolünü, AI anlatımını ve A4 PDF çıktısını test eder.
"""

import pytest
from pathlib import Path
from decimal import Decimal
from datetime import date, datetime, timedelta
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.app.models.base import Base
from backend.app.models.retail import (
    RetailTenant, Branch, VatRate, ProductCategory, Product, ProductBatch,
    SalesTransaction, SpoilageRecord
)
from backend.app.reporting.retail_briefing_generator import generate_retail_morning_briefing
from backend.app.reporting.retail_ai_narrative import generate_retail_ai_narrative
from backend.app.reporting.retail_pdf_exporter import export_retail_briefing_to_pdf


@pytest.fixture(scope="function")
def briefing_session():
    engine = create_engine("sqlite:///:memory:", echo=False)
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    yield session
    session.close()


def test_briefing_generation_and_missing_branch_handling(briefing_session):
    session = briefing_session

    tenant = RetailTenant(code="TENANT_BRIEF", name="Gourmet Şarküteri Zinciri")
    session.add(tenant)
    session.flush()

    # 2 Şube: Biri güncel, biri veri iletmemiş (Eksik Veri)
    b_healthy = Branch(
        tenant_id=tenant.id, code="KDK", name="Kadıköy Şubesi",
        target_daily_turnover=Decimal("40000.00"),
        last_sync_at=datetime.utcnow()
    )
    b_missing = Branch(
        tenant_id=tenant.id, code="BSK", name="Beşiktaş Şubesi",
        target_daily_turnover=Decimal("35000.00"),
        last_sync_at=datetime.utcnow() - timedelta(days=2) # 2 gün önce (Eksik)
    )
    session.add_all([b_healthy, b_missing])
    session.flush()

    vat = VatRate(name="Gıda KDV", rate=Decimal("0.0100"))
    session.add(vat)

    cat = ProductCategory(tenant_id=tenant.id, code="PEYNIR", name="Peynirler")
    session.add(cat)
    session.flush()

    prod = Product(
        tenant_id=tenant.id, category_id=cat.id, vat_rate_id=vat.id,
        barcode="869001001", sku_code="P-KASAR", name="Eski Kaşar", unit="KG"
    )
    session.add(prod)
    session.flush()

    # Kadıköy için satış kaydı
    target_dt = date.today() - timedelta(days=1)
    tx_time = datetime.combine(target_dt, datetime.min.time()) + timedelta(hours=14)

    tx = SalesTransaction(
        tenant_id=tenant.id, branch_id=b_healthy.id,
        receipt_no="FIS-001", transaction_uuid="tx-uuid-001",
        transaction_time=tx_time,
        gross_amount=Decimal("10000.00"), discount_amount=Decimal("0.00"),
        net_amount_ex_vat=Decimal("9900.99"), vat_amount=Decimal("99.01"),
        total_cost_amount=Decimal("6500.00"), status="COMPLETED"
    )
    session.add(tx)

    # Kadıköy için doğrudan fire kaydı
    spoilage = SpoilageRecord(
        tenant_id=tenant.id, branch_id=b_healthy.id, product_id=prod.id,
        quantity=Decimal("2.000"), unit_cost=Decimal("200.0000"),
        total_loss_amount=Decimal("400.00"), reason="SPOILAGE",
        created_at=tx_time
    )
    session.add(spoilage)

    # Kritik SKT partisi (2 gün sonra SKT doluyor)
    batch_exp = ProductBatch(
        tenant_id=tenant.id, branch_id=b_healthy.id, product_id=prod.id,
        batch_code="LOT-EXP-CRITICAL", expiration_date=date.today() + timedelta(days=2),
        initial_quantity=Decimal("15.000"), current_quantity=Decimal("15.000"),
        unit_cost_ex_vat=Decimal("250.0000"), is_active=True
    )
    session.add(batch_exp)
    session.commit()

    # Brifingi Üret
    briefing = generate_retail_morning_briefing(session, tenant_id=tenant.id, target_date=target_dt)

    # 1. Eksik şube denetimi
    assert briefing["is_complete_data"] is False
    assert len(briefing["missing_branches"]) == 1
    assert briefing["missing_branches"][0]["branch_code"] == "BSK"

    # 2. Zincir ciro ve çift kârlılık
    chain = briefing["chain_summary"]
    assert chain["gross_turnover"] == Decimal("10000.00")
    assert chain["cogs_fefo"] == Decimal("6500.00")
    # Satış Brüt Kârı = 9900.99 - 6500 = 3400.99
    assert chain["sales_gross_profit"] == Decimal("3400.99")
    # Operasyonel Kâr = 3400.99 - 400.00 (Fire) = 3000.99
    assert chain["operational_gross_profit"] == Decimal("3000.99")
    assert chain["direct_spoilage_cost"] == Decimal("400.00")

    # 3. SKT Alarmı
    assert len(briefing["skt_alerts"]) >= 1
    assert briefing["skt_alerts"][0]["batch_code"] == "LOT-EXP-CRITICAL"
    assert briefing["skt_alerts"][0]["severity"] == "CRITICAL"

    # 4. Öncelikli Aksiyonlar
    actions = briefing["prioritized_actions"]
    assert len(actions) >= 2 # Eksik veri aksiyonu + SKT kritik aksiyonu
    assert any("Eksik" in a["title"] or "Kesintisi" in a["title"] for a in actions)

    # 5. AI Anlatımı
    narrative = generate_retail_ai_narrative(briefing, provider="INTERNAL")
    assert "DİKKAT" in narrative
    assert "Beşiktaş Şubesi" in narrative
    assert "Operasyonel Brüt Kâr" in narrative

    # 6. A4 PDF Çıktısı
    tmp_pdf = Path("data/storage/pdf_reports/test_retail_briefing.pdf")
    pdf_path = export_retail_briefing_to_pdf(briefing, narrative, output_path=tmp_pdf)
    assert pdf_path.exists()
    assert pdf_path.stat().st_size > 5000 # Gerçek A4 PDF oluşturulduğunu teyit et


def test_branch_onboarding_auto_naming_metadata_and_briefing_enrichment(monkeypatch):
    """
    Perakende şube yapılandırması testi:
    1) Detay doldurmadan geçildiğinde Şube 1, Şube 2, Şube 3, Şube 4 otomatik atanır.
    2) Şube adı, adres, yetkili ve telefon girildiğinde analiz/brifing/aksiyonlarda kullanılır;
       boş bırakılan şube adları yine otomatik Şube N alır.
    3) Uzak AI gizlilik filtresi yetkili telefonunu dışarı sızdırmaz.
    4) Eski şema (sort_order/address/manager kolonları olmayan) geriye dönük güvenle yükseltilir.
    """
    from sqlalchemy import text, inspect
    from sqlalchemy.pool import StaticPool
    import desktop.data_service as ds_mod
    from backend.app.models.base import ensure_branch_metadata_columns
    from backend.app.core.ai.privacy_filter import AiPrivacyFilter

    # A. Geriye dönük kolon göçü testi (izole :memory: DB)
    legacy_eng = create_engine("sqlite:///:memory:")
    with legacy_eng.begin() as conn:
        conn.execute(text("CREATE TABLE branches (id VARCHAR(36) PRIMARY KEY, name VARCHAR(150))"))
        conn.execute(text("INSERT INTO branches (id, name) VALUES ('B-OLD', 'Eski Şube')"))
    ensure_branch_metadata_columns(legacy_eng)
    cols = {c["name"] for c in inspect(legacy_eng).get_columns("branches")}
    assert {"sort_order", "address", "manager_name", "manager_phone"}.issubset(cols)
    with legacy_eng.connect() as conn:
        assert conn.execute(text("SELECT name FROM branches WHERE id='B-OLD'")).scalar() == "Eski Şube"
    legacy_eng.dispose()

    # B. DataService şube oluşturma (atlayarak otomatik ad + detaylı kayıt)
    eng = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=eng)
    IsoSession = sessionmaker(autocommit=False, autoflush=False, bind=eng)
    monkeypatch.setattr(ds_mod, "SessionLocal", IsoSession)

    try:
        assert ds_mod.DataService.is_retail_branch_onboarding_done() is False

        # 1) Doldurmadan geç (4 şube) -> Şube 1..4 otomatik oluşmalı
        auto_saved = ds_mod.DataService.save_retail_branch_setup([], branch_count=4, skipped_details=True)
        assert [b["name"] for b in auto_saved] == ["Şube 1", "Şube 2", "Şube 3", "Şube 4"]
        assert ds_mod.DataService.is_retail_branch_onboarding_done() is True

        # 2) İsim + yetkili + adres güncelle (2. şubenin adını boş bırak -> Şube 2 kalsın)
        custom_rows = [
            {"id": auto_saved[0]["id"], "sort_order": 1, "name": "Kadıköy Mağaza", "address": "Bağdat Cad. No:12", "manager_name": "Ahmet Yılmaz", "manager_phone": "0532 111 22 33"},
            {"id": auto_saved[1]["id"], "sort_order": 2, "name": "", "address": "İstiklal Cad. No:5", "manager_name": "Ayşe Demir", "manager_phone": "0542 444 55 66"},
        ]
        saved2 = ds_mod.DataService.save_retail_branch_setup(custom_rows, branch_count=2, skipped_details=False)
        assert [b["name"] for b in saved2] == ["Kadıköy Mağaza", "Şube 2"]
        assert saved2[0]["manager_name"] == "Ahmet Yılmaz"
        assert saved2[0]["address"] == "Bağdat Cad. No:12"

        # 3) Brifing ve yerel NLG şube yetkili/izleme bilgisini kullanmalı
        db = IsoSession()
        try:
            target_dt = date(2026, 12, 14)
            tx_time = datetime(2026, 12, 14, 15, 0, 0)
            db.add(SalesTransaction(
                tenant_id="T-RET", branch_id=saved2[0]["id"],
                receipt_no="R-OB-1", transaction_uuid="uuid-ob-1",
                transaction_time=tx_time,
                gross_amount=Decimal("15000.00"), discount_amount=Decimal("0.00"),
                net_amount_ex_vat=Decimal("14851.49"), vat_amount=Decimal("148.51"),
                total_cost_amount=Decimal("9500.00"), status="COMPLETED"
            ))
            db.commit()

            briefing = generate_retail_morning_briefing(db, tenant_id="T-RET", target_date=target_dt)
            assert briefing["total_branches_count"] == 2
            assert briefing["branches"][0]["manager_name"] == "Ahmet Yılmaz"
            assert briefing["missing_branches"][0]["branch_name"] == "Şube 2"
            assert briefing["missing_branches"][0]["manager_name"] == "Ayşe Demir"
            assert any("Ayşe Demir" in a["action"] for a in briefing["prioritized_actions"])

            narrative = generate_retail_ai_narrative(briefing, provider="INTERNAL")
            assert "İzleme listesindeki 2 şubenin 1 tanesinden veri alınmıştır" in narrative
            assert "Ahmet Yılmaz" in narrative

            # 4) Uzak AI gizlilik filtresi telefon numarasını kesinlikle dışarı çıkarmamalı
            filtered, _ = AiPrivacyFilter.filter_payload(briefing, anonymize_entities=False)
            assert "0532 111 22 33" not in str(filtered)
            assert "0542 444 55 66" not in str(filtered)
        finally:
            db.close()

        # 5) Perakende marka etiketi kontrolü
        ds_mod.DataService.set_active_module("RETAIL")
        info = ds_mod.DataService.get_company_info()
        assert "Perakende" in info["module_title"]
        assert "Şarküteri" not in info["module_title"]
    finally:
        eng.dispose()
