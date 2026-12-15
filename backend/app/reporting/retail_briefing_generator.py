"""
SabahBrifingiAI Retail Edition — Sabah Yönetici Brifingi Oluşturucu
Çok şubeli şarküteri zincirleri için deterministik KPI'ları, şube karşılaştırmasını,
çift kârlılık göstergelerini, SKT risklerini ve öncelikli aksiyonları derler.
Eksik veri durumunu şeffafça işaretler, asla tahmin veya uydurma veri üretmez.
"""

from decimal import Decimal
from datetime import date, datetime, timedelta
from typing import Dict, List, Any, Optional
from sqlalchemy.orm import Session
from sqlalchemy import func

from backend.app.core.types import UnitConverter
from backend.app.models.retail import (
    Branch, Product, ProductBatch, SalesTransaction, SpoilageRecord,
    CuttingAndPrepLog, StockTransfer
)
from backend.app.analytics.retail_kpi_engine import calculate_branch_daily_kpis


def generate_retail_morning_briefing(
    db: Session,
    tenant_id: str,
    target_date: Optional[date] = None,
    sync_grace_hours: int = 12,
    allowed_branch_ids: Optional[List[str]] = None
) -> Dict[str, Any]:
    """
    Belirli bir gün için tüm (veya yetkili) şubelerin verilerini toplayarak
    Sabah Yönetici Brifingi rapor modelini üretir.
    """
    if target_date is None:
        target_date = date.today() - timedelta(days=1)
    elif isinstance(target_date, str):
        target_date = datetime.strptime(target_date[:10], "%Y-%m-%d").date()

    branch_query = db.query(Branch).filter(
        Branch.tenant_id == tenant_id,
        Branch.is_active == True
    )
    if allowed_branch_ids is not None:
        branch_query = branch_query.filter(Branch.id.in_(allowed_branch_ids))

    all_branches = branch_query.order_by(Branch.sort_order.asc(), Branch.code.asc()).all()

    now = datetime.utcnow()
    branch_summaries = []
    missing_branches = []
    healthy_branches = []

    chain_gross = Decimal("0.00")
    chain_net = Decimal("0.00")
    chain_vat = Decimal("0.00")
    chain_cogs = Decimal("0.00")
    chain_receipts = 0
    chain_recon_count = 0
    chain_recon_gross = Decimal("0.00")
    chain_direct_spoilage = Decimal("0.00")
    chain_prep_loss = Decimal("0.00")

    # 1. Şube Düzeyinde Veri Toplama ve Senkronizasyon Durumu
    for branch in all_branches:
        # Son senkronizasyon kontrolü
        is_delayed = False
        last_sync = branch.last_sync_at
        if not last_sync or (now - last_sync) > timedelta(hours=sync_grace_hours):
            # Hedef tarihte satış kaydı var mı kontrol et
            has_sales = db.query(SalesTransaction.id).filter(
                SalesTransaction.branch_id == branch.id,
                func.date(SalesTransaction.transaction_time) == target_date
            ).first() is not None

            if not has_sales:
                is_delayed = True

        if is_delayed:
            missing_branches.append({
                "branch_id": branch.id,
                "sort_order": int(getattr(branch, "sort_order", 1) or 1),
                "branch_code": branch.code,
                "branch_name": branch.name,
                "city": branch.city,
                "branch_address": getattr(branch, "address", None) or "",
                "manager_name": getattr(branch, "manager_name", None) or "",
                "manager_phone": getattr(branch, "manager_phone", None) or "",
                "target_turnover": branch.target_daily_turnover,
                "target_turnover_formatted": UnitConverter.format_currency_tr(branch.target_daily_turnover),
                "last_sync_at": last_sync.isoformat() if last_sync else None,
                "status": "EKSIK_VERI",
                "message": f"{branch.name}: Veri akışı gecikti / dün için veri iletilmedi."
            })
            continue

        # Şube KPI hesaplaması (tenant + branch çift izolasyonlu)
        kpi = calculate_branch_daily_kpis(db, branch.id, target_date, tenant_id=tenant_id)
        target_turnover = branch.target_daily_turnover
        attainment_pct = Decimal("0.00")
        if target_turnover > Decimal("0.00"):
            attainment_pct = UnitConverter.round_currency((kpi["gross_turnover"] / target_turnover) * Decimal("100.00"))

        kpi["sort_order"] = int(getattr(branch, "sort_order", 1) or 1)
        kpi["branch_name"] = branch.name
        kpi["branch_code"] = branch.code
        kpi["branch_address"] = getattr(branch, "address", None) or ""
        kpi["manager_name"] = getattr(branch, "manager_name", None) or ""
        kpi["manager_phone"] = getattr(branch, "manager_phone", None) or ""
        kpi["target_turnover"] = target_turnover
        kpi["target_turnover_formatted"] = UnitConverter.format_currency_tr(target_turnover)
        kpi["attainment_pct"] = attainment_pct
        kpi["transaction_count"] = kpi.get("receipt_count", 0)
        kpi["average_transaction_amount"] = kpi.get("average_basket_size", Decimal("0.00"))
        kpi["status"] = "GUNCEL"

        branch_summaries.append(kpi)
        healthy_branches.append(branch)

        # Zincir toplamlarına ekle
        chain_gross += kpi["gross_turnover"]
        chain_net += kpi["net_sales_ex_vat"]
        chain_vat += kpi["vat_amount"]
        chain_cogs += kpi["cogs_fefo"]
        chain_receipts += kpi["receipt_count"]
        chain_recon_count += int(kpi.get("reconciliation_required_count", 0))
        chain_recon_gross += kpi.get("reconciliation_gross_turnover", Decimal("0.00"))
        chain_direct_spoilage += kpi["direct_spoilage_cost"]
        chain_prep_loss += kpi["prep_loss_capitalized_cost"]

    # 2. Zincir Düzeyinde Çift Kârlılık Göstergesi
    chain_sales_profit = chain_net - chain_cogs
    chain_sales_margin_pct = (chain_sales_profit / chain_net * Decimal("100.00")) if chain_net > 0 else Decimal("0.00")
    chain_sales_margin_pct = UnitConverter.round_currency(chain_sales_margin_pct)

    chain_op_profit = chain_sales_profit - chain_direct_spoilage
    chain_op_margin_pct = (chain_op_profit / chain_net * Decimal("100.00")) if chain_net > 0 else Decimal("0.00")
    chain_op_margin_pct = UnitConverter.round_currency(chain_op_margin_pct)

    chain_direct_spoilage_rate = (chain_direct_spoilage / chain_net * Decimal("100.00")) if chain_net > 0 else Decimal("0.00")
    chain_direct_spoilage_rate = UnitConverter.round_currency(chain_direct_spoilage_rate)

    chain_avg_basket = (chain_gross / Decimal(str(chain_receipts))) if chain_receipts > 0 else Decimal("0.00")
    chain_avg_basket = UnitConverter.round_currency(chain_avg_basket)

    reported_chain_target = sum((b["target_turnover"] for b in branch_summaries), Decimal("0.00"))
    total_chain_target = sum((b.target_daily_turnover for b in all_branches), Decimal("0.00"))
    chain_attainment_pct = (
        UnitConverter.round_currency((chain_gross / reported_chain_target * Decimal("100.00")))
        if reported_chain_target > Decimal("0.00")
        else Decimal("0.00")
    )

    # 3. Şube Karşılaştırma Sıralaması (Ciro ve Operasyonel Kârlılığa Göre)
    ranked_by_turnover = sorted(branch_summaries, key=lambda x: x["gross_turnover"], reverse=True)
    best_branch = ranked_by_turnover[0]["branch_name"] if ranked_by_turnover else "Veri Yok"
    lowest_branch = ranked_by_turnover[-1]["branch_name"] if ranked_by_turnover else "Veri Yok"

    # 4. SKT Risk Radarı (<3 Gün Kırmızı, <7 Gün Sarı, Geçmiş Gri)
    today = date.today()
    in_3_days = today + timedelta(days=3)
    in_7_days = today + timedelta(days=7)

    skt_query = db.query(ProductBatch).filter(
        ProductBatch.tenant_id == tenant_id,
        ProductBatch.is_active == True,
        ProductBatch.current_quantity > Decimal("0.000"),
        ProductBatch.expiration_date <= in_7_days
    )
    if allowed_branch_ids is not None:
        skt_query = skt_query.filter(ProductBatch.branch_id.in_(allowed_branch_ids))

    critical_batches = skt_query.order_by(ProductBatch.expiration_date.asc()).all()

    skt_alerts = []
    for b in critical_batches:
        days_left = (b.expiration_date - today).days
        severity = "EXPIRED" if days_left < 0 else ("CRITICAL" if days_left <= 3 else "WARNING")
        prod = db.query(Product).filter(Product.id == b.product_id).first()
        br = db.query(Branch).filter(Branch.id == b.branch_id).first()
        
        skt_alerts.append({
            "batch_id": b.id,
            "batch_code": b.batch_code,
            "branch_name": br.name if br else "Bilinmeyen Şube",
            "product_name": prod.name if prod else "Bilinmeyen Ürün",
            "current_quantity": b.current_quantity,
            "expiration_date": b.expiration_date.isoformat(),
            "days_left": days_left,
            "severity": severity,
            "total_risk_tl": UnitConverter.round_currency(b.current_quantity * b.unit_cost_ex_vat)
        })

    # 5. Öncelikli Yönetici Aksiyonları (P1/P2/P3 Kural Motoru)
    actions = []

    # Aksiyon 1: Eksik veri uyarısı (varsa şube yetkilisi ve telefonuyla)
    if missing_branches:
        contact_notes = []
        for m in missing_branches:
            if m.get("manager_name"):
                c_str = f"{m['branch_name']}: {m['manager_name']}"
                if m.get("manager_phone"):
                    c_str += f" ({m['manager_phone']})"
                contact_notes.append(c_str)
        contact_hint = f" İletişim: {'; '.join(contact_notes)}." if contact_notes else ""
        actions.append({
            "priority": "P1_URGENT",
            "title": "Şube Veri İletim Kesintisi",
            "affected_entity": f"{len(missing_branches)} Şube ({', '.join([m['branch_name'] for m in missing_branches])})",
            "problem": "Belirtilen şubelerin dün geceki satış/stok verileri merkeze ulaşmadı.",
            "impact": "Merkezi ciro ve kâr raporları eksik şubeler hariç hesaplanmıştır.",
            "action": f"Şube yetkilileriyle iletişime geçilmeli, yerel internet veya veri aktarımı kontrol edilmelidir.{contact_hint}",
            "responsible_role": "Bilgi İşlem / Bölge Müdürü"
        })

    # Aksiyon 1b: Stok / FEFO Maliyet Mutabakatı Bekleyen Satışlar
    if chain_recon_count > 0:
        actions.append({
            "priority": "P2_HIGH",
            "title": "Stok / FEFO Maliyet Mutabakatı Bekleyen Satış Belgeleri",
            "affected_entity": f"{chain_recon_count} Satış Belgesi ({UnitConverter.format_currency_tr(chain_recon_gross)})",
            "problem": (
                f"{chain_recon_count} adet satış belgesi ({UnitConverter.format_currency_tr(chain_recon_gross)} ciro) "
                "içeri aktarıldı ancak eşleşen stok partisi (Mal Kabul / İrsaliye) bulunmadığı için FEFO maliyeti (SMM) hesaplanamadı."
            ),
            "impact": "Sahte kârlılık üretilmemesi için bu belgeler kesinleşmiş kâr hesabına dahil edilmemiştir.",
            "action": "ERP / Excel İçe Aktar ekranından Mal Kabul / Stok İrsaliyesi dosyasını yükleyiniz; bekleyen satışlar otomatik FEFO ile mutabakata alınacaktır.",
            "responsible_role": "Stok & Mali İşler Sorumlusu"
        })

    # Aksiyon 2: SKT'si 3 günden az kalan kritik partiler
    urgent_skt = [s for s in skt_alerts if s["severity"] in ["CRITICAL", "EXPIRED"]]
    if urgent_skt:
        top_risk = urgent_skt[0]
        tot_risk_tl = sum((s["total_risk_tl"] for s in urgent_skt), Decimal("0.00"))
        actions.append({
            "priority": "P1_URGENT",
            "title": "SKT Kritik Ürün Tüketim / İndirim Aksiyonu",
            "affected_entity": f"{top_risk['branch_name']} — {top_risk['product_name']}",
            "problem": f"SKT'si 3 günden az kalan {len(urgent_skt)} parti ürün bulunmaktadır (Toplam Risk: {tot_risk_tl:,.2f} TL).",
            "impact": "Zamanında satılmazsa doğrudan fire maliyeti olarak operasyonel kârı eritecektir.",
            "action": "Acil tezgâh tadım/tanıtım indirimi uygulanmalı veya hızlı satan şubeye transfer edilmelidir.",
            "responsible_role": "Şube Müdürü / Satış Sorumlusu"
        })

    # Aksiyon 3: Yüksek fire veren şubeler
    high_spoilage_branches = [b for b in branch_summaries if b["direct_spoilage_rate_pct"] > Decimal("4.00")]
    for h in high_spoilage_branches:
        mgr_info = f" ({h['manager_name']}" + (f" • {h['manager_phone']}" if h.get("manager_phone") else "") + ")" if h.get("manager_name") else ""
        actions.append({
            "priority": "P2_HIGH",
            "title": f"Yüksek Doğrudan Fire Oranı ({h['branch_name']})",
            "affected_entity": h["branch_name"],
            "problem": f"Şube doğrudan fire oranı %{h['direct_spoilage_rate_pct']} seviyesine ulaşmıştır (Kayıp: {h['direct_spoilage_cost']:,.2f} TL).",
            "impact": "Satış brüt kârı yüksek olmasına rağmen operasyonel brüt kâr marjını düşürmüştür.",
            "action": f"Saklama/raf koşulları ve fire kontrol süreçleri denetlenmelidir{mgr_info}.",
            "responsible_role": f"Şube Yetkilisi{mgr_info}" if mgr_info else "Şube Müdürü / Kalite Sorumlusu"
        })

    # Aksiyon 4: Hedefin %85 altında kalan şubeler
    underperforming = [b for b in branch_summaries if b["attainment_pct"] < Decimal("85.00")]
    for u in underperforming:
        mgr_info = f" ({u['manager_name']}" + (f" • {u['manager_phone']}" if u.get("manager_phone") else "") + ")" if u.get("manager_name") else ""
        actions.append({
            "priority": "P2_HIGH",
            "title": f"Satış Hedef Gerçekleşme Sapması ({u['branch_name']})",
            "affected_entity": u["branch_name"],
            "problem": f"Günlük ciro hedefin gerisinde kalmıştır (Gerçekleşme: %{u['attainment_pct']}).",
            "impact": "Aylık şube bütçesinin gerisinde kalınma riski.",
            "action": f"Günün yoğun saatlerindeki müşteri/işlem trafiği ve reyon bulunurluğu incelenmelidir{mgr_info}.",
            "responsible_role": f"Şube Yetkilisi{mgr_info}" if mgr_info else "Şube Müdürü"
        })

    return {
        "report_date": target_date.isoformat(),
        "generated_at": datetime.utcnow().isoformat(),
        "tenant_id": tenant_id,
        "scoped_branch_ids": allowed_branch_ids,
        "is_complete_data": len(missing_branches) == 0,
        "total_branches_count": len(all_branches),
        "reported_branches_count": len(healthy_branches),
        "missing_branches": missing_branches,
        
        # Zincir Yönetim Özeti
        "chain_summary": {
            "gross_turnover": chain_gross,
            "gross_turnover_formatted": UnitConverter.format_currency_tr(chain_gross),
            "target_turnover": reported_chain_target,
            "target_turnover_formatted": UnitConverter.format_currency_tr(reported_chain_target),
            "reported_target_turnover": reported_chain_target,
            "reported_target_turnover_formatted": UnitConverter.format_currency_tr(reported_chain_target),
            "total_chain_target": total_chain_target,
            "total_chain_target_formatted": UnitConverter.format_currency_tr(total_chain_target),
            "attainment_pct": chain_attainment_pct,
            "net_sales_ex_vat": chain_net,
            "net_sales_ex_vat_formatted": UnitConverter.format_currency_tr(chain_net),
            "vat_amount": chain_vat,
            "cogs_fefo": chain_cogs,
            # Standart Karar Destek Metrikleri:
            "transaction_count": chain_receipts,
            "receipt_count": chain_receipts,
            "reconciliation_required_count": chain_recon_count,
            "reconciliation_gross_turnover": chain_recon_gross,
            "reconciliation_gross_turnover_formatted": UnitConverter.format_currency_tr(chain_recon_gross),
            "total_reported_gross_turnover": chain_gross + chain_recon_gross,
            "total_reported_transaction_count": chain_receipts + chain_recon_count,
            "average_transaction_amount": chain_avg_basket,
            "average_transaction_amount_formatted": UnitConverter.format_currency_tr(chain_avg_basket),
            "average_basket_size": chain_avg_basket,
            "sales_gross_profit": chain_sales_profit,
            "sales_gross_margin_pct": chain_sales_margin_pct,
            "direct_spoilage_cost": chain_direct_spoilage,
            "direct_spoilage_rate_pct": chain_direct_spoilage_rate,
            "operational_gross_profit": chain_op_profit,
            "operational_gross_margin_pct": chain_op_margin_pct,
            "prep_loss_capitalized_cost": chain_prep_loss,
            "best_branch": best_branch,
            "lowest_branch": lowest_branch
        },
        
        # Şube Detayları
        "branches": branch_summaries,
        
        # Riskler ve Aksiyonlar
        "skt_alerts": skt_alerts,
        "prioritized_actions": actions
    }
