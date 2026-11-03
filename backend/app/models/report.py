import uuid
from datetime import datetime, date
from sqlalchemy import Column, String, Integer, Float, Date, DateTime, JSON, ForeignKey, Text
from sqlalchemy.orm import relationship
from backend.app.models.base import Base

def generate_uuid() -> str:
    return str(uuid.uuid4())

class DailyReport(Base):
    __tablename__ = "daily_reports"
    
    id = Column(String(36), primary_key=True, default=generate_uuid)
    tenant_id = Column(String(36), ForeignKey("tenants.id"), nullable=False, index=True)
    report_date = Column(Date, nullable=False, index=True)
    title = Column(String(255), nullable=False)
    
    # Yönetici Özeti ve AI Metni
    executive_summary = Column(Text, nullable=True)
    ai_narrative = Column(Text, nullable=True) # İsteğe bağlı LLM çıktısı
    
    # Kritik Üst Düzey Metrikler (Hızlı Dashboard Gösterimi İçin)
    overall_attainment_pct = Column(Float, nullable=True) # Gerçekleşme Oranı %
    overall_scrap_pct = Column(Float, nullable=True)      # Fire Oranı %
    overall_downtime_pct = Column(Float, nullable=True)   # Duruş Oranı %
    total_planned_qty = Column(Float, nullable=True)
    total_actual_qty = Column(Float, nullable=True)
    total_scrap_qty = Column(Float, nullable=True)
    total_downtime_min = Column(Float, nullable=True)
    
    critical_alerts_count = Column(Integer, default=0)
    warning_alerts_count = Column(Integer, default=0)
    open_actions_count = Column(Integer, default=0)
    
    # Rapor Bölümleri Detaylı JSON
    production_section = Column(JSON, default=dict)
    downtime_section = Column(JSON, default=dict)
    quality_section = Column(JSON, default=dict)
    order_risk_section = Column(JSON, default=dict)
    priorities_section = Column(JSON, default=list)
    data_quality_notes = Column(JSON, default=dict)
    
    generated_at = Column(DateTime, default=datetime.utcnow)
    
    tenant = relationship("Tenant", back_populates="daily_reports")
    kpis = relationship("KpiResult", back_populates="report", cascade="all, delete-orphan")
    alerts = relationship("AlertItem", back_populates="report", cascade="all, delete-orphan")
    actions = relationship("ActionItem", back_populates="report", cascade="all, delete-orphan")


class KpiResult(Base):
    __tablename__ = "kpi_results"
    
    id = Column(String(36), primary_key=True, default=generate_uuid)
    report_id = Column(String(36), ForeignKey("daily_reports.id"), nullable=False, index=True)
    metric_key = Column(String(100), nullable=False, index=True)
    metric_name = Column(String(255), nullable=False)
    category = Column(String(50), nullable=False) # PRODUCTION, QUALITY, DOWNTIME, DELIVERY
    metric_value = Column(Float, nullable=True)
    target_value = Column(Float, nullable=True)
    deviation_value = Column(Float, nullable=True)
    unit = Column(String(20), nullable=False, default="%")
    formula_repr = Column(String(255), nullable=True)
    data_adequacy = Column(String(20), default="FULL") # FULL, PARTIAL, INSUFFICIENT
    
    report = relationship("DailyReport", back_populates="kpis")


class AlertItem(Base):
    __tablename__ = "alert_items"
    
    id = Column(String(36), primary_key=True, default=generate_uuid)
    report_id = Column(String(36), ForeignKey("daily_reports.id"), nullable=False, index=True)
    severity = Column(String(20), nullable=False) # CRITICAL, WARNING, INFO
    category = Column(String(50), nullable=False) # PRODUCTION, QUALITY, DOWNTIME, ORDER, DATA_QUALITY
    title = Column(String(255), nullable=False)
    message = Column(Text, nullable=False)
    actual_value = Column(Float, nullable=True)
    threshold_value = Column(Float, nullable=True)
    source_refs = Column(JSON, default=dict) # Hangi makine, sipariş veya ürün
    
    created_at = Column(DateTime, default=datetime.utcnow)
    
    report = relationship("DailyReport", back_populates="alerts")


class ActionItem(Base):
    __tablename__ = "action_items"
    
    id = Column(String(36), primary_key=True, default=generate_uuid)
    report_id = Column(String(36), ForeignKey("daily_reports.id"), nullable=False, index=True)
    title = Column(String(255), nullable=False)
    description = Column(Text, nullable=False)
    assigned_role = Column(String(100), nullable=False) # Üretim Müdürü, Bakım Şefi, Kalite Kontrol, vb.
    priority = Column(String(20), default="P2_HIGH") # P1_URGENT, P2_HIGH, P3_NORMAL
    verification_method = Column(Text, nullable=True) # Doğrulama için gereken bilgi
    status = Column(String(20), default="OPEN") # OPEN, IN_PROGRESS, COMPLETED
    
    created_at = Column(DateTime, default=datetime.utcnow)
    
    report = relationship("DailyReport", back_populates="actions")
