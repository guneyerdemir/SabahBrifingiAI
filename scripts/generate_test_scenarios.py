"""
SabahBrifingiAI — Çoklu Senaryo Test Verisi Üretici ve Doğrulayıcı
Şarküteri (Perakende) ve Üretim modülleri için 8 farklı gerçekçi test senaryosu
(Excel/CSV) üretir, bunları izole :memory: SQLite veritabanında otomatik doğrular
ve isteğe bağlı olarak EXE için izole sandbox klasörleri hazırlar.

GÜVENLİK: Gerçek/varsayılan data/storage/sabah_brifingi.db ve data/backups/ klasörlerine ASLA dokunmaz.
"""

import os
import sys
import argparse
from pathlib import Path
from decimal import Decimal
from datetime import date, datetime, timedelta
import pandas as pd
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.app.models.base import Base
from backend.app.models.production import Tenant, UploadBatch, ProductionRecord, DowntimeRecord, OrderRecord
from backend.app.models.retail import (
    RetailTenant, Branch, VatRate, ProductCategory, Product, ProductBatch,
    SalesTransaction, SalesItem, SpoilageRecord
)
from backend.app.adapters.data_recognition_engine import DataRecognitionEngine
from backend.app.adapters.retail_excel_adapter import RetailExcelAdapter
from backend.app.adapters.excel_adapter import ExcelAdapter
from backend.app.analytics.retail_kpi_engine import allocate_sales_item_fefo, calculate_branch_daily_kpis
from backend.app.reporting.retail_briefing_generator import generate_retail_morning_briefing
from backend.app.reporting.briefing_generator import generate_morning_briefing


SCENARIO_ROOT = ROOT_DIR / "data" / "sample" / "senaryolar"
RETAIL_DIR = SCENARIO_ROOT / "sarkuteri"
MFG_DIR = SCENARIO_ROOT / "uretim"


