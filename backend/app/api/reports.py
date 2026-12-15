import os
from datetime import datetime, date
from typing import List, Optional
from pathlib import Path
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
from sqlalchemy import func, desc

from backend.app.core.config import settings
from backend.app.models.base import get_db
from backend.app.models.production import Tenant, ProductionRecord, DowntimeRecord, OrderRecord
from backend.app.models.report import DailyReport, KpiResult, AlertItem, ActionItem
from backend.app.reporting.briefing_generator import generate_morning_briefing
from backend.app.reporting.ai_assistant import generate_ai_narrative
from backend.app.reporting.pdf_exporter import export_briefing_to_pdf
from backend.app.schemas.report import DailyBriefingReportDto, ReportListSummaryDto
from backend.app.core.auth import (
    require_roles,
    get_current_user,
    get_current_tenant_id,
    log_security_violation,
    AuthenticatedUser
)

router = APIRouter(prefix="/reports", tags=["Reports"], dependencies=[Depends(require_roles(["ADMIN", "MANAGER", "READONLY"]))])


def get_manufacturing_tenant(
    db: Session,
    current_user: AuthenticatedUser,
    client_tenant_id: Optional[str] = None
) -> Tenant:
    """
    Üretim raporlama tenant'ını sunucu tarafındaki doğrulanmış `current_user.tenant_id` üzerinden çözümler.
    - Eksik tenant_id varsayılan olarak 403 ile reddedilir.
    - İstemciden farklı tenant_id gönderilmişse 403 ile reddedilir ve güvenlik loguna yazılır.
    - Her kiracı yalnızca kendi Tenant kaydına ve kendi üretim/duruş/sipariş/rapor kayıtlarına erişebilir.
    """
    if not current_user or not current_user.tenant_id or not current_user.tenant_id.strip():
        log_security_violation("MFG_MISSING_TENANT_ID", user=current_user, details={"module": "reports"})
        raise HTTPException(
            status_code=403,
            detail="Güvenlik İhlali: Eksik işletme (tenant) kimliği ile üretim raporlarına erişilemez."
        )

    user_tid = current_user.tenant_id.strip()
    if client_tenant_id is not None and client_tenant_id.strip() != user_tid:
        log_security_violation(
            "MFG_CROSS_TENANT_ACCESS",
            user=current_user,
            details={"module": "reports", "requested_tenant_id": client_tenant_id}
        )
        raise HTTPException(
            status_code=403,
            detail=f"Güvenlik İhlali: Farklı bir işletmenin ({client_tenant_id}) üretim raporlarına erişim yasaktır."
        )

    tenant = db.query(Tenant).filter(Tenant.id == user_tid).first()
    if tenant:
        return tenant

    # İlk kez bu kiracı için üretim kaydı oluşturuluyorsa izole Tenant satırı aç
    tenant = Tenant(id=user_tid, name=f"Fabrika ({user_tid})")
    db.add(tenant)
    db.commit()
    db.refresh(tenant)
    return tenant

PDF_STORAGE_DIR = settings.STORAGE_DIR / "pdf_reports"
PDF_STORAGE_DIR.mkdir(parents=True, exist_ok=True)

