from typing import Optional, List, Dict, Any
from datetime import date, datetime
from pydantic import BaseModel, Field
from backend.app.schemas.kpi import KpiItemDto, MachinePerformanceDto, ShiftPerformanceDto, DowntimeCauseDto

class AlertDto(BaseModel):
    id: Optional[str] = None
    severity: str # CRITICAL, WARNING, INFO
    category: str # PRODUCTION, QUALITY, DOWNTIME, ORDER, DATA_QUALITY
    title: str
    message: str
    actual_value: Optional[float] = None
    threshold_value: Optional[float] = None
    source_refs: Dict[str, Any] = {}

class ActionDto(BaseModel):
    id: Optional[str] = None
    title: str
    description: str
    assigned_role: str
    priority: str # P1_URGENT, P2_HIGH, P3_NORMAL
    verification_method: Optional[str] = None
    status: str = "OPEN"

class OrderRiskDto(BaseModel):
    order_no: str
    customer_name: Optional[str]
    product_code: str
    order_qty: float
    delivered_qty: float
    planned_delivery_date: str
    delay_days: int
    risk_level: str # CRITICAL, WARNING, ON_TRACK
    risk_reason: str

class DailyBriefingReportDto(BaseModel):
    id: str
    report_date: str
    title: str
    generated_at: str
    
    # Yönetici Özeti (İlk 5 bulgu)
    executive_summary: str
    ai_narrative: Optional[str] = None
    
    # Temel Metrikler
    overall_attainment_pct: Optional[float] = None
    overall_scrap_pct: Optional[float] = None
    overall_oee_pct: Optional[float] = None
    overall_downtime_pct: Optional[float] = None
    total_planned_qty: Optional[float] = None
    total_actual_qty: Optional[float] = None
    total_scrap_qty: Optional[float] = None
    total_downtime_min: Optional[float] = None
    
    # 7 Rapor Bölümü Detayları
    kpis: List[KpiItemDto] = []
    machine_performances: List[MachinePerformanceDto] = []
    shift_performances: List[ShiftPerformanceDto] = []
    downtime_causes: List[DowntimeCauseDto] = []
    alerts: List[AlertDto] = []
    order_risks: List[OrderRiskDto] = []
    priorities: List[ActionDto] = []
    data_quality_notes: Dict[str, Any] = {}

class ReportListSummaryDto(BaseModel):
    id: str
    report_date: str
    title: str
    overall_attainment_pct: Optional[float]
    overall_scrap_pct: Optional[float]
    overall_downtime_pct: Optional[float]
    critical_alerts_count: int
    open_actions_count: int
    generated_at: str