def generate_scenario_files() -> dict:
    """8 gerçekçi test senaryosu Excel/CSV dosyasını data/sample/senaryolar/ altına üretir."""
    RETAIL_DIR.mkdir(parents=True, exist_ok=True)
    MFG_DIR.mkdir(parents=True, exist_ok=True)

    today = date.today()
    yesterday = today - timedelta(days=1)
    y_iso = yesterday.isoformat()
    y_tr = yesterday.strftime("%d.%m.%Y")

    generated = {}

    # ------------------------------------------------------------------
    # ŞARKÜTERİ SENARYOLARI (S1 - S5)
    # ------------------------------------------------------------------
    # S1: Normal sağlıklı gün (Türkçe Excel)
    s1_path = RETAIL_DIR / "S1_normal_gun_kadikoy.xlsx"
    pd.DataFrame([
        {"Fiş No": "KDK-1001", "Tarih": y_iso, "Barkod": "8690001001", "Stok Kodu": "PEY-EZINE", "Ürün Adı": "Ezine Tam Yağlı Beyaz Peynir", "Miktar": 2.5, "Birim": "KG", "Birim Fiyat": 420.00, "İndirim": 0.00, "Ödeme": "KREDİ KARTI"},
        {"Fiş No": "KDK-1001", "Tarih": y_iso, "Barkod": "8690001002", "Stok Kodu": "PEY-KASAR", "Ürün Adı": "Eski Kaşar Peyniri", "Miktar": 1.2, "Birim": "KG", "Birim Fiyat": 560.00, "İndirim": 20.00, "Ödeme": "KREDİ KARTI"},
        {"Fiş No": "KDK-1002", "Tarih": y_iso, "Barkod": "8690001003", "Stok Kodu": "ET-PASTIRMA", "Ürün Adı": "Kayseri Antrikot Pastırma", "Miktar": 0.6, "Birim": "KG", "Birim Fiyat": 1850.00, "İndirim": 0.00, "Ödeme": "NAKİT"},
        {"Fiş No": "KDK-1003", "Tarih": y_iso, "Barkod": "8690001004", "Stok Kodu": "ZEY-GEMLIK", "Ürün Adı": "Gemlik Yağlı Siyah Zeytin", "Miktar": 3.0, "Birim": "KG", "Birim Fiyat": 290.00, "İndirim": 15.00, "Ödeme": "KREDİ KARTI"},
        {"Fiş No": "KDK-1004", "Tarih": y_iso, "Barkod": "8690001005", "Stok Kodu": "ET-SUCUK", "Ürün Adı": "Fermente Kangal Sucuk", "Miktar": 4, "Birim": "ADET", "Birim Fiyat": 340.00, "İndirim": 0.00, "Ödeme": "YEMEK KARTI"},
    ]).to_excel(s1_path, index=False)
    generated["S1"] = s1_path

    # S2: Türkçe noktalı virgül (;) ve virgüllü ondalık CSV
    s2_path = RETAIL_DIR / "S2_yuksek_satis_noktali_virgul_besiktas.csv"
    s2_path.write_text(
        "Fiş No;Tarih;Barkod;Stok Kodu;Ürün Adı;Miktar;Birim;Birim Fiyat;İndirim\n"
        f"BSK-2001;{y_tr};8690001001;PEY-EZINE;Ezine Tam Yağlı Beyaz Peynir;4,5;KG;420,00;0,00\n"
        f"BSK-2002;{y_tr};8690001003;ET-PASTIRMA;Kayseri Antrikot Pastırma;1,8;KG;1.850,00;50,00\n"
        f"BSK-2003;{y_tr};8690001002;PEY-KASAR;Eski Kaşar Peyniri;3,25;KG;560,00;0,00\n"
        f"BSK-2004;{y_tr};8690001004;ZEY-GEMLIK;Gemlik Yağlı Siyah Zeytin;5,0;KG;290,50;25,00\n",
        encoding="utf-8-sig"
    )
    generated["S2"] = s2_path

    # S3: İngilizce sütun başlıklı ERP dışa aktarımı
    s3_path = RETAIL_DIR / "S3_ingilizce_erp_cikti_bakirkoy.xlsx"
    pd.DataFrame([
        {"Date": y_iso, "Invoice No": "BKR-3001", "Barcode": "8690001001", "SKU": "PEY-EZINE", "Product Name": "Ezine White Cheese", "Quantity": 3.0, "Unit": "KG", "Unit Price": 420.00},
        {"Date": y_iso, "Invoice No": "BKR-3002", "Barcode": "8690001003", "SKU": "ET-PASTIRMA", "Product Name": "Kayseri Pastirma", "Quantity": 0.9, "Unit": "KG", "Unit Price": 1850.00},
        {"Date": y_iso, "Invoice No": "BKR-3003", "Barcode": "8690001005", "SKU": "ET-SUCUK", "Product Name": "Fermented Sucuk", "Quantity": 6, "Unit": "ADET", "Unit Price": 340.00},
    ]).to_excel(s3_path, index=False)
    generated["S3"] = s3_path

    # S4: Hatalı / bozuk satırlar karışık CSV (karantina ve hata raporu testi)
    s4_path = RETAIL_DIR / "S4_hatali_ve_bozuk_satirlar.csv"
    s4_path.write_text(
        "Tarih;Fiş No;Barkod;Ürün Adı;Miktar;Birim;Birim Fiyat\n"
        f"{y_iso};ERR-4001;8690001001;Ezine Beyaz Peynir;2,0;KG;420,00\n"
        f"BOZUK_TARIH;ERR-4002;8690001002;Eski Kaşar;BES_KILO;KG;560,00\n"
        f"{y_iso};ERR-4003;8690001003;Pastırma;-1,5;KG;1850,00\n"
        f"{y_iso};;8690001004;Siyah Zeytin;3,0;KG;290,00\n"
        f"{y_iso};ERR-4005;8690001005;Kangal Sucuk;2;ADET;340,00\n",
        encoding="utf-8-sig"
    )
    generated["S4"] = s4_path

    # S5: Yetersiz stok -> FEFO RECONCILIATION_REQ mutabakat senaryosu
    s5_path = RETAIL_DIR / "S5_yetersiz_stok_fefo_mutabakat.xlsx"
    pd.DataFrame([
        {"Fiş No": "MUT-5001", "Tarih": y_iso, "Barkod": "8690001001", "Stok Kodu": "PEY-EZINE", "Ürün Adı": "Ezine Tam Yağlı Beyaz Peynir", "Miktar": 250.0, "Birim": "KG", "Birim Fiyat": 420.00},
    ]).to_excel(s5_path, index=False)
    generated["S5"] = s5_path

    # ------------------------------------------------------------------
    # ÜRETİM SENARYOLARI (U1 - U3)
    # ------------------------------------------------------------------
    # U1: Yüksek verimlilik, normal gün
    u1_path = MFG_DIR / "U1_yuksek_verimlilik_normal_gun.xlsx"
    pd.DataFrame([
        {"Tarih": y_iso, "Vardiya": "Vardiya 1", "Hat": "Enjeksiyon", "Makine Kodu": "ENJ-01", "Ürün Kodu": "PRD-101", "Ürün Adı": "Kablo Klipsi", "Planlanan Adet": 5000, "Gerçekleşen Adet": 4920, "Sağlam Adet": 4870, "Fire Adedi": 50, "Planlanan Süre (dk)": 480, "Gerçekleşen Süre (dk)": 465},
        {"Tarih": y_iso, "Vardiya": "Vardiya 1", "Hat": "Enjeksiyon", "Makine Kodu": "ENJ-02", "Ürün Kodu": "PRD-102", "Ürün Adı": "Sigorta Kutusu", "Planlanan Adet": 3500, "Gerçekleşen Adet": 3420, "Sağlam Adet": 3380, "Fire Adedi": 40, "Planlanan Süre (dk)": 480, "Gerçekleşen Süre (dk)": 470},
        {"Tarih": y_iso, "Vardiya": "Vardiya 2", "Hat": "CNC", "Makine Kodu": "CNC-01", "Ürün Kodu": "PRD-201", "Ürün Adı": "Hidrolik Valf", "Planlanan Adet": 1200, "Gerçekleşen Adet": 1180, "Sağlam Adet": 1168, "Fire Adedi": 12, "Planlanan Süre (dk)": 480, "Gerçekleşen Süre (dk)": 468},
        {"Tarih": y_iso, "Vardiya": "Vardiya 2", "Hat": "Pres", "Makine Kodu": "PRS-01", "Ürün Kodu": "PRD-301", "Ürün Adı": "Metal Braket L", "Planlanan Adet": 6000, "Gerçekleşen Adet": 5850, "Sağlam Adet": 5790, "Fire Adedi": 60, "Planlanan Süre (dk)": 480, "Gerçekleşen Süre (dk)": 460},
    ]).to_excel(u1_path, index=False)
    generated["U1"] = u1_path

    # U2: Darboğaz, yüksek fire (%5+) ve kritik plansız duruşlar
    u2_path = MFG_DIR / "U2_darbogaz_yuksek_fire_ve_durus.xlsx"
    pd.DataFrame([
        {"Tarih": y_iso, "Vardiya": "Vardiya 1", "Hat": "Enjeksiyon", "Makine Kodu": "ENJ-01", "Ürün Kodu": "PRD-101", "Ürün Adı": "Kablo Klipsi", "Planlanan Adet": 5000, "Gerçekleşen Adet": 4650, "Sağlam Adet": 4540, "Fire Adedi": 110, "Planlanan Süre (dk)": 480, "Gerçekleşen Süre (dk)": 435, "Duruş Süresi (dk)": 45, "Duruş Nedeni": "Hammadde Bekleme"},
        {"Tarih": y_iso, "Vardiya": "Vardiya 1", "Hat": "Enjeksiyon", "Makine Kodu": "ENJ-02", "Ürün Kodu": "PRD-102", "Ürün Adı": "Sigorta Kutusu", "Planlanan Adet": 4000, "Gerçekleşen Adet": 2800, "Sağlam Adet": 2580, "Fire Adedi": 220, "Planlanan Süre (dk)": 480, "Gerçekleşen Süre (dk)": 330, "Duruş Süresi (dk)": 150, "Duruş Nedeni": "Kalıp Sıcaklık Sensör Arızası"},
        {"Tarih": y_iso, "Vardiya": "Vardiya 2", "Hat": "Pres", "Makine Kodu": "PRS-01", "Ürün Kodu": "PRD-301", "Ürün Adı": "Metal Braket L", "Planlanan Adet": 7000, "Gerçekleşen Adet": 5100, "Sağlam Adet": 4760, "Fire Adedi": 340, "Planlanan Süre (dk)": 480, "Gerçekleşen Süre (dk)": 370, "Duruş Süresi (dk)": 110, "Duruş Nedeni": "Hidrolik Basınç Düşmesi"},
    ]).to_excel(u2_path, index=False)
    generated["U2"] = u2_path

    # U3: Noktalı virgüllü CSV üretim + duruş + geciken siparişler
    u3_path = MFG_DIR / "U3_geciken_siparisler_ve_uretim.csv"
    late_date = (today - timedelta(days=2)).isoformat()
    due_today = today.isoformat()
    u3_path.write_text(
        "Tarih;Vardiya;Makine Kodu;Ürün Kodu;Planlanan Adet;Gerçekleşen Adet;Fire Adedi;Duruş Süresi (dk);Duruş Nedeni;Sipariş No;Müşteri;Sipariş Adedi;Teslim Edilen;Planlanan Termin\n"
        f"{y_iso};V1;ENJ-02;PRD-102;4000;3100;190;95;Kalıp Değişimi;SIP-9001;Borusan Otomotiv;5000;3200;{late_date}\n"
        f"{y_iso};V1;CNC-01;PRD-201;1500;1280;45;65;Takım Kırılması;SIP-9002;Schneider Elektrik;3000;2400;{due_today}\n"
        f"{y_iso};V2;PRS-01;PRD-301;6000;5400;120;30;Planlı Bakım;SIP-9003;ECA Pres Valf;2500;2500;{due_today}\n",
        encoding="utf-8-sig"
    )
    generated["U3"] = u3_path

    return generated