@router.get("/latest-date")
def get_latest_data_date(
    client_tenant_id: Optional[str] = Query(None),
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Veritabanında kayıtlı en son üretim tarihini döner (yalnızca oturumdaki kiracı için)."""
    tenant = get_manufacturing_tenant(db, current_user, client_tenant_id=client_tenant_id)
    latest_prod = db.query(func.max(ProductionRecord.record_date)).filter(ProductionRecord.tenant_id == tenant.id).scalar()
    latest_down = db.query(func.max(DowntimeRecord.record_date)).filter(DowntimeRecord.tenant_id == tenant.id).scalar()
    latest_date = latest_prod or latest_down or date.today()
    return {"latest_date": str(latest_date)}


@router.post("/generate", response_model=DailyBriefingReportDto)
def generate_report_endpoint(
    target_date: Optional[str] = Query(None, description="YYYY-MM-DD formatında tarih (varsayılan: son veri tarihi)"),
    use_ai: bool = Query(False, description="Yapay zekâ doğal dil anlatımını etkinleştir"),
    client_tenant_id: Optional[str] = Query(None),
    current_user: AuthenticatedUser = Depends(require_roles(["ADMIN", "MANAGER"])),
    db: Session = Depends(get_db)
):
    """
    Belirli bir gün için sabah brifingini hesaplar, sapmaları ve aksiyonları belirler
    ve raporu veritabanına kaydeder. Yalnızca ADMIN/MANAGER yetkisiyle çalıştırılabilir.
    """
    return _generate_and_save_report(
        target_date=target_date,
        use_ai=use_ai,
        db=db,
        current_user=current_user,
        client_tenant_id=client_tenant_id
    )


def _generate_and_save_report(
    target_date: Optional[str],
    use_ai: bool,
    db: Session,
    current_user: AuthenticatedUser,
    client_tenant_id: Optional[str] = None
):
    tenant = get_manufacturing_tenant(db, current_user, client_tenant_id=client_tenant_id)
        
    # Tarihi belirle
    if target_date:
        try:
            rep_date = datetime.strptime(target_date, "%Y-%m-%d").date()
        except ValueError:
            raise HTTPException(status_code=400, detail="Geçersiz tarih formatı. YYYY-MM-DD bekleniyor.")
    else:
        latest = db.query(func.max(ProductionRecord.record_date)).filter(ProductionRecord.tenant_id == tenant.id).scalar()
        rep_date = latest or date.today()
        
    # İlgili tarihteki kayıtları çek
    prods = db.query(ProductionRecord).filter(ProductionRecord.tenant_id == tenant.id, ProductionRecord.record_date == rep_date).all()
    downs = db.query(DowntimeRecord).filter(DowntimeRecord.tenant_id == tenant.id, DowntimeRecord.record_date == rep_date).all()
    orders = db.query(OrderRecord).filter(OrderRecord.tenant_id == tenant.id).all()
    
    prod_dicts = [{
        "record_date": p.record_date,
        "shift": p.shift,
        "work_center": p.work_center,
        "machine_code": p.machine_code,
        "product_code": p.product_code,
        "product_name": p.product_name,
        "planned_qty": p.planned_qty,
        "actual_qty": p.actual_qty,
        "good_qty": p.good_qty,
        "scrap_qty": p.scrap_qty,
        "planned_runtime_min": p.planned_runtime_min,
        "actual_runtime_min": p.actual_runtime_min
    } for p in prods]
    
    down_dicts = [{
        "record_date": d.record_date,
        "shift": d.shift,
        "machine_code": d.machine_code,
        "category": d.category,
        "reason": d.reason,
        "duration_min": d.duration_min
    } for d in downs]
    
    order_dicts = [{
        "order_no": o.order_no,
        "customer_name": o.customer_name,
        "product_code": o.product_code,
        "order_qty": o.order_qty,
        "delivered_qty": o.delivered_qty,
        "planned_delivery_date": o.planned_delivery_date,
        "actual_delivery_date": o.actual_delivery_date,
        "status": o.status
    } for o in orders]
    
    # Brifingi oluştur
    briefing = generate_morning_briefing(
        report_date=rep_date,
        production_records=prod_dicts,
        downtime_records=down_dicts,
        order_records=order_dicts,
        tenant_name=tenant.name
    )
    
    # İsteğe bağlı AI anlatımı
    ai_narrative = None
    if use_ai:
        ai_narrative = generate_ai_narrative(briefing)
        briefing["ai_narrative"] = ai_narrative

    # Daha önce aynı tarih için rapor varsa güncelle, yoksa yeni oluştur
    existing_report = db.query(DailyReport).filter(DailyReport.tenant_id == tenant.id, DailyReport.report_date == rep_date).first()
    if existing_report:
        report_obj = existing_report
        # Eski bağımlı ilişkileri temizle
        db.query(KpiResult).filter(KpiResult.report_id == report_obj.id).delete()
        db.query(AlertItem).filter(AlertItem.report_id == report_obj.id).delete()
        db.query(ActionItem).filter(ActionItem.report_id == report_obj.id).delete()
    else:
        report_obj = DailyReport(tenant_id=tenant.id, report_date=rep_date)
        db.add(report_obj)
        
    report_obj.title = briefing["title"]
    report_obj.executive_summary = briefing["executive_summary"]
    report_obj.ai_narrative = ai_narrative
    report_obj.overall_attainment_pct = briefing["overall_attainment_pct"]
    report_obj.overall_scrap_pct = briefing["overall_scrap_pct"]
    report_obj.overall_downtime_pct = briefing["overall_downtime_pct"]
    report_obj.total_planned_qty = briefing["total_planned_qty"]
    report_obj.total_actual_qty = briefing["total_actual_qty"]
    report_obj.total_scrap_qty = briefing["total_scrap_qty"]
    report_obj.total_downtime_min = briefing["total_downtime_min"]
    report_obj.critical_alerts_count = briefing["critical_alerts_count"]
    report_obj.warning_alerts_count = briefing["warning_alerts_count"]
    report_obj.open_actions_count = briefing["open_actions_count"]
    
    report_obj.production_section = briefing["production_section"]
    report_obj.downtime_section = briefing["downtime_section"]
    report_obj.quality_section = briefing["quality_section"]
    report_obj.order_risk_section = briefing["order_risk_section"]
    report_obj.priorities_section = briefing["priorities_section"]
    report_obj.data_quality_notes = briefing["data_quality_notes"]
    
    db.commit()
    db.refresh(report_obj)
    
    # KPI'ları veritabanına ekle
    for k in briefing["kpis"]:
        db.add(KpiResult(
            report_id=report_obj.id,
            metric_key=k["metric_key"],
            metric_name=k["metric_name"],
            category=k["category"],
            metric_value=k["metric_value"],
            target_value=k["target_value"],
            deviation_value=k["deviation_value"],
            unit=k["unit"],
            formula_repr=k["formula_repr"],
            data_adequacy=k["data_adequacy"]
        ))
        
    # Uyarıları ekle
    for a in briefing["alerts"]:
        db.add(AlertItem(
            report_id=report_obj.id,
            severity=a["severity"],
            category=a["category"],
            title=a["title"],
            message=a["message"],
            actual_value=a.get("actual_value"),
            threshold_value=a.get("threshold_value"),
            source_refs=a.get("source_refs", {})
        ))
        
    # Aksiyonları ekle
    for act in briefing["priorities_section"]:
        db.add(ActionItem(
            report_id=report_obj.id,
            title=act["title"],
            description=act["description"],
            assigned_role=act["assigned_role"],
            priority=act["priority"],
            verification_method=act.get("verification_method")
        ))
        
    db.commit()
    
    briefing["id"] = report_obj.id
    briefing["machine_performances"] = briefing["production_section"].get("machines", [])
    briefing["shift_performances"] = briefing["production_section"].get("shifts", [])
    briefing["downtime_causes"] = briefing["downtime_section"].get("pareto_causes", [])
    briefing["order_risks"] = briefing["order_risk_section"].get("late_orders", []) + briefing["order_risk_section"].get("due_today_orders", [])
    briefing["priorities"] = briefing["priorities_section"]
    
    return briefing


@router.get("/daily/{target_date}", response_model=DailyBriefingReportDto)
def get_daily_report(
    target_date: str,
    client_tenant_id: Optional[str] = Query(None),
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Kayıtlı bir günlük raporu getirir (kiracı izolasyonlu)."""
    try:
        rep_date = datetime.strptime(target_date, "%Y-%m-%d").date()
    except ValueError:
        raise HTTPException(status_code=400, detail="Geçersiz tarih formatı (YYYY-MM-DD)")
        
    tenant = get_manufacturing_tenant(db, current_user, client_tenant_id=client_tenant_id)
    report = db.query(DailyReport).filter(DailyReport.tenant_id == tenant.id, DailyReport.report_date == rep_date).first()
    if not report:
        # Eğer henüz oluşturulmamışsa otomatik üret
        return _generate_and_save_report(
            target_date=target_date,
            use_ai=False,
            db=db,
            current_user=current_user,
            client_tenant_id=client_tenant_id
        )
        
    # DTO'ya dönüştür
    kpis = [{
        "metric_key": k.metric_key,
        "metric_name": k.metric_name,
        "category": k.category,
        "metric_value": k.metric_value,
        "target_value": k.target_value,
        "deviation_value": k.deviation_value,
        "unit": k.unit,
        "formula_repr": k.formula_repr,
        "data_adequacy": k.data_adequacy
    } for k in report.kpis]
    
    alerts = [{
        "id": a.id,
        "severity": a.severity,
        "category": a.category,
        "title": a.title,
        "message": a.message,
        "actual_value": a.actual_value,
        "threshold_value": a.threshold_value,
        "source_refs": a.source_refs or {}
    } for a in report.alerts]
    
    actions = [{
        "id": act.id,
        "title": act.title,
        "description": act.description,
        "assigned_role": act.assigned_role,
        "priority": act.priority,
        "verification_method": act.verification_method,
        "status": act.status
    } for act in report.actions]
    
    prod_sec = report.production_section or {}
    down_sec = report.downtime_section or {}
    ord_sec = report.order_risk_section or {}
    
    return {
        "id": report.id,
        "report_date": str(report.report_date),
        "title": report.title,
        "generated_at": report.generated_at.isoformat() if report.generated_at else "",
        "executive_summary": report.executive_summary or "",
        "ai_narrative": report.ai_narrative,
        "overall_attainment_pct": report.overall_attainment_pct,
        "overall_scrap_pct": report.overall_scrap_pct,
        "overall_downtime_pct": report.overall_downtime_pct,
        "total_planned_qty": report.total_planned_qty,
        "total_actual_qty": report.total_actual_qty,
        "total_scrap_qty": report.total_scrap_qty,
        "total_downtime_min": report.total_downtime_min,
        "kpis": kpis,
        "machine_performances": prod_sec.get("machines", []),
        "shift_performances": prod_sec.get("shifts", []),
        "downtime_causes": down_sec.get("pareto_causes", []),
        "alerts": alerts,
        "order_risks": ord_sec.get("late_orders", []) + ord_sec.get("due_today_orders", []),
        "priorities": actions,
        "data_quality_notes": report.data_quality_notes or {}
    }


@router.get("/history", response_model=List[ReportListSummaryDto])
def list_reports_history(
    limit: int = 30,
    client_tenant_id: Optional[str] = Query(None),
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Geçmiş raporların özet listesini döner (kiracı izolasyonlu)."""
    tenant = get_manufacturing_tenant(db, current_user, client_tenant_id=client_tenant_id)
    reports = db.query(DailyReport).filter(DailyReport.tenant_id == tenant.id).order_by(desc(DailyReport.report_date)).limit(max(1, min(limit, 100))).all()
    res = []
    for r in reports:
        res.append(ReportListSummaryDto(
            id=r.id,
            report_date=str(r.report_date),
            title=r.title,
            overall_attainment_pct=r.overall_attainment_pct,
            overall_scrap_pct=r.overall_scrap_pct,
            overall_downtime_pct=r.overall_downtime_pct,
            critical_alerts_count=r.critical_alerts_count,
            open_actions_count=r.open_actions_count,
            generated_at=r.generated_at.isoformat() if r.generated_at else ""
        ))
    return res


@router.get("/{report_id}/pdf")
def download_report_pdf(
    report_id: str,
    client_tenant_id: Optional[str] = Query(None),
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Raporu offline A4 PDF formatında üretip indirilebilir dosya olarak sunar."""
    tenant = get_manufacturing_tenant(db, current_user, client_tenant_id=client_tenant_id)
    report = db.query(DailyReport).filter(DailyReport.tenant_id == tenant.id, DailyReport.id == report_id).first()
    if not report:
        raise HTTPException(status_code=404, detail="Rapor bulunamadı.")
        
    pdf_filename = f"Sabah_Brifingi_{str(report.report_date).replace('-', '')}.pdf"
    pdf_path = PDF_STORAGE_DIR / pdf_filename
    
    # Rapor DTO verisini hazırla
    rep_dto = get_daily_report(
        target_date=str(report.report_date),
        client_tenant_id=client_tenant_id,
        current_user=current_user,
        db=db
    )
    
    export_briefing_to_pdf(rep_dto, str(pdf_path))
    
    return FileResponse(
        path=str(pdf_path),
        filename=pdf_filename,
        media_type="application/pdf"
    )
