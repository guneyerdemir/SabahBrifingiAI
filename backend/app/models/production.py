import uuid
from decimal import Decimal
from datetime import datetime, date
from sqlalchemy import Column, String, Integer, Float, Date, DateTime, JSON, ForeignKey, Text
from sqlalchemy.orm import relationship
from backend.app.models.base import Base
from backend.app.core.types import PreciseDecimal

def generate_uuid() -> str:
    return str(uuid.uuid4())

class Tenant(Base):
    __tablename__ = "tenants"
    
    id = Column(String(36), primary_key=True, default=generate_uuid)
    name = Column(String(100), nullable=False, default="Fabrika 1")
    timezone = Column(String(50), default="Europe/Istanbul")
    created_at = Column(DateTime, default=datetime.utcnow)
    
    upload_batches = relationship("UploadBatch", back_populates="tenant", cascade="all, delete-orphan")
    daily_reports = relationship("DailyReport", back_populates="tenant", cascade="all, delete-orphan")


class UploadBatch(Base):
    __tablename__ = "upload_batches"
    
    id = Column(String(36), primary_key=True, default=generate_uuid)
    tenant_id = Column(String(36), ForeignKey("tenants.id"), nullable=False, index=True)
    file_name = Column(String(255), nullable=False)
    file_hash = Column(String(64), nullable=False, index=True) # SHA256 mükerrerlik engelleme
    dataset_type = Column(String(50), nullable=False) # PRODUCTION, DOWNTIME, ORDER, COMBINED
    data_period_start = Column(Date, nullable=True)
    data_period_end = Column(Date, nullable=True)
    total_rows = Column(Integer, default=0)
    valid_rows = Column(Integer, default=0)
    error_rows = Column(Integer, default=0)
    error_details = Column(JSON, default=list)
    status = Column(String(20), default="PROCESSED") # PROCESSED, FAILED, PARTIAL
    uploaded_at = Column(DateTime, default=datetime.utcnow)
    
    tenant = relationship("Tenant", back_populates="upload_batches")
    production_records = relationship("ProductionRecord", back_populates="batch", cascade="all, delete-orphan")
    downtime_records = relationship("DowntimeRecord", back_populates="batch", cascade="all, delete-orphan")
    order_records = relationship("OrderRecord", back_populates="batch", cascade="all, delete-orphan")


class ProductionRecord(Base):
    __tablename__ = "production_records"
    
    id = Column(String(36), primary_key=True, default=generate_uuid)
    batch_id = Column(String(36), ForeignKey("upload_batches.id"), nullable=False, index=True)
    tenant_id = Column(String(36), nullable=False, index=True)
    record_date = Column(Date, nullable=False, index=True)
    shift = Column(String(50), nullable=True, default="Vardiya 1")
    work_center = Column(String(100), nullable=True) # Hat / Bölüm
    machine_code = Column(String(100), nullable=False, index=True) # Makine veya Tezgâh
    product_code = Column(String(100), nullable=True, index=True)
    product_name = Column(String(255), nullable=True)
    
    # PreciseDecimal: Miktar alanları için 3 basamak hassasiyet (14, 3)
    planned_qty = Column(PreciseDecimal(14, 3), nullable=True) # Planlanan Üretim Adedi
    actual_qty = Column(PreciseDecimal(14, 3), nullable=True)  # Gerçekleşen Toplam Üretim Adedi
    good_qty = Column(PreciseDecimal(14, 3), nullable=True)    # Sağlam Ürün Adedi
    scrap_qty = Column(PreciseDecimal(14, 3), nullable=True)   # Fire Adedi
    
    # Süre alanları için kurumsal dakika hassasiyeti (10, 2)
    planned_runtime_min = Column(PreciseDecimal(10, 2), nullable=True) # Planlanan Çalışma Süresi (dk)
    actual_runtime_min = Column(PreciseDecimal(10, 2), nullable=True)  # Gerçekleşen Çalışma Süresi (dk)
    
    raw_extra = Column(JSON, default=dict)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    batch = relationship("UploadBatch", back_populates="production_records")


class DowntimeRecord(Base):
    __tablename__ = "downtime_records"
    
    id = Column(String(36), primary_key=True, default=generate_uuid)
    batch_id = Column(String(36), ForeignKey("upload_batches.id"), nullable=False, index=True)
    tenant_id = Column(String(36), nullable=False, index=True)
    record_date = Column(Date, nullable=False, index=True)
    shift = Column(String(50), nullable=True)
    machine_code = Column(String(100), nullable=False, index=True)
    category = Column(String(50), default="UNPLANNED") # PLANNED, UNPLANNED, BREAK, SETUP
    reason = Column(String(255), nullable=False) # Duruş Nedeni
    duration_min = Column(PreciseDecimal(10, 2), nullable=False)  # Duruş Süresi (dk)
    root_cause_notes = Column(Text, nullable=True)
    
    created_at = Column(DateTime, default=datetime.utcnow)
    
    batch = relationship("UploadBatch", back_populates="downtime_records")


class OrderRecord(Base):
    __tablename__ = "order_records"
    
    id = Column(String(36), primary_key=True, default=generate_uuid)
    batch_id = Column(String(36), ForeignKey("upload_batches.id"), nullable=False, index=True)
    tenant_id = Column(String(36), nullable=False, index=True)
    order_no = Column(String(100), nullable=False, index=True)
    customer_name = Column(String(255), nullable=True)
    product_code = Column(String(100), nullable=False)
    order_qty = Column(PreciseDecimal(14, 3), nullable=False)
    delivered_qty = Column(PreciseDecimal(14, 3), default=Decimal("0.000"))
    planned_delivery_date = Column(Date, nullable=False, index=True) # Termin Tarihi
    actual_delivery_date = Column(Date, nullable=True)
    status = Column(String(50), default="PENDING") # PENDING, DELIVERED, DELAYED, CANCELLED
    
    created_at = Column(DateTime, default=datetime.utcnow)
    
    batch = relationship("UploadBatch", back_populates="order_records")