def verify_all_scenarios(generated: dict) -> list:
    """Tüm 8 senaryoyu izole :memory: SQLite veritabanında uçtan uca doğrular."""
    results = []
    eng = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=eng)
    Session = sessionmaker(autocommit=False, autoflush=False, bind=eng)
    db = Session()

    try:
        # İzole şarküteri master datası
        t = RetailTenant(id="T-SCEN", code="SCEN_RET", name="Senaryo Şarküteri A.Ş.")
        db.add(t)
        db.flush()
        br = Branch(id="BR-SCEN-1", tenant_id=t.id, code="KDK", name="Kadıköy Şubesi", target_daily_turnover=Decimal("10000.00"), is_active=True)
        db.add(br)
        vat = VatRate(name="Gıda %10", rate=Decimal("0.1000"))
        db.add(vat)
        cat = ProductCategory(id="CAT-SCEN", tenant_id=t.id, code="GEN", name="Şarküteri")
        db.add(cat)
        db.flush()

        prods = [
            ("8690001001", "PEY-EZINE", "Ezine Tam Yağlı Beyaz Peynir", "KG", Decimal("50.000"), Decimal("280.0000")),
            ("8690001002", "PEY-KASAR", "Eski Kaşar Peyniri", "KG", Decimal("30.000"), Decimal("390.0000")),
            ("8690001003", "ET-PASTIRMA", "Kayseri Antrikot Pastırma", "KG", Decimal("15.000"), Decimal("1350.0000")),
            ("8690001004", "ZEY-GEMLIK", "Gemlik Yağlı Siyah Zeytin", "KG", Decimal("40.000"), Decimal("180.0000")),
            ("8690001005", "ET-SUCUK", "Fermente Kangal Sucuk", "ADET", Decimal("60.000"), Decimal("220.0000")),
        ]
        for bc, sku, name, unit, qty, cost in prods:
            p = Product(tenant_id=t.id, category_id=cat.id, vat_rate_id=vat.id, barcode=bc, sku_code=sku, name=name, unit=unit)
            db.add(p)
            db.flush()
            db.add(ProductBatch(
                tenant_id=t.id, branch_id=br.id, product_id=p.id,
                batch_code=f"LOT-{sku}", expiration_date=date.today() + timedelta(days=20),
                initial_quantity=qty, current_quantity=qty, unit_cost_ex_vat=cost, is_active=True
            ))
        db.commit()

        # S1 doğrulama
        p1 = RetailExcelAdapter.parse_and_validate(generated["S1"])
        c1 = RetailExcelAdapter.commit_to_database(db, p1, t.id, br.id, imported_by="verifier")
        assert c1["committed_receipts_count"] == 4 and c1["reconciliation_required_count"] == 0
        results.append(("S1_normal_gun_kadikoy.xlsx", "BAŞARILI", f"4 belge, SMM={c1['total_cogs']} TL, mutabakat=0"))

        # S2 doğrulama (TR ; + virgüllü ondalık CSV)
        ins2 = DataRecognitionEngine.inspect_file(generated["S2"])
        p2 = RetailExcelAdapter.parse_and_validate(generated["S2"])
        c2 = RetailExcelAdapter.commit_to_database(db, p2, t.id, br.id, imported_by="verifier")
        assert ins2["detected_separator"] == ";" and c2["committed_receipts_count"] == 4 and c2["reconciliation_required_count"] == 0
        results.append(("S2_yuksek_satis_noktali_virgul_besiktas.csv", "BAŞARILI", f"Ayraç=';', 4 belge, SMM={c2['total_cogs']} TL"))

        # S3 doğrulama (EN Excel)
        ins3 = DataRecognitionEngine.inspect_file(generated["S3"])
        canon3 = DataRecognitionEngine.transform_to_canonical(generated["S3"], ins3["column_mappings"], module="RETAIL", user_approved=True)
        assert ins3["detected_module"] == "RETAIL" and canon3["valid_rows"] == 3 and canon3["error_rows"] == 0
        results.append(("S3_ingilizce_erp_cikti_bakirkoy.xlsx", "BAŞARILI", f"EN otomatik tanıma %={ins3['overall_confidence']}, 3 geçerli kanonik satır"))

        # S4 doğrulama (Hatalı satırlar karantinası)
        ins4 = DataRecognitionEngine.inspect_file(generated["S4"])
        canon4 = DataRecognitionEngine.transform_to_canonical(generated["S4"], ins4["column_mappings"], module="RETAIL", user_approved=True)
        assert canon4["status"] == "PARTIAL" and canon4["valid_rows"] == 2 and canon4["error_rows"] == 3
        results.append(("S4_hatali_ve_bozuk_satirlar.csv", "BAŞARILI", f"2 geçerli, 3 hatalı satır karantinada raporlandı"))

        # S5 doğrulama (Yetersiz stok -> RECONCILIATION_REQ)
        p5 = RetailExcelAdapter.parse_and_validate(generated["S5"])
        c5 = RetailExcelAdapter.commit_to_database(db, p5, t.id, br.id, imported_by="verifier")
        assert c5["reconciliation_required_count"] == 1 and c5["total_unallocated_qty"] > Decimal("0")
        results.append(("S5_yetersiz_stok_fefo_mutabakat.xlsx", "BAŞARILI", f"RECONCILIATION_REQ=1, karşılanamayan={c5['total_unallocated_qty']} KG"))

        # U1, U2, U3 doğrulama (Üretim)
        for key, expected_min_att, expected_max_att in [("U1", 95.0, 100.0), ("U2", 60.0, 85.0), ("U3", 70.0, 92.0)]:
            adp = ExcelAdapter(str(generated[key]))
            insp = adp.inspect()
            ext = adp.extract_and_normalize(insp["suggested_mappings"], "COMBINED")
            brf = generate_morning_briefing(
                report_date=ext["period_start"] or (date.today() - timedelta(days=1)),
                production_records=ext["records"],
                downtime_records=[r for r in ext["records"] if (r.get("duration_min") or 0) > 0],
                order_records=[r for r in ext["records"] if r.get("order_no")],
                tenant_name=f"Senaryo {key}"
            )
            att = float(brf["overall_attainment_pct"] or 0.0)
            assert expected_min_att <= att <= expected_max_att, f"{key} gerçekleşme={att}"
            results.append((
                generated[key].name,
                "BAŞARILI",
                f"Gerçekleşme=%{att:.1f}, Fire=%{float(brf['overall_scrap_pct'] or 0):.2f}, Kritik Uyarı={brf['critical_alerts_count']}"
            ))
    finally:
        db.close()
        eng.dispose()

    return results


