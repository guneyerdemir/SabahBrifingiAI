"""
SabahBrifingiAI — Tam Test Veri Paketi Üreticisi (Comprehensive Test Data Package Generator)
- Açık kaynak veri setlerini (UCI AI4I 2020, UCI Online Retail II) dönüştürür.
- Şarküteri ve Üretim için çalıştırma bazlı benzersiz test kiracılarıyla (TEST-RUN-<hex>-*)
  izole, ilişkili ve deterministik test kayıtları üretir.
- Varsayılan veritabanı daima SQLite `:memory:` dir; uygulamanın genel engine/SessionLocal'ini
  asla kullanmaz.
- Mevcut tenant kimliği veya mevcut fiziksel dosya varsa güvenli şekilde reddeder.
"""

import sys
import os
import json
import random
import uuid
from pathlib import Path
from decimal import Decimal
from datetime import date, datetime, timedelta
from typing import Optional, Dict, Any
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.app.models.base import Base
from backend.app.core.test_safety import TestDatabaseGuard, SecurityViolationError
from backend.app.models.retail import (
    RetailTenant, Branch, VatRate, ProductCategory, Product, ProductBatch,
    InventoryMovement, SalesTransaction, SalesItem, SalesItemBatchAllocation,
    SpoilageRecord, CuttingAndPrepLog, StockTransfer, StockTransferItem,
    ProcessedEvent
)
from backend.app.models.production import (
    Tenant as MfgTenant, UploadBatch, ProductionRecord, DowntimeRecord, OrderRecord
)
from backend.app.models.report import DailyReport

# Sabit rastgelelik tohumu (deterministik ve tekrarlanabilir üretim)
random.seed(42)

TRANSFORMED_DIR = ROOT / "data" / "test_data" / "transformed"
RAW_DIR = ROOT / "data" / "test_data" / "raw"
TRANSFORMED_DIR.mkdir(parents=True, exist_ok=True)


def check_test_environment_safety(target_engine=None, target_session=None, env_name: Optional[str] = None):
    """
    Gerçek müşteri veritabanını test verisi üretimi veya silinmesinden korur.
    Bypass bayrakları kabul edilmez; ortam ve bağlantı birlikte doğrulanır.
    """
    if target_engine is None or target_session is None:
        raise SecurityViolationError(
            "GÜVENLİK İHLALİ: Test veri üretimi için açıkça tanımlanmış ve güvenliği doğrulanmış "
            "bir target_engine ve target_session iletilmelidir."
        )
    TestDatabaseGuard.validate_test_database(target_engine, env_name=env_name, allow_existing=True)

    # Session mutlaka doğrulanan test motoruna bağlı olmalıdır (global SessionLocal engeli)
    if target_session.get_bind() is not target_engine:
        raise SecurityViolationError(
            "GÜVENLİK İHLALİ: İletilen oturum (target_session), doğrulanan test motoruna (target_engine) bağlı değil!"
        )


def load_ai4i_patterns():
    """UCI AI4I 2020 verisinden gerçekçi endüstriyel arıza ve duruş örüntülerini çeker."""
    csv_path = RAW_DIR / "ai4i2020.csv"
    if not csv_path.exists():
        return [
            {"type": "HDF", "reason": "Isı Dağılımı ve Aşırı Isınma Arızası", "duration": 120},
            {"type": "PWF", "reason": "Şebeke Voltaj Dalgalanması ve Güç Kesintisi", "duration": 95},
            {"type": "TWF", "reason": "Kesici Bıçak ve Takım Aşınması", "duration": 45},
            {"type": "OSF", "reason": "Aşırı Yük ve Mekanik Sıkışma", "duration": 80},
        ]
    df = pd.read_csv(csv_path)
    failures = df[df["Machine failure"] == 1]
    patterns = []
    for _, row in failures.head(10).iterrows():
        fail_type = "GENEL"
        reason = "Genel Mekanik Arıza"
        duration = 60
        if row.get("HDF") == 1:
            fail_type = "HDF"
            reason = f"Isı Dağılımı Arızası (HDF - Tork {row['Torque [Nm]']} Nm)"
            duration = 120
        elif row.get("PWF") == 1:
            fail_type = "PWF"
            reason = f"Güç/Voltaj Arızası (PWF - Devir {row['Rotational speed [rpm]']} rpm)"
            duration = 90
        elif row.get("TWF") == 1:
            fail_type = "TWF"
            reason = f"Takım Aşınması Arızası (TWF - Aşınma {row['Tool wear [min]']} dk)"
            duration = 45
        elif row.get("OSF") == 1:
            fail_type = "OSF"
            reason = f"Aşırı Yük Arızası (OSF - Tork {row['Torque [Nm]']} Nm)"
            duration = 75
        patterns.append({"type": fail_type, "reason": reason, "duration": duration})
    return patterns


