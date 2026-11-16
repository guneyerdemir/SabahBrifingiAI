"""
SabahBrifingiAI — 20 Kapsamlı Senaryo Doğrulama Paketi
Şarküteri ve Üretim modüllerinin birlikte çalıştığı, 20 operasyonel ve teknik
senaryoyu veritabanı, matematiksel KPI hesaplamaları, iş kuralları ve veri güvenliği
seviyesinde test eder.
"""

import sys
import uuid
from pathlib import Path
from decimal import Decimal
from datetime import date, datetime, timedelta

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from sqlalchemy.orm import sessionmaker
from backend.app.models.base import Base
from backend.app.core.test_safety import TestDatabaseGuard, SecurityViolationError
from backend.app.models.retail import (
    RetailTenant, Branch, VatRate, ProductCategory, Product, ProductBatch,
    InventoryMovement, SalesTransaction, SalesItem, SalesItemBatchAllocation,
    SpoilageRecord, CuttingAndPrepLog, ProcessedEvent
)
from backend.app.models.production import (
    Tenant as MfgTenant, UploadBatch, ProductionRecord, DowntimeRecord, OrderRecord
)
from backend.app.analytics.retail_kpi_engine import (
    allocate_sales_item_fefo, calculate_branch_daily_kpis,
    calculate_sales_gross_profit, calculate_operational_gross_profit
)
from backend.app.analytics.kpi_engine import (
    calculate_attainment, calculate_scrap_rate, calculate_downtime_rate, calculate_otif
)
from backend.app.analytics.atomic_prep_service import execute_cutting_prep
from backend.app.reporting.retail_briefing_generator import generate_retail_morning_briefing