def create_exe_sandboxes() -> dict:
    """
    Kullanıcının kendi %LOCALAPPDATA% verisini ve lisansını BOZMADAN EXE ile test edebileceği
    3 izole sandbox klasörü oluşturur (data/test_data/sandbox_*).
    """
    base = ROOT_DIR / "data" / "test_data"
    sandboxes = {
        "temiz_musteri": base / "sandbox_temiz_musteri",
        "sarkuteri_dolu": base / "sandbox_sarkuteri_dolu",
        "uretim_dolu": base / "sandbox_uretim_dolu",
    }

    # 1. Temiz lisanssız müşteri klasörü (boş)
    sb_clean = sandboxes["temiz_musteri"]
    if sb_clean.exists():
        import shutil
        shutil.rmtree(sb_clean)
    (sb_clean / "storage").mkdir(parents=True, exist_ok=True)

    # Mevcut cihaz lisansını yalnızca dolu sandbox'lara kopyala (temiz_musteri LİSANSSIZ kalır!)
    local_lic = Path(os.getenv("LOCALAPPDATA", "")) / "SabahBrifingiAI" / "data" / "storage" / "license.lic"

    # 2. Dolu Şarküteri Sandbox (3 şube: Kadıköy yüksek performans, Beşiktaş yüksek fire + SKT kritik, Bakırköy eksik veri)
    sb_ret = sandboxes["sarkuteri_dolu"]
    if sb_ret.exists():
        import shutil
        shutil.rmtree(sb_ret)
    (sb_ret / "storage").mkdir(parents=True, exist_ok=True)
    if local_lic.exists():
        import shutil
        shutil.copy2(local_lic, sb_ret / "storage" / "license.lic")

    ret_db_path = sb_ret / "storage" / "sabah_brifingi.db"
    eng_r = create_engine(f"sqlite:///{ret_db_path}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=eng_r)
    Sr = sessionmaker(bind=eng_r)
    db = Sr()
    try:
        yesterday = date.today() - timedelta(days=1)
        t = RetailTenant(id="T-RET", code="GURME_SANDBOX", name="Gurme Şarküteri Zinciri (Sandbox)")
        db.add(t)
        db.flush()

        br_kdk = Branch(id="BR-KDK", tenant_id=t.id, code="KDK-01", name="Kadıköy Şubesi", city="İstanbul", target_daily_turnover=Decimal("35000.00"), last_sync_at=datetime.utcnow(), sync_status="HEALTHY", is_active=True)
        br_bsk = Branch(id="BR-BSK", tenant_id=t.id, code="BSK-02", name="Beşiktaş Şubesi", city="İstanbul", target_daily_turnover=Decimal("30000.00"), last_sync_at=datetime.utcnow(), sync_status="HEALTHY", is_active=True)
        br_bkr = Branch(id="BR-BKR", tenant_id=t.id, code="BKR-03", name="Bakırköy Şubesi", city="İstanbul", target_daily_turnover=Decimal("25000.00"), last_sync_at=datetime.utcnow() - timedelta(hours=36), sync_status="DELAYED", is_active=True)
        db.add_all([br_kdk, br_bsk, br_bkr])
        db.flush()

        vat = VatRate(name="Gıda %10", rate=Decimal("0.1000"))
        db.add(vat)
        cat_p = ProductCategory(id="CAT-P", tenant_id=t.id, code="PEYNIR", name="Peynir Grubu")
        cat_e = ProductCategory(id="CAT-E", tenant_id=t.id, code="ET", name="Et & Şarküteri")
        cat_z = ProductCategory(id="CAT-Z", tenant_id=t.id, code="ZEYTIN", name="Zeytin & Meze")
        db.add_all([cat_p, cat_e, cat_z])
        db.flush()

        p1 = Product(id="P-EZINE", tenant_id=t.id, category_id=cat_p.id, vat_rate_id=vat.id, barcode="8690001001", sku_code="PEY-EZINE", name="Ezine Beyaz Peynir", unit="KG", min_stock_level=Decimal("15.000"))
        p2 = Product(id="P-PAST", tenant_id=t.id, category_id=cat_e.id, vat_rate_id=vat.id, barcode="8690001003", sku_code="ET-PASTIRMA", name="Kayseri Pastırma", unit="KG", min_stock_level=Decimal("8.000"))
        p3 = Product(id="P-ZEY", tenant_id=t.id, category_id=cat_z.id, vat_rate_id=vat.id, barcode="8690001004", sku_code="ZEY-GEMLIK", name="Gemlik Siyah Zeytin", unit="KG", min_stock_level=Decimal("20.000"))
        db.add_all([p1, p2, p3])
        db.flush()

        # Partiler (SKT kritik + normal + düşük stok kritik)
        db.add_all([
            ProductBatch(tenant_id=t.id, branch_id=br_kdk.id, product_id=p1.id, batch_code="KDK-PEY-01", expiration_date=date.today() + timedelta(days=2), initial_quantity=Decimal("12.000"), current_quantity=Decimal("8.500"), unit_cost_ex_vat=Decimal("280.0000"), is_active=True),
            ProductBatch(tenant_id=t.id, branch_id=br_kdk.id, product_id=p2.id, batch_code="KDK-ET-01", expiration_date=date.today() + timedelta(days=15), initial_quantity=Decimal("20.000"), current_quantity=Decimal("14.000"), unit_cost_ex_vat=Decimal("1350.0000"), is_active=True),
            ProductBatch(tenant_id=t.id, branch_id=br_bsk.id, product_id=p1.id, batch_code="BSK-PEY-EXP", expiration_date=date.today() + timedelta(days=1), initial_quantity=Decimal("10.000"), current_quantity=Decimal("6.000"), unit_cost_ex_vat=Decimal("280.0000"), is_active=True),
            ProductBatch(tenant_id=t.id, branch_id=br_bsk.id, product_id=p3.id, batch_code="BSK-ZEY-01", expiration_date=date.today() + timedelta(days=5), initial_quantity=Decimal("15.000"), current_quantity=Decimal("9.000"), unit_cost_ex_vat=Decimal("180.0000"), is_active=True),
        ])
        db.flush()

        # Kadıköy satış (hedef üstü: 41.800 TL)
        tx1 = SalesTransaction(
            tenant_id=t.id, branch_id=br_kdk.id, receipt_no="KDK-SB-01", transaction_uuid="sb-kdk-01",
            transaction_time=datetime.combine(yesterday, datetime.min.time()) + timedelta(hours=14),
            gross_amount=Decimal("41800.00"), discount_amount=Decimal("0.00"),
            net_amount_ex_vat=Decimal("38000.00"), vat_amount=Decimal("3800.00"),
            total_cost_amount=Decimal("24200.00"), status="COMPLETED", data_source="ERP_IMPORT"
        )
        # Beşiktaş satış (hedef altı: 22.000 TL) + yüksek fire (%6+)
        tx2 = SalesTransaction(
            tenant_id=t.id, branch_id=br_bsk.id, receipt_no="BSK-SB-01", transaction_uuid="sb-bsk-01",
            transaction_time=datetime.combine(yesterday, datetime.min.time()) + timedelta(hours=16),
            gross_amount=Decimal("22000.00"), discount_amount=Decimal("0.00"),
            net_amount_ex_vat=Decimal("20000.00"), vat_amount=Decimal("2000.00"),
            total_cost_amount=Decimal("13400.00"), status="COMPLETED", data_source="ERP_IMPORT"
        )
        db.add_all([tx1, tx2])
        db.flush()

        db.add_all([
            SalesItem(transaction_id=tx1.id, product_id=p1.id, quantity=Decimal("40.000"), unit="KG", unit_price_inc_vat=Decimal("420.00"), net_amount_ex_vat=Decimal("15272.73"), vat_rate=Decimal("0.1000"), total_cost_amount=Decimal("11200.00")),
            SalesItem(transaction_id=tx1.id, product_id=p2.id, quantity=Decimal("13.500"), unit="KG", unit_price_inc_vat=Decimal("1850.00"), net_amount_ex_vat=Decimal("22727.27"), vat_rate=Decimal("0.1000"), total_cost_amount=Decimal("13000.00")),
            SalesItem(transaction_id=tx2.id, product_id=p3.id, quantity=Decimal("75.000"), unit="KG", unit_price_inc_vat=Decimal("293.33"), net_amount_ex_vat=Decimal("20000.00"), vat_rate=Decimal("0.1000"), total_cost_amount=Decimal("13400.00")),
            SpoilageRecord(tenant_id=t.id, branch_id=br_kdk.id, product_id=p1.id, quantity=Decimal("1.500"), unit_cost=Decimal("280.00"), total_loss_amount=Decimal("420.00"), reason="TEZGAH_FIRESI", is_prep_loss=False, created_at=datetime.combine(yesterday, datetime.min.time()) + timedelta(hours=19)),
            SpoilageRecord(tenant_id=t.id, branch_id=br_bsk.id, product_id=p1.id, quantity=Decimal("4.500"), unit_cost=Decimal("280.00"), total_loss_amount=Decimal("1260.00"), reason="SKT_BOZULMA", is_prep_loss=False, created_at=datetime.combine(yesterday, datetime.min.time()) + timedelta(hours=19)),
        ])
        db.commit()
    finally:
        db.close()
        eng_r.dispose()

    # 3. Dolu Üretim Sandbox (5 makine, 7 günlük trend + darboğaz günü + geciken siparişler)
    sb_mfg = sandboxes["uretim_dolu"]
    if sb_mfg.exists():
        import shutil
        shutil.rmtree(sb_mfg)
    (sb_mfg / "storage").mkdir(parents=True, exist_ok=True)
    if local_lic.exists():
        import shutil
        shutil.copy2(local_lic, sb_mfg / "storage" / "license.lic")

    mfg_db_path = sb_mfg / "storage" / "sabah_brifingi.db"
    eng_m = create_engine(f"sqlite:///{mfg_db_path}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=eng_m)
    Sm = sessionmaker(bind=eng_m)
    db = Sm()
    try:
        yesterday = date.today() - timedelta(days=1)
        mt = Tenant(id="T-MFG-SB", name="Akdeniz Plastik & Metal (Sandbox)")
        db.add(mt)
        db.flush()
        ub = UploadBatch(id="UB-SB-1", tenant_id=mt.id, file_name="sandbox_uretim.xlsx", file_hash="sandboxhash1", dataset_type="COMBINED")
        db.add(ub)
        db.flush()

        for offset in range(6, -1, -1):
            d = yesterday - timedelta(days=offset)
            is_bottleneck = (offset == 0)
            rows = [
                ("ENJ-01", "Kablo Klipsi", 5000, 4880 if not is_bottleneck else 4700, 60 if not is_bottleneck else 95),
                ("ENJ-02", "Sigorta Kutusu", 4000, 3700 if not is_bottleneck else 2850, 75 if not is_bottleneck else 210),
                ("CNC-01", "Hidrolik Valf", 1200, 1150 if not is_bottleneck else 1090, 18 if not is_bottleneck else 24),
                ("PRS-01", "Metal Braket L", 6500, 6100 if not is_bottleneck else 4950, 95 if not is_bottleneck else 290),
            ]
            for mcode, pname, pln, act, scr in rows:
                db.add(ProductionRecord(
                    batch_id=ub.id, tenant_id=mt.id, record_date=d, shift="Vardiya 1",
                    machine_code=mcode, product_code=f"P-{mcode}", product_name=pname,
                    planned_qty=Decimal(str(pln)), actual_qty=Decimal(str(act)),
                    good_qty=Decimal(str(act - scr)), scrap_qty=Decimal(str(scr)),
                    planned_runtime_min=Decimal("480.00"), actual_runtime_min=Decimal("420.00" if not is_bottleneck else "340.00")
                ))

        db.add_all([
            DowntimeRecord(batch_id=ub.id, tenant_id=mt.id, record_date=yesterday, shift="Vardiya 1", machine_code="ENJ-02", category="UNPLANNED", reason="Kalıp Sıcaklık Sensör Arızası", duration_min=Decimal("135.00")),
            DowntimeRecord(batch_id=ub.id, tenant_id=mt.id, record_date=yesterday, shift="Vardiya 2", machine_code="PRS-01", category="UNPLANNED", reason="Hidrolik Basınç Düşmesi", duration_min=Decimal("95.00")),
            OrderRecord(batch_id=ub.id, tenant_id=mt.id, order_no="SIP-SB-01", customer_name="Borusan Otomotiv", product_code="P-ENJ-02", order_qty=Decimal("5000.000"), delivered_qty=Decimal("3100.000"), planned_delivery_date=date.today() - timedelta(days=1), status="DELAYED"),
            OrderRecord(batch_id=ub.id, tenant_id=mt.id, order_no="SIP-SB-02", customer_name="Schneider Elektrik", product_code="P-CNC-01", order_qty=Decimal("3000.000"), delivered_qty=Decimal("2400.000"), planned_delivery_date=date.today(), status="PENDING"),
        ])
        db.commit()
    finally:
        db.close()
        eng_m.dispose()

    return sandboxes


def main():
    parser = argparse.ArgumentParser(description="SabahBrifingiAI Çoklu Senaryo Üretici ve Doğrulayıcı")
    parser.add_argument("--verify", action="store_true", help="Üretilen tüm 8 senaryoyu izole :memory: DB'de doğrular")
    parser.add_argument("--create-sandboxes", action="store_true", help="EXE için 3 izole sandbox klasörü oluşturur")
    args = parser.parse_args()

    generated = generate_scenario_files()
    print(f"[OK] {len(generated)} senaryo dosyası üretildi: {SCENARIO_ROOT}")
    for k, p in generated.items():
        print(f"  - {k}: {p}")

    if args.verify:
        print("\n[DOĞRULAMA] Tüm 8 senaryo izole :memory: SQLite üzerinde test ediliyor...")
        results = verify_all_scenarios(generated)
        for fname, status, detail in results:
            print(f"  [{status}] {fname} -> {detail}")

    if args.create_sandboxes:
        print("\n[SANDBOX] İzole EXE test ortamları oluşturuluyor...")
        sbs = create_exe_sandboxes()
        for name, path in sbs.items():
            print(f"  - {name}: {path}")


if __name__ == "__main__":
    main()