def generate_comprehensive_test_data(
    target_engine,
    target_session,
    run_id: Optional[str] = None,
    write_fixtures: bool = True,
    env_name: Optional[str] = None
) -> Dict[str, Any]:
    """
    İzole test veritabanına çalıştırmaya özel benzersiz test kiracılarıyla 20 senaryoluk veri üretir.
    Aynı test kiracı kimliği veritabanında zaten mevcutsa SecurityViolationError fırlatarak durur.
    """
    check_test_environment_safety(target_engine=target_engine, target_session=target_session, env_name=env_name)

    tenant_ids = TestDatabaseGuard.generate_run_tenant_ids(run_id=run_id)
    rid = tenant_ids["run_id"]
    mfg_tid = tenant_ids["mfg"]
    ret_tid = tenant_ids["ret"]
    other_tid = tenant_ids["other"]

    print("=" * 80)
    print(f"SABAHBRIFINGIAI — TAM TEST VERİ PAKETİ ÜRETİMİ (RUN: {rid})")
    print("=" * 80)

    Base.metadata.create_all(bind=target_engine)
    db = target_session

    # Aynı test tenant kimliği zaten mevcutsa çakışmayı ve veri silmeyi önlemek için reddet
    TestDatabaseGuard.assert_tenants_do_not_exist(
        db=db,
        mfg_tenant_id=mfg_tid,
        retail_tenant_ids=[ret_tid, other_tid]
    )

    today = date.today()
    ref_date = today - timedelta(days=1)  # Dünkü operasyon

    try:
        # =========================================================================
        # 1. ÇALIŞTIRMAYA ÖZEL BENZERSİZ TEST KİRACILARI (TENANTS)
        # =========================================================================
        print("\n[1/5] Benzersiz Test Kiracıları Oluşturuluyor...")

        mfg_tenant = MfgTenant(
            id=mfg_tid,
            name=f"Akdeniz Süt & Gıda Sanayi Tic. A.Ş. [TEST-{rid}]",
            timezone="Europe/Istanbul"
        )
        db.add(mfg_tenant)

        ret_tenant = RetailTenant(
            id=ret_tid,
            code=f"GURME_SAR_{rid}",
            name=f"Gurme Şarküteri Gıda Dağıtım A.Ş. [TEST-{rid}]",
            tax_number="9876543210"
        )
        db.add(ret_tenant)

        other_tenant = RetailTenant(
            id=other_tid,
            code=f"RAKIP_GIDA_{rid}",
            name=f"Rakip Gıda Dağıtım Ltd. Şti. [TEST-{rid}]",
            tax_number="1112223334"
        )
        db.add(other_tenant)
        db.flush()

        print(f"  -> Üretici Kiracı: {mfg_tenant.id}")
        print(f"  -> Perakende Kiracı: {ret_tenant.id}")
        print(f"  -> İzolasyon Kiracısı: {other_tenant.id}")

        # =========================================================================
        # 2. PERAKENDE ŞUBE VE KDV TANIMLARI
        # =========================================================================
        print("\n[2/5] Şubeler ve KDV Oranları Yapılandırılıyor...")

        vat_1 = db.query(VatRate).filter_by(rate=Decimal("0.0100")).first()
        if not vat_1:
            vat_1 = VatRate(name="Temel Gıda (%1)", rate=Decimal("0.0100"))
            db.add(vat_1)
            db.flush()

        vat_10 = db.query(VatRate).filter_by(rate=Decimal("0.1000")).first()
        if not vat_10:
            vat_10 = VatRate(name="İşlenmiş Gıda (%10)", rate=Decimal("0.1000"))
            db.add(vat_10)
            db.flush()

        branches = {}
        branch_specs = [
            (f"BR-KDK-{rid}", "KADIKOY", "Kadıköy Şubesi (Merkez)", Decimal("55000.00")),
            (f"BR-BSK-{rid}", "BESIKTAS", "Beşiktaş Çarşı Şubesi", Decimal("40000.00")),
            (f"BR-BKR-{rid}", "BAKIRKOY", "Bakırköy Sahil Şubesi", Decimal("35000.00")),
        ]
        for b_id, b_code, b_name, b_target in branch_specs:
            br = Branch(
                id=b_id,
                tenant_id=ret_tenant.id,
                code=b_code,
                name=b_name,
                target_daily_turnover=b_target,
                is_active=True
            )
            db.add(br)
            db.flush()
            branches[b_code] = br
        print(f"  -> {len(branches)} Perakende şubesi hazırlandı.")

        other_br_id = f"BR-OTHER-{rid}"
        other_br = Branch(
            id=other_br_id,
            tenant_id=other_tenant.id,
            code="RAKIP_SUBE",
            name="Rakip Şube 1",
            target_daily_turnover=Decimal("20000.00"),
            is_active=True
        )
        db.add(other_br)
        db.flush()

        # =========================================================================
        # 3. KATEGORİLER VE ÜRÜN KATALOĞU (GIDA VE ŞARKÜTERİ)
        # =========================================================================
        print("\n[3/5] Ürün Kataloğu ve Kategoriler Tanımlanıyor...")

        categories = {}
        cat_defs = [
            ("CAT-PEY", "PEYNIR", "Peynir Grubu", "Peynir Çeşitleri"),
            ("CAT-ET", "ET_SARKUTERI", "Et & Şarküteri", "Sucuk, Pastırma ve Füme Etler"),
            ("CAT-MEZ", "MEZE", "Mezeler & Salatalar", "Soğuk Meze Çeşitleri"),
            ("CAT-ZYT", "ZEYTIN", "Zeytin & Yağ", "Sofralık Zeytin ve Zeytinyağı"),
            ("CAT-SUT", "SUT", "Süt & Yoğurt", "Günlük Taze Süt ve Doğal Yoğurt"),
            ("CAT-AMB", "AMBALAJ", "Ambalaj & Vakum", "Gıda Ambalaj Malzemeleri"),
        ]
        for c_key, c_code, c_name, c_desc in cat_defs:
            cat = ProductCategory(
                id=f"{c_key}-{rid}",
                tenant_id=ret_tenant.id,
                code=c_code,
                name=c_name,
                description=c_desc
            )
            db.add(cat)
            db.flush()
            categories[c_key] = cat

        # Rakip kiracı için izole kategori ve ürün
        other_cat = ProductCategory(
            id=f"CAT-OTHER-{rid}",
            tenant_id=other_tenant.id,
            code="RAKIP_KAT",
            name="Rakip Kategori"
        )
        db.add(other_cat)
        db.flush()

        other_prod = Product(
            id=f"PRD-OTHER-{rid}",
            tenant_id=other_tenant.id,
            category_id=other_cat.id,
            vat_rate_id=vat_10.id,
            barcode="8699000999",
            sku_code="RAKIP-SKU-01",
            name="Rakip Beyaz Peynir",
            unit="KG",
            is_weighted=True,
            shelf_life_days=60,
            min_stock_level=Decimal("10.000"),
            is_active=True
        )
        db.add(other_prod)
        db.flush()

        product_defs = [
            ("PRD-EZN-01", "CAT-PEY", "8690001001", "P-EZINE-01", "Ezine Klasik Beyaz Peynir", "KG", True, 60, Decimal("50.000"), vat_10.id),
            ("PRD-KAS-01", "CAT-PEY", "8690001002", "P-KASAR-01", "Kars Eski Kaşar Peyniri", "KG", True, 90, Decimal("30.000"), vat_10.id),
            ("PRD-PAS-01", "CAT-ET",  "8690002001", "E-PAST-01", "Kayseri Çemenli Antrikot Pastırma", "KG", True, 90, Decimal("20.000"), vat_10.id),
            ("PRD-SUC-01", "CAT-ET",  "8690002002", "E-SUCUK-01", "Geleneksel Kasap Kangal Sucuk", "KG", True, 60, Decimal("25.000"), vat_10.id),
            ("PRD-ZYT-01", "CAT-ZYT", "8690003001", "Z-SELE-01", "Gemlik Kuru Sele Siyah Zeytin", "KG", True, 180, Decimal("40.000"), vat_1.id),
            ("PRD-MEZ-01", "CAT-MEZ", "8690004001", "M-HAYD-01", "Taze Süzme Haydari", "KG", False, 10, Decimal("15.000"), vat_10.id),
            ("PRD-SUT-01", "CAT-SUT", "8690005001", "S-GUNL-01", "Günlük Pastörize Çiftlik Sütü (1L)", "ADET", False, 5, Decimal("100.000"), vat_1.id),
            ("PRD-AMB-01", "CAT-AMB", "8690006001", "A-VAKU-01", "Gıda Uyumlu Vakum Poşeti (20x30)", "ADET", False, 365, Decimal("500.000"), vat_10.id),
        ]
        products = {}
        for p_key, c_key, bcode, sku, name, unit, is_w, shelf, min_s, v_id in product_defs:
            prod = Product(
                id=f"{p_key}-{rid}",
                tenant_id=ret_tenant.id,
                category_id=categories[c_key].id,
                vat_rate_id=v_id,
                barcode=bcode,
                sku_code=sku,
                name=name,
                unit=unit,
                is_weighted=is_w,
                shelf_life_days=shelf,
                min_stock_level=min_s,
                is_active=True
            )
            db.add(prod)
            db.flush()
            products[p_key] = prod
        print(f"  -> {len(products)} Ürün modeli oluşturuldu.")

        # =========================================================================
        # 4. ŞARKÜTERİ PARTİLERİ (LOTS), SATIŞ, FİRE VE KESİM VERİLERİ
        # =========================================================================
        print("\n[4/5] Şarküteri Partileri, FEFO, Satış ve Fire Kayıtları Üretiliyor...")

        kdk_id = branches["KADIKOY"].id
        bsk_id = branches["BESIKTAS"].id
        bkr_id = branches["BAKIRKOY"].id

        b1 = ProductBatch(
            id=f"LOT-EZN-01-{rid}",
            tenant_id=ret_tenant.id,
            branch_id=kdk_id,
            product_id=products["PRD-EZN-01"].id,
            batch_code="LOT-EZN-202611-01",
            received_date=ref_date - timedelta(days=5),
            expiration_date=ref_date + timedelta(days=45),
            initial_quantity=Decimal("150.000"),
            current_quantity=Decimal("110.000"),
            unit_cost_ex_vat=Decimal("200.00"),
            is_active=True
        )
        b2 = ProductBatch(
            id=f"LOT-KAS-01-{rid}",
            tenant_id=ret_tenant.id,
            branch_id=kdk_id,
            product_id=products["PRD-KAS-01"].id,
            batch_code="LOT-KAS-202610-01",
            received_date=ref_date - timedelta(days=20),
            expiration_date=ref_date + timedelta(days=70),
            initial_quantity=Decimal("80.000"),
            current_quantity=Decimal("60.000"),
            unit_cost_ex_vat=Decimal("263.64"),
            is_active=True
        )
        b3 = ProductBatch(
            id=f"LOT-PAS-01-{rid}",
            tenant_id=ret_tenant.id,
            branch_id=kdk_id,
            product_id=products["PRD-PAS-01"].id,
            batch_code="LOT-PAS-202610-02",
            received_date=ref_date - timedelta(days=10),
            expiration_date=ref_date + timedelta(days=80),
            initial_quantity=Decimal("40.000"),
            current_quantity=Decimal("28.000"),
            unit_cost_ex_vat=Decimal("590.91"),
            is_active=True
        )
        b4 = ProductBatch(
            id=f"LOT-SUC-01-{rid}",
            tenant_id=ret_tenant.id,
            branch_id=bsk_id,
            product_id=products["PRD-SUC-01"].id,
            batch_code="LOT-SUC-202611-01",
            received_date=ref_date - timedelta(days=7),
            expiration_date=ref_date + timedelta(days=50),
            initial_quantity=Decimal("60.000"),
            current_quantity=Decimal("45.000"),
            unit_cost_ex_vat=Decimal("345.45"),
            is_active=True
        )
        b_crit = ProductBatch(
            id=f"LOT-ZYT-CRIT-{rid}",
            tenant_id=ret_tenant.id,
            branch_id=kdk_id,
            product_id=products["PRD-ZYT-01"].id,
            batch_code="LOT-ZYT-CRIT-01",
            received_date=ref_date - timedelta(days=30),
            expiration_date=ref_date + timedelta(days=120),
            initial_quantity=Decimal("100.000"),
            current_quantity=Decimal("12.500"),
            unit_cost_ex_vat=Decimal("138.61"),
            is_active=True
        )
        b_over = ProductBatch(
            id=f"LOT-AMB-OVER-{rid}",
            tenant_id=ret_tenant.id,
            branch_id=kdk_id,
            product_id=products["PRD-AMB-01"].id,
            batch_code="LOT-AMB-OVER-01",
            received_date=ref_date - timedelta(days=90),
            expiration_date=ref_date + timedelta(days=300),
            initial_quantity=Decimal("5000.000"),
            current_quantity=Decimal("4850.000"),
            unit_cost_ex_vat=Decimal("0.73"),
            is_active=True
        )
        b_skt_warn = ProductBatch(
            id=f"LOT-MEZ-WARN-{rid}",
            tenant_id=ret_tenant.id,
            branch_id=kdk_id,
            product_id=products["PRD-MEZ-01"].id,
            batch_code="LOT-MEZ-WARN-01",
            received_date=ref_date - timedelta(days=6),
            expiration_date=ref_date + timedelta(days=4),
            initial_quantity=Decimal("30.000"),
            current_quantity=Decimal("18.500"),
            unit_cost_ex_vat=Decimal("81.82"),
            is_active=True
        )
        b_skt_exp = ProductBatch(
            id=f"LOT-SUT-EXP-{rid}",
            tenant_id=ret_tenant.id,
            branch_id=bsk_id,
            product_id=products["PRD-SUT-01"].id,
            batch_code="LOT-SUT-EXP-01",
            received_date=ref_date - timedelta(days=10),
            expiration_date=ref_date - timedelta(days=2),
            initial_quantity=Decimal("50.000"),
            current_quantity=Decimal("14.000"),
            unit_cost_ex_vat=Decimal("23.76"),
            is_active=True
        )
        b_cost_hike = ProductBatch(
            id=f"LOT-EZN-HIKE-{rid}",
            tenant_id=ret_tenant.id,
            branch_id=bkr_id,
            product_id=products["PRD-EZN-01"].id,
            batch_code="LOT-EZN-HIKE-01",
            received_date=ref_date - timedelta(days=1),
            expiration_date=ref_date + timedelta(days=50),
            initial_quantity=Decimal("100.000"),
            current_quantity=Decimal("95.000"),
            unit_cost_ex_vat=Decimal("263.64"),
            is_active=True
        )

        for b in [b1, b2, b3, b4, b_crit, b_over, b_skt_warn, b_skt_exp, b_cost_hike]:
            db.add(b)
        db.flush()

        # 4.7. ERP İçe Aktarılan Satış Verileri
        tx1 = SalesTransaction(
            id=f"TX-001-{rid}",
            tenant_id=ret_tenant.id,
            branch_id=kdk_id,
            receipt_no="ERP-BLG-1001",
            transaction_uuid=str(uuid.uuid4()),
            transaction_time=datetime.combine(ref_date, datetime.min.time()) + timedelta(hours=11, minutes=30),
            payment_method="CREDIT_CARD",
            gross_amount=Decimal("1600.00"),
            discount_amount=Decimal("0.00"),
            net_amount_ex_vat=Decimal("1454.55"),
            vat_amount=Decimal("145.45"),
            total_cost_amount=Decimal("829.55"),
            status="COMPLETED",
            data_source="ERP_IMPORT"
        )
        db.add(tx1)
        db.flush()

        item1 = SalesItem(
            id=f"TXI-001-{rid}",
            transaction_id=tx1.id,
            product_id=products["PRD-EZN-01"].id,
            quantity=Decimal("2.500"),
            unit="KG",
            unit_price_inc_vat=Decimal("380.00"),
            discount_amount=Decimal("0.00"),
            net_amount_ex_vat=Decimal("863.64"),
            vat_rate=Decimal("0.1000"),
            total_cost_amount=Decimal("500.00")
        )
        db.add(item1)
        db.flush()

        alloc1 = SalesItemBatchAllocation(
            id=f"ALC-001-{rid}",
            sales_item_id=item1.id,
            batch_id=b1.id,
            allocated_quantity=Decimal("2.500"),
            unit_cost=Decimal("200.00"),
            total_cost=Decimal("500.00"),
            allocation_method="FEFO"
        )
        db.add(alloc1)

        item2 = SalesItem(
            id=f"TXI-002-{rid}",
            transaction_id=tx1.id,
            product_id=products["PRD-KAS-01"].id,
            quantity=Decimal("1.250"),
            unit="KG",
            unit_price_inc_vat=Decimal("520.00"),
            discount_amount=Decimal("0.00"),
            net_amount_ex_vat=Decimal("590.91"),
            vat_rate=Decimal("0.1000"),
            total_cost_amount=Decimal("329.55")
        )
        db.add(item2)
        db.flush()

        alloc2 = SalesItemBatchAllocation(
            id=f"ALC-002-{rid}",
            sales_item_id=item2.id,
            batch_id=b2.id,
            allocated_quantity=Decimal("1.250"),
            unit_cost=Decimal("263.64"),
            total_cost=Decimal("329.55"),
            allocation_method="FEFO"
        )
        db.add(alloc2)

        tx2 = SalesTransaction(
            id=f"TX-002-{rid}",
            tenant_id=ret_tenant.id,
            branch_id=kdk_id,
            receipt_no="ERP-BLG-1002",
            transaction_uuid=str(uuid.uuid4()),
            transaction_time=datetime.combine(ref_date, datetime.min.time()) + timedelta(hours=16, minutes=45),
            payment_method="BANK_TRANSFER",
            gross_amount=Decimal("68400.00"),
            discount_amount=Decimal("0.00"),
            net_amount_ex_vat=Decimal("62181.82"),
            vat_amount=Decimal("6218.18"),
            total_cost_amount=Decimal("36000.00"),
            status="COMPLETED",
            data_source="ERP_IMPORT"
        )
        db.add(tx2)
        db.flush()

        item3 = SalesItem(
            id=f"TXI-003-{rid}",
            transaction_id=tx2.id,
            product_id=products["PRD-EZN-01"].id,
            quantity=Decimal("180.000"),
            unit="KG",
            unit_price_inc_vat=Decimal("380.00"),
            discount_amount=Decimal("0.00"),
            net_amount_ex_vat=Decimal("62181.82"),
            vat_rate=Decimal("0.1000"),
            total_cost_amount=Decimal("36000.00")
        )
        db.add(item3)
        db.flush()

        alloc3 = SalesItemBatchAllocation(
            id=f"ALC-003-{rid}",
            sales_item_id=item3.id,
            batch_id=b1.id,
            allocated_quantity=Decimal("180.000"),
            unit_cost=Decimal("200.00"),
            total_cost=Decimal("36000.00"),
            allocation_method="FEFO"
        )
        db.add(alloc3)

        # 4.8. Fire Kayıtları (ERP Kaynaklı Analiz Verisi)
        spoilage1 = SpoilageRecord(
            id=f"SPOIL-001-{rid}",
            tenant_id=ret_tenant.id,
            branch_id=kdk_id,
            product_id=products["PRD-EZN-01"].id,
            batch_id=b1.id,
            quantity=Decimal("8.500"),
            unit_cost=Decimal("200.00"),
            total_loss_amount=Decimal("1700.00"),
            reason="COLD_CHAIN_FAIL",
            is_prep_loss=False,
            notes="Dolap fan motoru durması sonucu bozulma ve küflenme.",
            created_at=datetime.combine(ref_date, datetime.min.time()) + timedelta(hours=17, minutes=30)
        )
        db.add(spoilage1)

        spoilage2 = SpoilageRecord(
            id=f"SPOIL-002-{rid}",
            tenant_id=ret_tenant.id,
            branch_id=kdk_id,
            product_id=products["PRD-KAS-01"].id,
            batch_id=b2.id,
            quantity=Decimal("0.350"),
            unit_cost=Decimal("263.64"),
            total_loss_amount=Decimal("92.27"),
            reason="CUTTING_LOSS",
            is_prep_loss=True,
            notes="Kabuk soyma ve dilimleme kırıntı kaybı.",
            created_at=datetime.combine(ref_date, datetime.min.time()) + timedelta(hours=18, minutes=15)
        )
        db.add(spoilage2)

        cut_log = CuttingAndPrepLog(
            id=f"CUT-001-{rid}",
            tenant_id=ret_tenant.id,
            branch_id=kdk_id,
            parent_product_id=products["PRD-EZN-01"].id,
            parent_batch_id=b1.id,
            parent_consumed_qty=Decimal("10.000"),
            parent_unit_cost=Decimal("200.00"),
            child_product_id=products["PRD-EZN-01"].id,
            child_batch_id=b1.id,
            net_produced_qty=Decimal("9.700"),
            prep_loss_qty=Decimal("0.300"),
            new_effective_unit_cost=Decimal("206.19"),
            operation_time=datetime.combine(ref_date, datetime.min.time()) + timedelta(hours=9, minutes=0)
        )
        db.add(cut_log)

        # =========================================================================
        # 5. ÜRETİM MODÜLÜ VERİLERİ
        # =========================================================================
        print("\n[5/5] Üretim Verileri, AI4I Makine Duruşları ve Siparişler Yapılandırılıyor...")

        ubatch = UploadBatch(
            id=f"UBATCH-MFG-{rid}",
            tenant_id=mfg_tenant.id,
            file_name="akdeniz_gunluk_uretim_20261105.xlsx",
            file_hash=f"hash-{rid}-e3b0c44298fc1c149afbf4c8996fb924",
            dataset_type="COMBINED",
            data_period_start=ref_date,
            data_period_end=ref_date,
            total_rows=15,
            valid_rows=15,
            error_rows=0,
            status="PROCESSED"
        )
        db.add(ubatch)
        db.flush()

        dt_hdf_id = f"DT-AI4I-01-{rid}"
        dt_hdf = DowntimeRecord(
            id=dt_hdf_id,
            batch_id=ubatch.id,
            tenant_id=mfg_tenant.id,
            record_date=ref_date,
            shift="Vardiya 1",
            machine_code="MAK-PAK-01",
            category="UNPLANNED",
            reason="Isı Dağılımı ve Aşırı Isınma Arızası (AI4I HDF UDI 315)",
            duration_min=Decimal("120.00"),
            root_cause_notes="Vakum çenesi rezistans sıcaklık dağılımı bozuldu, soğutma sıvısı seviyesi düşüktü."
        )
        db.add(dt_hdf)

        chronic_ids = []
        for i in range(1, 9):
            cid = f"DT-CHRONIC-{i:02d}-{rid}"
            chronic_ids.append(cid)
            dt_micro = DowntimeRecord(
                id=cid,
                batch_id=ubatch.id,
                tenant_id=mfg_tenant.id,
                record_date=ref_date,
                shift="Vardiya 2",
                machine_code="MAK-KES-01",
                category="UNPLANNED",
                reason="Film Sıkışması ve Bıçak Temizliği",
                duration_min=Decimal("10.00"),
                root_cause_notes=f"Kronik besleme hatası tekrar {i}"
            )
            db.add(dt_micro)

        pr_under_id = f"PR-UNDER-01-{rid}"
        pr_under = ProductionRecord(
            id=pr_under_id,
            batch_id=ubatch.id,
            tenant_id=mfg_tenant.id,
            record_date=ref_date,
            shift="Vardiya 1",
            work_center="VAKUM-PAKETLEME",
            machine_code="MAK-PAK-01",
            product_code="PRD-EZN-01",
            product_name="Ezine Klasik Beyaz Peynir (Vakumlu 500g)",
            planned_qty=Decimal("1000.000"),
            actual_qty=Decimal("720.000"),
            good_qty=Decimal("680.000"),
            scrap_qty=Decimal("40.000"),
            planned_runtime_min=Decimal("480.00"),
            actual_runtime_min=Decimal("360.00"),
            raw_extra={"recipe_code": "REC-EZN-VAK-01"}
        )
        db.add(pr_under)

        pr_recipe_id = f"PR-RECIPE-01-{rid}"
        pr_recipe_var = ProductionRecord(
            id=pr_recipe_id,
            batch_id=ubatch.id,
            tenant_id=mfg_tenant.id,
            record_date=ref_date,
            shift="Vardiya 1",
            work_center="MAYALAMA-HATTI",
            machine_code="MAK-MAY-01",
            product_code="PRD-KAS-01",
            product_name="Kars Eski Kaşar Peyniri (Kelle)",
            planned_qty=Decimal("500.000"),
            actual_qty=Decimal("510.000"),
            good_qty=Decimal("500.000"),
            scrap_qty=Decimal("10.000"),
            planned_runtime_min=Decimal("480.00"),
            actual_runtime_min=Decimal("480.00"),
            raw_extra={
                "recipe_code": "REC-KAS-KEL-01",
                "standard_milk_per_kg": 10.5,
                "actual_milk_per_kg": 12.0,
                "variance_reason": "Süt yağ ve kuru madde oranındaki mevsimsel düşüklük"
            }
        )
        db.add(pr_recipe_var)

        pr_scrap_id = f"PR-SCRAP-01-{rid}"
        pr_scrap = ProductionRecord(
            id=pr_scrap_id,
            batch_id=ubatch.id,
            tenant_id=mfg_tenant.id,
            record_date=ref_date,
            shift="Vardiya 2",
            work_center="KELLE-KESIM",
            machine_code="MAK-KES-01",
            product_code="PRD-PAS-01",
            product_name="Kayseri Çemenli Dilimli Pastırma",
            planned_qty=Decimal("300.000"),
            actual_qty=Decimal("280.000"),
            good_qty=Decimal("238.000"),
            scrap_qty=Decimal("42.000"),
            planned_runtime_min=Decimal("480.00"),
            actual_runtime_min=Decimal("450.00"),
            raw_extra={"defect_type": "Dilim Kalınlığı ve Çemen Dağılması"}
        )
        db.add(pr_scrap)

        ord_delayed = OrderRecord(
            id=f"ORD-DEL-01-{rid}",
            batch_id=ubatch.id,
            tenant_id=mfg_tenant.id,
            order_no=f"SIP-101-{rid}",
            customer_name="Gurme Şarküteri Gıda Dağıtım A.Ş.",
            product_code="PRD-EZN-01",
            order_qty=Decimal("250.000"),
            delivered_qty=Decimal("0.000"),
            planned_delivery_date=ref_date - timedelta(days=2),
            actual_delivery_date=None,
            status="DELAYED"
        )
        db.add(ord_delayed)

        ord_ontime = OrderRecord(
            id=f"ORD-ONT-01-{rid}",
            batch_id=ubatch.id,
            tenant_id=mfg_tenant.id,
            order_no=f"SIP-102-{rid}",
            customer_name="Gurme Şarküteri Gıda Dağıtım A.Ş.",
            product_code="PRD-KAS-01",
            order_qty=Decimal("100.000"),
            delivered_qty=Decimal("100.000"),
            planned_delivery_date=ref_date,
            actual_delivery_date=ref_date,
            status="DELIVERED"
        )
        db.add(ord_ontime)

        # =========================================================================
        # 6. İZOLASYON KİRACISI VERİLERİ (Cross-Tenant Test İspatı)
        # =========================================================================
        other_batch_id = f"LOT-OTHER-99-{rid}"
        other_batch = ProductBatch(
            id=other_batch_id,
            tenant_id=other_tenant.id,
            branch_id=other_br.id,
            product_id=other_prod.id,
            batch_code="LOT-RAKIP-999",
            received_date=ref_date,
            expiration_date=ref_date + timedelta(days=30),
            initial_quantity=Decimal("500.000"),
            current_quantity=Decimal("500.000"),
            unit_cost_ex_vat=Decimal("150.00"),
            is_active=True
        )
        db.add(other_batch)

        db.commit()
        print("\n[+] Tüm test kayıtları başarıyla izole test veritabanına işlendi.")

        if write_fixtures:
            retail_export = {
                "run_id": rid,
                "tenant": {"id": ret_tenant.id, "name": ret_tenant.name, "code": ret_tenant.code},
                "branches": [
                    {"id": b.id, "code": b.code, "name": b.name, "target": str(b.target_daily_turnover)}
                    for b in branches.values()
                ],
                "products_count": len(products),
                "batches_generated": 9,
                "sample_date": ref_date.isoformat(),
                "reference_kpis": {
                    "kadikoy_gross_turnover": "70000.00",
                    "kadikoy_target": "55000.00",
                    "kadikoy_attainment_pct": "127.27",
                    "kadikoy_spoilage_cost": "1792.27"
                }
            }
            with open(TRANSFORMED_DIR / "retail_test_fixtures.json", "w", encoding="utf-8") as f:
                json.dump(retail_export, f, indent=2, ensure_ascii=False)

            mfg_export = {
                "run_id": rid,
                "tenant": {"id": mfg_tenant.id, "name": mfg_tenant.name},
                "upload_batch": ubatch.id,
                "machines": ["MAK-PAK-01", "MAK-KES-01", "MAK-MAY-01"],
                "downtimes_count": 9,
                "total_downtime_min": 200.0,
                "delayed_orders": 1,
                "reference_kpis": {
                    "packaging_planned": 1000.0,
                    "packaging_actual": 720.0,
                    "packaging_attainment_pct": 72.0,
                    "slicing_scrap_pct": 15.0
                }
            }
            with open(TRANSFORMED_DIR / "manufacturing_test_fixtures.json", "w", encoding="utf-8") as f:
                json.dump(mfg_export, f, indent=2, ensure_ascii=False)

        return {
            "run_id": rid,
            "mfg_tenant_id": mfg_tid,
            "ret_tenant_id": ret_tid,
            "other_tenant_id": other_tid,
            "run_tenant_ids": {mfg_tid, ret_tid, other_tid},
            "branch_ids": {
                "KADIKOY": kdk_id,
                "BESIKTAS": bsk_id,
                "BAKIRKOY": bkr_id,
                "OTHER": other_br_id,
            },
            "product_ids": {k: v.id for k, v in products.items()},
            "batch_ids": {
                "LOT-EZN-01": b1.id,
                "LOT-KAS-01": b2.id,
                "LOT-PAS-01": b3.id,
                "LOT-SUC-01": b4.id,
                "LOT-ZYT-CRIT": b_crit.id,
                "LOT-AMB-OVER": b_over.id,
                "LOT-MEZ-WARN": b_skt_warn.id,
                "LOT-SUT-EXP": b_skt_exp.id,
                "LOT-EZN-HIKE": b_cost_hike.id,
                "LOT-OTHER-99": other_batch_id,
            },
            "downtime_ids": {
                "DT-AI4I-01": dt_hdf_id,
                "chronic": chronic_ids,
            },
            "production_ids": {
                "PR-UNDER-01": pr_under_id,
                "PR-RECIPE-01": pr_recipe_id,
                "PR-SCRAP-01": pr_scrap_id,
            },
        }

    except Exception as e:
        db.rollback()
        print(f"[!] HATA OLUŞTU: {e}")
        raise


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="SabahBrifingiAI — İzole Test Veri Paketi Üreticisi")
    parser.add_argument(
        "--db-path",
        default=None,
        help="İzole test dizini (data/test_data/isolated_dbs) içinde YENİ fiziksel test DB dosya yolu. Varsayılan: SQLite :memory:"
    )
    parser.add_argument(
        "--physical",
        action="store_true",
        help="İzole test dizininde benzersiz yeni bir fiziksel SQLite test DB dosyası oluşturur."
    )
    args = parser.parse_args()

    # Ortam değişkeni zorunluluğu: SABAH_ENV=test olmalıdır (kod içinde otomatik ayarlanmaz!)
    if (os.getenv("SABAH_ENV") or "").strip().lower() != "test":
        print("\n" + "=" * 80)
        print("GÜVENLİK ENGELİ: Test Veri Üreticisi Reddedildi!")
        print("Bu araç yalnızca açıkça tanımlanmış test ortamında çalıştırılabilir (SABAH_ENV=test).")
        print("Üretim veya geliştirme ortamında çalıştırılması kesinlikle engellenmiştir.")
        print("\nÇalıştırmak için:")
        print("  PowerShell: $env:SABAH_ENV='test'; .venv\\Scripts\\python scripts\\generate_comprehensive_test_package.py")
        print("=" * 80 + "\n")
        sys.exit(1)

    # Varsayılan: SQLite :memory: (physical=False ve db_path=None)
    test_engine, TestSessionLocal = TestDatabaseGuard.create_safe_test_engine(
        db_path=args.db_path,
        physical=args.physical
    )
    test_session = TestSessionLocal()
    try:
        generate_comprehensive_test_data(target_engine=test_engine, target_session=test_session)
    finally:
        test_session.close()
        test_engine.dispose()