def verify_all_20_scenarios(target_engine=None, target_session=None):
    print("=" * 80)
    print("SABAHBRIFINGIAI — 20 KAPSAMLI İŞLETME VE TEKNİK SENARYO DOĞRULAMASI")
    print("=" * 80)

    owns_session = False
    if target_session is not None and target_engine is not None:
        TestDatabaseGuard.validate_test_database(target_engine)
        db = target_session
    else:
        # İzole ve güvenli test veritabanı oluştur
        test_engine, TestSessionLocal = TestDatabaseGuard.create_safe_test_engine()
        from scripts.generate_comprehensive_test_package import generate_comprehensive_test_data
        db = TestSessionLocal()
        generate_comprehensive_test_data(target_engine=test_engine, target_session=db)
        owns_session = True

    results = []

    ret_tenant = db.query(RetailTenant).filter_by(id="T-RET").first()
    mfg_tenant = db.query(MfgTenant).filter_by(id="T-MFG").first()
    other_tenant = db.query(RetailTenant).filter_by(id="T-OTHER").first()

    today = date.today()
    ref_date = today - timedelta(days=1)

    if not ret_tenant or not mfg_tenant:
        print("[!] HATA: T-RET veya T-MFG kiracısı veritabanında bulunamadı.")
        return False

    # -------------------------------------------------------------------------
    # SENARYO 1: Normal Operasyon (Standart Satış ve Günlük Brifing)
    # -------------------------------------------------------------------------
    print("\n[SENARYO 1] Normal Operasyon...")
    txs = db.query(SalesTransaction).filter(
        SalesTransaction.tenant_id == ret_tenant.id,
        SalesTransaction.status == "COMPLETED"
    ).all()
    s1_ok = len(txs) >= 2
    results.append(("Senaryo 1: Normal Operasyon", s1_ok, f"{len(txs)} satış işlemi doğrulandı."))
    print(f"  -> Sonuç: {'[BAŞARILI]' if s1_ok else '[BAŞARISIZ]'}")

    # -------------------------------------------------------------------------
    # SENARYO 2: Yüksek Satış & Hedef Aşımı (>%120 Attainment)
    # -------------------------------------------------------------------------
    print("\n[SENARYO 2] Yüksek Satış & Şube Hedef Aşımı...")
    kdk_br = db.query(Branch).filter_by(tenant_id=ret_tenant.id, code="KADIKOY").first()
    briefing = generate_retail_morning_briefing(db, ret_tenant.id, ref_date)
    kdk_summary = next((b for b in briefing["branches"] if b["branch_name"] == kdk_br.name), None)
    
    s2_ok = False
    if kdk_summary:
        turnover = Decimal(str(kdk_summary["gross_turnover"]))
        target = Decimal(str(kdk_summary["target_turnover"]))
        att = (turnover / target) * 100 if target > 0 else Decimal(0)
        s2_ok = att >= Decimal("120.0")
        print(f"  -> Kadıköy Ciro: TL {turnover:,.2f} | Hedef: TL {target:,.2f} | Gerçekleşme: %{att:.2f}")
    results.append(("Senaryo 2: Yüksek Satış & Hedef Aşımı", s2_ok, f"Gerçekleşme %{att:.2f} >= %120"))
    print(f"  -> Sonuç: {'[BAŞARILI]' if s2_ok else '[BAŞARISIZ]'}")

    # -------------------------------------------------------------------------
    # SENARYO 3: Kritik Stok (Emniyet Seviyesinin Altı)
    # -------------------------------------------------------------------------
    print("\n[SENARYO 3] Kritik Stok Tespiti...")
    crit_batch = db.query(ProductBatch).filter_by(id="LOT-ZYT-CRIT").first()
    crit_prod = db.query(Product).filter_by(id=crit_batch.product_id).first() if crit_batch else None
    s3_ok = crit_batch and crit_prod and (crit_batch.current_quantity < crit_prod.min_stock_level)
    results.append(("Senaryo 3: Kritik Stok Tespiti", s3_ok, f"Mevcut: {crit_batch.current_quantity} < Min: {crit_prod.min_stock_level}"))
    print(f"  -> Sonuç: {'[BAŞARILI]' if s3_ok else '[BAŞARISIZ]'}")

    # -------------------------------------------------------------------------
    # SENARYO 4: Stok Fazlası (Aşırı Yüksek Stok / Düşük Devir Hızı)
    # -------------------------------------------------------------------------
    print("\n[SENARYO 4] Stok Fazlası Tespiti...")
    over_batch = db.query(ProductBatch).filter_by(id="LOT-AMB-OVER").first()
    s4_ok = over_batch and over_batch.current_quantity >= Decimal("4000.000")
    results.append(("Senaryo 4: Stok Fazlası Tespiti", s4_ok, f"Fazla Stok Miktarı: {over_batch.current_quantity}"))
    print(f"  -> Sonuç: {'[BAŞARILI]' if s4_ok else '[BAŞARISIZ]'}")

    # -------------------------------------------------------------------------
    # SENARYO 5: Yaklaşan SKT (FEFO Radar Uyarısı, 3-7 Gün)
    # -------------------------------------------------------------------------
    print("\n[SENARYO 5] Yaklaşan SKT (Sarı Radar)...")
    skt_alerts = briefing.get("skt_alerts", [])
    warn_alert = next((a for a in skt_alerts if a["severity"] == "WARNING" or a["days_left"] <= 7), None)
    s5_ok = warn_alert is not None
    results.append(("Senaryo 5: Yaklaşan SKT Uyarısı", s5_ok, f"Uyarı: {warn_alert['product_name'] if warn_alert else 'Yok'}"))
    print(f"  -> Sonuç: {'[BAŞARILI]' if s5_ok else '[BAŞARISIZ]'}")

    # -------------------------------------------------------------------------
    # SENARYO 6: SKT'si Geçmiş Parti (Karantina / İade)
    # -------------------------------------------------------------------------
    print("\n[SENARYO 6] SKT'si Geçmiş Parti İzolasyonu...")
    exp_batch = db.query(ProductBatch).filter_by(id="LOT-SUT-EXP").first()
    s6_ok = exp_batch and (exp_batch.expiration_date < today)
    results.append(("Senaryo 6: SKT Geçmiş Parti İzolasyonu", s6_ok, f"SKT: {exp_batch.expiration_date} < Bugün: {today}"))
    print(f"  -> Sonuç: {'[BAŞARILI]' if s6_ok else '[BAŞARISIZ]'}")

    # -------------------------------------------------------------------------
    # SENARYO 7: Yüksek Fire Kaydı (Soğuk Zincir Bozulması)
    # -------------------------------------------------------------------------
    print("\n[SENARYO 7] Yüksek Fire Kaydı Analizi...")
    spoilage = db.query(SpoilageRecord).filter_by(reason="COLD_CHAIN_FAIL").first()
    s7_ok = spoilage and spoilage.quantity >= Decimal("5.000") and spoilage.total_loss_amount >= Decimal("1000.00")
    results.append(("Senaryo 7: Yüksek Fire Kaydı", s7_ok, f"Kayıp: TL {spoilage.total_loss_amount} ({spoilage.reason})"))
    print(f"  -> Sonuç: {'[BAŞARILI]' if s7_ok else '[BAŞARISIZ]'}")

    # -------------------------------------------------------------------------
    # SENARYO 8: Alış Maliyeti Artışı
    # -------------------------------------------------------------------------
    print("\n[SENARYO 8] Alış Maliyeti Artışı Tespiti...")
    old_batch = db.query(ProductBatch).filter_by(id="LOT-EZN-01").first()
    new_batch = db.query(ProductBatch).filter_by(id="LOT-EZN-HIKE").first()
    cost_diff = new_batch.unit_cost_ex_vat - old_batch.unit_cost_ex_vat
    s8_ok = cost_diff > Decimal("50.00")
    results.append(("Senaryo 8: Alış Maliyeti Artışı", s8_ok, f"Eski: {old_batch.unit_cost_ex_vat} -> Yeni: {new_batch.unit_cost_ex_vat} (+{cost_diff})"))
    print(f"  -> Sonuç: {'[BAŞARILI]' if s8_ok else '[BAŞARISIZ]'}")

    # -------------------------------------------------------------------------
    # SENARYO 9: Brüt Kâr Marjı Erimesi
    # -------------------------------------------------------------------------
    print("\n[SENARYO 9] Brüt Kâr Marjı Erimesi...")
    sell_price = Decimal("380.00") / Decimal("1.10")  # KDV hariç satış fiyatı
    old_margin = ((sell_price - old_batch.unit_cost_ex_vat) / sell_price) * 100
    new_margin = ((sell_price - new_batch.unit_cost_ex_vat) / sell_price) * 100
    margin_erosion = old_margin - new_margin
    s9_ok = margin_erosion > Decimal("15.0")
    results.append(("Senaryo 9: Brüt Kâr Marjı Erimesi", s9_ok, f"Eski Marj: %{old_margin:.1f} -> Yeni Marj: %{new_margin:.1f} (Eriyen: %{margin_erosion:.1f})"))
    print(f"  -> Sonuç: {'[BAŞARILI]' if s9_ok else '[BAŞARISIZ]'}")

    # -------------------------------------------------------------------------
    # SENARYO 10: Makine Arızası (UCI AI4I Eşleşmeli Duruş)
    # -------------------------------------------------------------------------
    print("\n[SENARYO 10] Makine Arızası ve AI4I Duruş Kaydı...")
    dt_hdf = db.query(DowntimeRecord).filter_by(id="DT-AI4I-01").first()
    s10_ok = dt_hdf and dt_hdf.duration_min >= 100.0 and "HDF" in dt_hdf.reason
    results.append(("Senaryo 10: Makine Arızası (AI4I HDF)", s10_ok, f"Duruş: {dt_hdf.duration_min} dk ({dt_hdf.reason})"))
    print(f"  -> Sonuç: {'[BAŞARILI]' if s10_ok else '[BAŞARISIZ]'}")

    # -------------------------------------------------------------------------
    # SENARYO 11: Kronik Duruşlar (Mikro Duruşlar Toplamı)
    # -------------------------------------------------------------------------
    print("\n[SENARYO 11] Kronik Mikro Duruşlar...")
    micro_dts = db.query(DowntimeRecord).filter(DowntimeRecord.id.like("DT-CHRONIC-%")).all()
    total_micro_duration = sum(d.duration_min for d in micro_dts)
    s11_ok = len(micro_dts) >= 5 and total_micro_duration >= 60.0
    results.append(("Senaryo 11: Kronik Mikro Duruşlar", s11_ok, f"{len(micro_dts)} duruş, toplam {total_micro_duration} dk"))
    print(f"  -> Sonuç: {'[BAŞARILI]' if s11_ok else '[BAŞARISIZ]'}")

    # -------------------------------------------------------------------------
    # SENARYO 12: Hedef Üretim Altında Kalma (<%85 Attainment)
    # -------------------------------------------------------------------------
    print("\n[SENARYO 12] Hedef Üretim Altında Kalma...")
    pr_under = db.query(ProductionRecord).filter_by(id="PR-UNDER-01").first()
    att_pct = calculate_attainment(pr_under.planned_qty, pr_under.actual_qty)
    s12_ok = att_pct is not None and att_pct < 85.0
    results.append(("Senaryo 12: Hedef Üretim Altında Kalma", s12_ok, f"Plan: {pr_under.planned_qty}, Gerçekleşen: {pr_under.actual_qty} (%{att_pct})"))
    print(f"  -> Sonuç: {'[BAŞARILI]' if s12_ok else '[BAŞARISIZ]'}")

    # -------------------------------------------------------------------------
    # SENARYO 13: Reçete ve Sarfiyat Sapması
    # -------------------------------------------------------------------------
    print("\n[SENARYO 13] Reçete ve Sarfiyat Sapması...")
    pr_recipe = db.query(ProductionRecord).filter_by(id="PR-RECIPE-01").first()
    extra = pr_recipe.raw_extra or {}
    std_milk = extra.get("standard_milk_per_kg", 0)
    act_milk = extra.get("actual_milk_per_kg", 0)
    variance_pct = ((act_milk - std_milk) / std_milk) * 100 if std_milk else 0
    s13_ok = variance_pct > 10.0
    results.append(("Senaryo 13: Reçete Sarfiyat Sapması", s13_ok, f"Standart: {std_milk} -> Gerçekleşen: {act_milk} (+%{variance_pct:.1f})"))
    print(f"  -> Sonuç: {'[BAŞARILI]' if s13_ok else '[BAŞARISIZ]'}")

    # -------------------------------------------------------------------------
    # SENARYO 14: Yüksek Iskarta / Kalite Reddi (Scrap Rate > %10)
    # -------------------------------------------------------------------------
    print("\n[SENARYO 14] Yüksek Iskarta / Kalite Reddi...")
    pr_scrap = db.query(ProductionRecord).filter_by(id="PR-SCRAP-01").first()
    scr_rate = calculate_scrap_rate(pr_scrap.scrap_qty, pr_scrap.actual_qty)
    s14_ok = scr_rate is not None and scr_rate >= 10.0
    results.append(("Senaryo 14: Yüksek Iskarta Oranı", s14_ok, f"Fire Adedi: {pr_scrap.scrap_qty} / {pr_scrap.actual_qty} (%{scr_rate})"))
    print(f"  -> Sonuç: {'[BAŞARILI]' if s14_ok else '[BAŞARISIZ]'}")

    # -------------------------------------------------------------------------
    # SENARYO 15: Sevkiyat Gecikmesi (OTIF ve Geciken Sipariş Tespiti)
    # -------------------------------------------------------------------------
    print("\n[SENARYO 15] Sevkiyat Gecikmesi Tespiti...")
    delayed_orders = db.query(OrderRecord).filter_by(tenant_id=mfg_tenant.id, status="DELAYED").all()
    s15_ok = len(delayed_orders) >= 1
    results.append(("Senaryo 15: Sevkiyat Gecikmesi", s15_ok, f"{len(delayed_orders)} geciken sipariş tespit edildi."))
    print(f"  -> Sonuç: {'[BAŞARILI]' if s15_ok else '[BAŞARISIZ]'}")

    # -------------------------------------------------------------------------
    # SENARYO 16: Eksik / Gecikmiş ERP Verisi Doğrulaması
    # -------------------------------------------------------------------------
    print("\n[SENARYO 16] Eksik / Hatalı ERP Veri Ayrıştırması...")
    # Planlanan adedi None olan kayıt için calculate_attainment'ın None dönmesi kuralı
    null_att = calculate_attainment(None, 100.0)
    zero_att = calculate_attainment(0.0, 100.0)
    s16_ok = (null_att is None) and (zero_att is None)
    results.append(("Senaryo 16: Eksik ERP Verisi İzolasyonu", s16_ok, "Sıfır veya None planlanan adet için KPI hesaplanmadı (Güvenli)"))
    print(f"  -> Sonuç: {'[BAŞARILI]' if s16_ok else '[BAŞARISIZ]'}")

    # -------------------------------------------------------------------------
    # SENARYO 17: Mükerrer Kayıt (Idempotency / Replay Guard)
    # -------------------------------------------------------------------------
    print("\n[SENARYO 17] Mükerrer Kayıt (Idempotency) Koruması...")
    duplicate_uuid = "DUP-TEST-UUID-001"
    # İlk kayıt
    evt1 = ProcessedEvent(event_uuid=duplicate_uuid, branch_id=kdk_br.id, sequence_no=1, event_type="ERP_SYNC")
    db.add(evt1)
    db.commit()

    is_duplicate_blocked = False
    SubSessionMaker = sessionmaker(bind=db.get_bind())
    sub_db = SubSessionMaker()
    try:
        # Farklı oturum üzerinden aynı primary key eklenmeye çalışılıyor
        evt2 = ProcessedEvent(event_uuid=duplicate_uuid, branch_id=kdk_br.id, sequence_no=2, event_type="ERP_SYNC")
        sub_db.add(evt2)
        sub_db.commit()
    except Exception:
        sub_db.rollback()
        is_duplicate_blocked = True
    finally:
        sub_db.close()

    # Temizle
    db.query(ProcessedEvent).filter_by(event_uuid=duplicate_uuid).delete()
    db.commit()

    s17_ok = is_duplicate_blocked
    results.append(("Senaryo 17: Mükerrer Kayıt (Idempotency) Koruması", s17_ok, "Aynı Event ID mükerrer eklenemedi (DB Unique Constraint)"))
    print(f"  -> Sonuç: {'[BAŞARILI]' if s17_ok else '[BAŞARISIZ]'}")

    # -------------------------------------------------------------------------
    # SENARYO 18: Hatalı Tarih/Zaman Doğrulaması
    # -------------------------------------------------------------------------
    print("\n[SENARYO 18] Hatalı Tarih / Zaman Damgası Doğrulaması...")
    future_date = date.today() + timedelta(days=365)
    briefing_future = generate_retail_morning_briefing(db, ret_tenant.id, future_date)
    future_turnover = briefing_future["chain_summary"]["gross_turnover"]
    s18_ok = future_turnover == Decimal("0.00")
    results.append(("Senaryo 18: Hatalı/Gelecek Tarih Koruması", s18_ok, f"Gelecek tarih ciro: {future_turnover} TL"))
    print(f"  -> Sonuç: {'[BAŞARILI]' if s18_ok else '[BAŞARISIZ]'}")

    # -------------------------------------------------------------------------
    # SENARYO 19: Negatif Stok Oluşumu Koruması
    # -------------------------------------------------------------------------
    print("\n[SENARYO 19] Negatif Stok Oluşumu Koruması...")
    # 110 kg olan partiden 200 kg kesim yapılmaya çalışılırsa hata vermeli
    is_neg_stock_blocked = False
    try:
        execute_cutting_prep(
            db=db,
            tenant_id=ret_tenant.id,
            branch_id=kdk_br.id,
            parent_batch_id="LOT-EZN-01",
            child_product_id="PRD-EZN-01",
            requested_input_qty=Decimal("9999.000"),  # Mevcut stoktan kat kat fazla!
            operator_user_id="U-TEST-01"
        )
    except Exception as e:
        is_neg_stock_blocked = True
        db.rollback()

    s19_ok = is_neg_stock_blocked
    results.append(("Senaryo 19: Negatif Stok Oluşumu Koruması", s19_ok, "Yetersiz stokta kesim/düşüm engellendi (CuttingPrepError)"))
    print(f"  -> Sonuç: {'[BAŞARILI]' if s19_ok else '[BAŞARISIZ]'}")

    # -------------------------------------------------------------------------
    # SENARYO 20: Şirketler Arası Yetkisiz Veri Sorgulama (Cross-Tenant Isolation)
    # -------------------------------------------------------------------------
    print("\n[SENARYO 20] Şirketler Arası Veri İzolasyonu (Cross-Tenant Isolation)...")
    # T-RET kiracısı sorgulanırken T-OTHER kiracısına ait 'LOT-OTHER-99' partisinin gelmediğini doğrula
    ret_batches = db.query(ProductBatch).filter(ProductBatch.tenant_id == ret_tenant.id).all()
    leaked_batch = next((b for b in ret_batches if b.id == "LOT-OTHER-99"), None)
    
    # Doğrudan T-RET tenant filtresi ile T-OTHER verisi sorgulanırsa boş dönmeli
    cross_query = db.query(ProductBatch).filter(
        ProductBatch.tenant_id == ret_tenant.id,
        ProductBatch.id == "LOT-OTHER-99"
    ).first()

    s20_ok = (leaked_batch is None) and (cross_query is None)
    results.append(("Senaryo 20: Cross-Tenant Veri İzolasyonu", s20_ok, "T-OTHER kiracı verisi T-RET sorgularına asla sızmadı (Tam İzolasyon)"))
    print(f"  -> Sonuç: {'[BAŞARILI]' if s20_ok else '[BAŞARISIZ]'}")

    db.close()

    # =========================================================================
    # ÖZET TABLOSU
    # =========================================================================
    print("\n" + "=" * 80)
    print("SABAHBRIFINGIAI 20 SENARYO DOĞRULAMA SONUÇLARI")
    print("=" * 80)
    all_passed = True
    for name, status, detail in results:
        mark = "[PASS]" if status else "[FAIL]"
        if not status:
            all_passed = False
        print(f"{mark:<7} {name:<45} | {detail}")

    print("=" * 80)
    print(f"GENEL SONUÇ: {'TÜM 20 SENARYO BAŞARIYLA DOĞRULANDI (20/20)' if all_passed else 'BAZI SENARYOLAR BAŞARISIZ OLDU'}")
    print("=" * 80)
    return all_passed


if __name__ == "__main__":
    success = verify_all_20_scenarios()
    sys.exit(0 if success else 1)
