import uuid
from datetime import datetime
from sqlalchemy import Column, String, Float, Integer, JSON, DateTime, Boolean, UniqueConstraint
from backend.app.models.base import Base

def generate_uuid() -> str:
    return str(uuid.uuid4())

class SystemSetting(Base):
    __tablename__ = "system_settings"
    
    key = Column(String(100), primary_key=True)
    value_str = Column(String(255), nullable=True)
    value_json = Column(JSON, nullable=True)
    description = Column(String(255), nullable=True)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class MappingProfile(Base):
    """
    Onaylanmış Dosya / ERP Şema Eşleştirme Profili (Schema Fingerprint).
    Aynı yapıdaki dosyaların tekrar onay gerektirmeden otomatik içe aktarılmasını sağlar
    ve şema değişikliklerini (yeni/eksik kolon) anında algılar.
    """
    __tablename__ = "mapping_profiles"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    tenant_id = Column(String(36), nullable=False, index=True)
    profile_name = Column(String(150), nullable=False)
    source_type = Column(String(50), default="EXCEL") # EXCEL, CSV, ERP_VIEW
    schema_fingerprint = Column(String(64), nullable=False, index=True) # Normalize kolon listesi SHA-256
    detected_dataset_type = Column(String(50), nullable=False) # RETAIL_SALES, PRODUCTION, DOWNTIME, ORDER
    column_mappings = Column(JSON, nullable=False, default=dict)
    data_type_conversions = Column(JSON, nullable=True, default=dict)
    unit_conversions = Column(JSON, nullable=True, default=dict)
    confidence_score = Column(Float, default=100.0)
    is_approved = Column(Boolean, default=True)
    approved_by = Column(String(100), default="admin")
    approved_at = Column(DateTime, default=datetime.utcnow)
    last_used_at = Column(DateTime, default=datetime.utcnow)
    usage_count = Column(Integer, default=1)

    __table_args__ = (
        UniqueConstraint("tenant_id", "schema_fingerprint", name="uq_tenant_schema_fingerprint"),
    )
