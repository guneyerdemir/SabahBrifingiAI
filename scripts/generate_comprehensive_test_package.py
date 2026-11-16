"""
SabahBrifingiAI — Tam Test Veri Paketi Üreticisi (Comprehensive Test Data Package Generator)
- Açık kaynak veri setlerini (UCI AI4I 2020, UCI Online Retail II) dönüştürür.
- Şarküteri (T-RET) ve Üretim (T-MFG) için ortak, ilişkili ve çok kiracılı test verisi üretir.
- 20 operasyonel ve teknik senaryoyu kapsayan deterministik test kayıtları oluşturur.
- Çıktılar:
  - SQLite Veritabanı tablolarına yükleme (idempotent)
  - data/test_data/transformed/retail_test_fixtures.json
  - data/test_data/transformed/manufacturing_test_fixtures.json
"""

import sys
import os
import json
import random
import uuid
from pathlib import Path
from decimal import Decimal
from datetime import date, datetime, timedelta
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


def check_test_environment_safety(target_engine=None):
    """
    Gerçek müşteri veritabanını test verisi üretimi veya silinmesinden korur.
    --force-test-env gibi bypass bayrakları kabul edilmez; katı güvenlik denetimi uygulanır.
    """
    if target_engine is None:
        raise SecurityViolationError(
            "GÜVENLİK İHLALİ: Test veri üretimi için açıkça tanımlanmış ve güvenliği doğrulanmış "
            "bir target_engine iletilmelidir."
        )
    TestDatabaseGuard.validate_test_database(target_engine)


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


def generate_comprehensive_test_data(target_engine, target_session):
    check_test_environment_safety(target_engine)
    print("=" * 80)
    print("SABAHBRIFINGIAI — TAM TEST VERİ PAKETİ ÜRETİMİ")
    print("=" * 80)

    Base.metadata.create_all(bind=target_engine)
    db = target_session

    today = date.today()
    ref_date = today - timedelta(days=1)  # Dünkü operasyon

    try:
        # =========================================================================
        # 1. ORTAK KİRACILAR (TENANTS)
        # =========================================================================
        print("\n[1/5] Ortak Kiracılar Oluşturuluyor...")
        
        # A. Üretici Şirket (Manufacturing Tenant)
        mfg_tenant = db.query(MfgTenant).filter_by(id="T-MFG").first()
        if not mfg_tenant:
            mfg_tenant = MfgTenant(
                id="T-MFG",
                name="Akdeniz Süt & Gıda Sanayi Tic. A.Ş.",
                timezone="Europe/Istanbul"
            )
            db.add(mfg_tenant)
            db.flush()
        print(f"  -> Üretici Kiracı: {mfg_tenant.name} ({mfg_tenant.id})")

        # B. Perakende Şirket (Retail Tenant)
        ret_tenant = db.query(RetailTenant).filter_by(id="T-RET").first()
        if not ret_tenant:
            ret_tenant = RetailTenant(
                id="T-RET",
                code="GURME_SAR",
                name="Gurme Şarküteri Gıda Dağıtım A.Ş.",
                tax_number="9876543210"
            )
            db.add(ret_tenant)
            db.flush()
        print(f"  -> Perakende Kiracı: {ret_tenant.name} ({ret_tenant.id})")

        # C. Güvenlik İzolasyon Kiracısı (Isolated Third-Party Tenant for Cross-Tenant Test)
        other_tenant = db.query(RetailTenant).filter_by(id="T-OTHER").first()
        if not other_tenant:
            other_tenant = RetailTenant(
                id="T-OTHER",
                code="RAKIP_GIDA",
                name="Rakip Gıda Dağıtım Ltd. Şti.",
                tax_number="1112223334"
            )
            db.add(other_tenant)
            db.flush()
        print(f"  -> İzolasyon Kiracısı: {other_tenant.name} ({other_tenant.id})")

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
            ("BR-KDK", "KADIKOY", "Kadıköy Şubesi (Merkez)", Decimal("55000.00")),
            ("BR-BSK", "BESIKTAS", "Beşiktaş Çarşı Şubesi", Decimal("40000.00")),
            ("BR-BKR", "BAKIRKOY", "Bakırköy Sahil Şubesi", Decimal("35000.00")),
        ]
        for b_id, b_code, b_name, b_target in branch_specs:
            br = db.query(Branch).filter_by(id=b_id).first()
            if not br:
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

        # Rakip şirket için izole şube
        other_br = db.query(Branch).filter_by(id="BR-OTHER-01").first()
        if not other_br:
            other_br = Branch(
                id="BR-OTHER-01",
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
        for c_id, c_code, c_name, c_desc in cat_defs:
            cat = db.query(ProductCategory).filter_by(id=c_id).first()
            if not cat:
                cat = ProductCategory(id=c_id, tenant_id=ret_tenant.id, code=c_code, name=c_name, description=c_desc)
                db.add(cat)
                db.flush()
            categories[c_id] = cat

        # 8 Ana Ürün (Hem Şarküteri satışında hem Üretim çıktısında kullanılır)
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
        for p_id, c_id, bcode, sku, name, unit, is_w, shelf, min_s, v_id in product_defs:
            prod = db.query(Product).filter_by(id=p_id).first()
            if not prod:
                prod = Product(
                    id=p_id,
                    tenant_id=ret_tenant.id,
                    category_id=c_id,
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
            products[p_id] = prod
        print(f"  -> {len(products)} Ürün modeli oluşturuldu.")

        # =========================================================================
        # 4. ŞARKÜTERİ PARTİLERİ (LOTS), SATIŞ, FİRE VE KESİM VERİLERİ
        # =========================================================================
        print("\n[4/5] Şarküteri Partileri, FEFO, Satış ve Fire Kayıtları Üretiliyor...")
        
        # Temiz başlangıç — Yalnızca onaylı test kiracılarının kayıtları silinir!
        test_ret_ids = [ret_tenant.id, other_tenant.id]
        for tid in test_ret_ids:
            TestDatabaseGuard.assert_tenant_is_test(tid)

        test_tx_ids = [t[0] for t in db.query(SalesTransaction.id).filter(SalesTransaction.tenant_id.in_(test_ret_ids)).all()]
        if test_tx_ids:
            test_item_ids = [i[0] for i in db.query(SalesItem.id).filter(SalesItem.transaction_id.in_(test_tx_ids)).all()]
            if test_item_ids:
                db.query(SalesItemBatchAllocation).filter(SalesItemBatchAllocation.sales_item_id.in_(test_item_ids)).delete(synchronize_session=False)
            db.query(SalesItem).filter(SalesItem.transaction_id.in_(test_tx_ids)).delete(synchronize_session=False)
            db.query(SalesTransaction).filter(SalesTransaction.id.in_(test_tx_ids)).delete(synchronize_session=False)

        test_batch_ids = [b[0] for b in db.query(ProductBatch.id).filter(ProductBatch.tenant_id.in_(test_ret_ids)).all()]
        if test_batch_ids:
            db.query(SalesItemBatchAllocation).filter(SalesItemBatchAllocation.batch_id.in_(test_batch_ids)).delete(synchronize_session=False)

        db.query(SpoilageRecord).filter(SpoilageRecord.tenant_id.in_(test_ret_ids)).delete(synchronize_session=False)
        db.query(CuttingAndPrepLog).filter(CuttingAndPrepLog.tenant_id.in_(test_ret_ids)).delete(synchronize_session=False)
        db.query(InventoryMovement).filter(InventoryMovement.tenant_id.in_(test_ret_ids)).delete(synchronize_session=False)
        db.query(ProductBatch).filter(ProductBatch.tenant_id.in_(test_ret_ids)).delete(synchronize_session=False)
        db.commit()

        kdk_id = branches["KADIKOY"].id
        bsk_id = branches["BESIKTAS"].id
        bkr_id = branches["BAKIRKOY"].id

        # 4.1. Senaryo 1 & 2: Normal ve Yüksek Satışlı Partiler
        b1 = ProductBatch(
            id="LOT-EZN-01",
            tenant_id=ret_tenant.id,
            branch_id=kdk_id,
            product_id="PRD-EZN-01",
            batch_code="LOT-EZN-202611-01",
            received_date=ref_date - timedelta(days=5),
            expiration_date=ref_date + timedelta(days=45),
            initial_quantity=Decimal("150.000"),
            current_quantity=Decimal("110.000"),
            unit_cost_ex_vat=Decimal("200.00"),  # 200 TL / kg maliyet
            is_active=True
        )
        b2 = ProductBatch(
            id="LOT-KAS-01",
            tenant_id=ret_tenant.id,
            branch_id=kdk_id,
            product_id="PRD-KAS-01",
            batch_code="LOT-KAS-202610-01",
            received_date=ref_date - timedelta(days=20),
            expiration_date=ref_date + timedelta(days=70),
            initial_quantity=Decimal("80.000"),
            current_quantity=Decimal("60.000"),
            unit_cost_ex_vat=Decimal("263.64"),  # 290 TL KDV dahil / 1.10
            is_active=True
        )
        b3 = ProductBatch(
            id="LOT-PAS-01",
            tenant_id=ret_tenant.id,
            branch_id=kdk_id,
            product_id="PRD-PAS-01",
            batch_code="LOT-PAS-202610-02",
            received_date=ref_date - timedelta(days=10),
            expiration_date=ref_date + timedelta(days=80),
            initial_quantity=Decimal("40.000"),
            current_quantity=Decimal("28.000"),
            unit_cost_ex_vat=Decimal("590.91"),  # 650 TL KDV dahil
            is_active=True
        )
        b4 = ProductBatch(
            id="LOT-SUC-01",
            tenant_id=ret_tenant.id,
            branch_id=bsk_id,
            product_id="PRD-SUC-01",
            batch_code="LOT-SUC-202611-01",
            received_date=ref_date - timedelta(days=7),
            expiration_date=ref_date + timedelta(days=50),
            initial_quantity=Decimal("60.000"),
            current_quantity=Decimal("45.000"),
            unit_cost_ex_vat=Decimal("345.45"),
            is_active=True
        )

        # 4.2. Senaryo 3: Kritik Stok (Emniyet seviyesinin altında)
        b_crit = ProductBatch(
            id="LOT-ZYT-CRIT",
            tenant_id=ret_tenant.id,
            branch_id=kdk_id,
            product_id="PRD-ZYT-01",
            batch_code="LOT-ZYT-CRIT-01",
            received_date=ref_date - timedelta(days=30),
            expiration_date=ref_date + timedelta(days=120),
            initial_quantity=Decimal("100.000"),
            current_quantity=Decimal("12.500"),  # min_stock 40.000 -> Kritik stok!
            unit_cost_ex_vat=Decimal("138.61"),  # KDV %1
            is_active=True
        )

        # 4.3. Senaryo 4: Stok Fazlası (Devir hızı çok düşük)
        b_over = ProductBatch(
            id="LOT-AMB-OVER",
            tenant_id=ret_tenant.id,
            branch_id=kdk_id,
            product_id="PRD-AMB-01",
            batch_code="LOT-AMB-OVER-01",
            received_date=ref_date - timedelta(days=90),
            expiration_date=ref_date + timedelta(days=300),
            initial_quantity=Decimal("5000.000"),
            current_quantity=Decimal("4850.000"),  # 3 aylık tüketim 150 adet -> Aşırı stok fazlası!
            unit_cost_ex_vat=Decimal("0.73"),
            is_active=True
        )

        # 4.4. Senaryo 5: Yaklaşan SKT (Kalan gün 4 gün -> Uyarı/Sarı Radar)
        b_skt_warn = ProductBatch(
            id="LOT-MEZ-WARN",
            tenant_id=ret_tenant.id,
            branch_id=kdk_id,
            product_id="PRD-MEZ-01",
            batch_code="LOT-MEZ-WARN-01",
            received_date=ref_date - timedelta(days=6),
            expiration_date=ref_date + timedelta(days=4),  # 4 gün kaldı!
            initial_quantity=Decimal("30.000"),
            current_quantity=Decimal("18.500"),
            unit_cost_ex_vat=Decimal("81.82"),
            is_active=True
        )

        # 4.5. Senaryo 6: SKT'si Geçmiş Parti (Karantina / Derhal İade)
        b_skt_exp = ProductBatch(
            id="LOT-SUT-EXP",
            tenant_id=ret_tenant.id,
            branch_id=bsk_id,
            product_id="PRD-SUT-01",
            batch_code="LOT-SUT-EXP-01",
            received_date=ref_date - timedelta(days=10),
            expiration_date=ref_date - timedelta(days=2),  # 2 gün önce dolmuş!
            initial_quantity=Decimal("50.000"),
            current_quantity=Decimal("14.000"),
            unit_cost_ex_vat=Decimal("23.76"),
            is_active=True
        )

        # 4.6. Senaryo 8 & 9: Alış Maliyeti Artışı & Marj Erimesi Partisi
        b_cost_hike = ProductBatch(
            id="LOT-EZN-HIKE",
            tenant_id=ret_tenant.id,
            branch_id=bkr_id,
            product_id="PRD-EZN-01",
            batch_code="LOT-EZN-HIKE-01",
            received_date=ref_date - timedelta(days=1),
            expiration_date=ref_date + timedelta(days=50),
            initial_quantity=Decimal("100.000"),
            current_quantity=Decimal("95.000"),
            unit_cost_ex_vat=Decimal("263.64"),  # Eski maliyet: 200.00 -> %31.8 artış!
            is_active=True
        )

        for b in [b1, b2, b3, b4, b_crit, b_over, b_skt_warn, b_skt_exp, b_cost_hike]:
            db.add(b)
        db.flush()

        # 4.7. Satış İşlemleri
        # İşlem 1 (Kadıköy): Ezine Peyniri + Eski Kaşar
        tx1 = SalesTransaction(
            id="TX-202611-001",
            tenant_id=ret_tenant.id,
            branch_id=kdk_id,
            receipt_no="FIS-1001",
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

        # Item 1: 2.5 kg Ezine Peyniri (Satış: 380 TL/kg)
        item1 = SalesItem(
            id="TXI-001",
            transaction_id=tx1.id,
            product_id="PRD-EZN-01",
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
            id="ALC-001",
            sales_item_id=item1.id,
            batch_id=b1.id,
            allocated_quantity=Decimal("2.500"),
            unit_cost=Decimal("200.00"),
            total_cost=Decimal("500.00"),
            allocation_method="FEFO"
        )
        db.add(alloc1)

        # Item 2: 1.25 kg Eski Kaşar (Satış: 520 TL/kg)
        item2 = SalesItem(
            id="TXI-002",
            transaction_id=tx1.id,
            product_id="PRD-KAS-01",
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
            id="ALC-002",
            sales_item_id=item2.id,
            batch_id=b2.id,
            allocated_quantity=Decimal("1.250"),
            unit_cost=Decimal("263.64"),
            total_cost=Decimal("329.55"),
            allocation_method="FEFO"
        )
        db.add(alloc2)

        # İşlem 2: Yüksek Ciro Senaryosu (Kadıköy Şubesi Toplu Satış -> Hedef 55.000, Ciro 70.000 TL)
        tx2 = SalesTransaction(
            id="TX-202611-002",
            tenant_id=ret_tenant.id,
            branch_id=kdk_id,
            receipt_no="FIS-1002",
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
            id="TXI-003",
            transaction_id=tx2.id,
            product_id="PRD-EZN-01",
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
            id="ALC-003",
            sales_item_id=item3.id,
            batch_id=b1.id,
            allocated_quantity=Decimal("180.000"),
            unit_cost=Decimal("200.00"),
            total_cost=Decimal("36000.00"),
            allocation_method="FEFO"
        )
        db.add(alloc3)

        # 4.8. Senaryo 7: Yüksek Fire Kaydı (Soğuk Zincir Bozulması)
        spoilage1 = SpoilageRecord(
            id="SPOIL-001",
            tenant_id=ret_tenant.id,
            branch_id=kdk_id,
            product_id="PRD-EZN-01",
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

        # Normal kesim firesi (0.350 kg)
        spoilage2 = SpoilageRecord(
            id="SPOIL-002",
            tenant_id=ret_tenant.id,
            branch_id=kdk_id,
            product_id="PRD-KAS-01",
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

        # 4.9. Kesim ve Hazırlık
        cut_log = CuttingAndPrepLog(
            id="CUT-001",
            tenant_id=ret_tenant.id,
            branch_id=kdk_id,
            parent_product_id="PRD-EZN-01",
            parent_batch_id=b1.id,
            parent_consumed_qty=Decimal("10.000"),
            parent_unit_cost=Decimal("200.00"),
            child_product_id="PRD-EZN-01",
            child_batch_id=b1.id,
            net_produced_qty=Decimal("9.700"),
            prep_loss_qty=Decimal("0.300"),
            new_effective_unit_cost=Decimal("206.19"),
            operation_time=datetime.combine(ref_date, datetime.min.time()) + timedelta(hours=9, minutes=0)
        )
        db.add(cut_log)

        # =========================================================================
        # 5. ÜRETİM MODÜLÜ VERİLERİ (T-MFG: MAKİNE, DURUŞ, ÜRETİM EMİRLERİ)
        # =========================================================================
        print("\n[5/5] Üretim Verileri, AI4I Makine Duruşları ve Siparişler Yapılandırılıyor...")
        
        # Temiz başlangıç — Yalnızca onaylı test kiracısı (T-MFG) temizlenir
        TestDatabaseGuard.assert_tenant_is_test(mfg_tenant.id)
        db.query(DowntimeRecord).filter(DowntimeRecord.tenant_id == mfg_tenant.id).delete(synchronize_session=False)
        db.query(ProductionRecord).filter(ProductionRecord.tenant_id == mfg_tenant.id).delete(synchronize_session=False)
        db.query(OrderRecord).filter(OrderRecord.tenant_id == mfg_tenant.id).delete(synchronize_session=False)
        db.query(UploadBatch).filter(UploadBatch.tenant_id == mfg_tenant.id).delete(synchronize_session=False)
        db.commit()

        ubatch = UploadBatch(
            id="UBATCH-MFG-001",
            tenant_id=mfg_tenant.id,
            file_name="akdeniz_gunluk_uretim_20261105.xlsx",
            file_hash="e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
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

        # 5.1. Senaryo 10: Makine Arızası (AI4I HDF Eşleşmeli 120 dk Paketleme Duruşu)
        dt_hdf = DowntimeRecord(
            id="DT-AI4I-01",
            batch_id=ubatch.id,
            tenant_id=mfg_tenant.id,
            record_date=ref_date,
            shift="Vardiya 1",
            machine_code="MAK-PAK-01",
            category="UNPLANNED",
            reason="Isı Dağılımı ve Aşırı Isınma Arızası (AI4I HDF UDI 315)",
            duration_min=120.0,
            root_cause_notes="Vakum çenesi rezistans sıcaklık dağılımı bozuldu, soğutma sıvısı seviyesi düşüktü."
        )
        db.add(dt_hdf)

        # 5.2. Senaryo 11: Kronik Duruşlar (Tekrarlayan Mikro Duruşlar)
        for i in range(1, 9):
            dt_micro = DowntimeRecord(
                id=f"DT-CHRONIC-{i:02d}",
                batch_id=ubatch.id,
                tenant_id=mfg_tenant.id,
                record_date=ref_date,
                shift="Vardiya 2",
                machine_code="MAK-KES-01",
                category="UNPLANNED",
                reason="Film Sıkışması ve Bıçak Temizliği",
                duration_min=10.0,
                root_cause_notes=f"Kronik besleme hatası tekrar {i}"
            )
            db.add(dt_micro)

        # 5.3. Senaryo 12: Hedef Üretim Altında Kalma (<%85 Attainment)
        pr_under = ProductionRecord(
            id="PR-UNDER-01",
            batch_id=ubatch.id,
            tenant_id=mfg_tenant.id,
            record_date=ref_date,
            shift="Vardiya 1",
            work_center="VAKUM-PAKETLEME",
            machine_code="MAK-PAK-01",
            product_code="PRD-EZN-01",
            product_name="Ezine Klasik Beyaz Peynir (Vakumlu 500g)",
            planned_qty=1000.0,
            actual_qty=720.0,  # Attainment: %72.0 (< 85% -> CRITICAL)
            good_qty=680.0,
            scrap_qty=40.0,
            planned_runtime_min=480.0,
            actual_runtime_min=360.0,
            raw_extra={"recipe_code": "REC-EZN-VAK-01"}
        )
        db.add(pr_under)

        # 5.4. Senaryo 13: Reçete ve Sarfiyat Sapması (%14 fazla hammadde sarfiyatı)
        pr_recipe_var = ProductionRecord(
            id="PR-RECIPE-01",
            batch_id=ubatch.id,
            tenant_id=mfg_tenant.id,
            record_date=ref_date,
            shift="Vardiya 1",
            work_center="MAYALAMA-HATTI",
            machine_code="MAK-MAY-01",
            product_code="PRD-KAS-01",
            product_name="Kars Eski Kaşar Peyniri (Kelle)",
            planned_qty=500.0,
            actual_qty=510.0,
            good_qty=500.0,
            scrap_qty=10.0,
            planned_runtime_min=480.0,
            actual_runtime_min=480.0,
            raw_extra={
                "recipe_code": "REC-KAS-KEL-01",
                "standard_milk_per_kg": 10.5,
                "actual_milk_per_kg": 12.0,  # %14.2 sapma
                "variance_reason": "Süt yağ ve kuru madde oranındaki mevsimsel düşüklük"
            }
        )
        db.add(pr_recipe_var)

        # 5.5. Senaryo 14: Yüksek Iskarta / Kalite Reddi (Scrap > %10)
        pr_scrap = ProductionRecord(
            id="PR-SCRAP-01",
            batch_id=ubatch.id,
            tenant_id=mfg_tenant.id,
            record_date=ref_date,
            shift="Vardiya 2",
            work_center="KELLE-KESIM",
            machine_code="MAK-KES-01",
            product_code="PRD-PAS-01",
            product_name="Kayseri Çemenli Dilimli Pastırma",
            planned_qty=300.0,
            actual_qty=280.0,
            good_qty=238.0,
            scrap_qty=42.0,  # Scrap Rate: 42/280 = %15.0 (Eşik: %3.5)
            planned_runtime_min=480.0,
            actual_runtime_min=450.0,
            raw_extra={"defect_type": "Dilim Kalınlığı ve Çemen Dağılması"}
        )
        db.add(pr_scrap)

        # 5.6. Senaryo 15: Sevkiyat Gecikmesi (Delayed Order)
        ord_delayed = OrderRecord(
            id="ORD-DEL-01",
            batch_id=ubatch.id,
            tenant_id=mfg_tenant.id,
            order_no="SIP-202611-101",
            customer_name="Gurme Şarküteri Gıda Dağıtım A.Ş.",
            product_code="PRD-EZN-01",
            order_qty=250.0,
            delivered_qty=0.0,
            planned_delivery_date=ref_date - timedelta(days=2),  # 2 gün önce teslim edilmeliydi!
            actual_delivery_date=None,
            status="DELAYED"
        )
        db.add(ord_delayed)

        ord_ontime = OrderRecord(
            id="ORD-ONT-01",
            batch_id=ubatch.id,
            tenant_id=mfg_tenant.id,
            order_no="SIP-202611-102",
            customer_name="Gurme Şarküteri Gıda Dağıtım A.Ş.",
            product_code="PRD-KAS-01",
            order_qty=100.0,
            delivered_qty=100.0,
            planned_delivery_date=ref_date,
            actual_delivery_date=ref_date,
            status="DELIVERED"
        )
        db.add(ord_ontime)

        # =========================================================================
        # 6. İZOLASYON KİRACISI VERİLERİ (T-OTHER - Cross Tenant Test İspatı)
        # =========================================================================
        other_batch = ProductBatch(
            id="LOT-OTHER-99",
            tenant_id=other_tenant.id,
            branch_id="BR-OTHER-01",
            product_id="PRD-EZN-01",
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
        print("\n[+] Tüm test kayıtları başarıyla veritabanına işlendi.")

        # =========================================================================
        # 7. JSON FİKSTÜRLERİNE DIŞA AKTARIM
        # =========================================================================
        retail_export = {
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

        print(f"[+] Fikstürler kaydedildi: {TRANSFORMED_DIR}")

    except Exception as e:
        db.rollback()
        print(f"[!] HATA OLUŞTU: {e}")
        raise
    finally:
        db.close()


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="SabahBrifingiAI — Tam Test Veri Paketi Üreticisi")
    parser.add_argument(
        "--db-path",
        default=None,
        help="Test veritabanı dosya yolu (Varsayılan: In-Memory SQLite). Örn: data/test_data/sabah_test.db"
    )
    args = parser.parse_args()

    # Ortam değişkeni zorunluluğu: SABAH_ENV=test olmalıdır
    if os.getenv("SABAH_ENV") != "test":
        print("\n" + "=" * 80)
        print("🚨 GÜVENLİK ENGELİ: Test Veri Üreticisi Reddedildi!")
        print("Bu araç yalnızca test ortamında çalıştırılabilir (SABAH_ENV=test).")
        print("Üretim veya geliştirme ortamında çalıştırılması kesinlikle engellenmiştir.")
        print("\nÇalıştırmak için lütfen test ortam değişkenini belirleyiniz:")
        print("  PowerShell: $env:SABAH_ENV='test'; .venv\\Scripts\\python scripts\\generate_comprehensive_test_package.py")
        print("=" * 80 + "\n")
        sys.exit(1)

    target_path = args.db_path or str(ROOT / "data" / "test_data" / "sabah_test.db")
    test_engine, TestSessionLocal = TestDatabaseGuard.create_safe_test_engine(db_path=target_path)
    test_session = TestSessionLocal()
    generate_comprehensive_test_data(target_engine=test_engine, target_session=test_session)
