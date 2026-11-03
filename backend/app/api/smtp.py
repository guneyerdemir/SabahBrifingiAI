"""
Sabah Brifingi AI — E-Posta (SMTP) Dağıtım API Uç Noktaları
"""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from typing import List, Optional
from sqlalchemy.orm import Session

from backend.app.models.base import get_db
from backend.app.models.settings import SystemSetting
from backend.app.reporting.email_dispatcher import email_dispatcher, SmtpSettings

router = APIRouter(prefix="/smtp", tags=["SMTP Distribution"])


class SmtpConfigDto(BaseModel):
    enabled: bool = False
    smtp_server: str = "smtp.gmail.com"
    smtp_port: int = 587
    use_tls: bool = True
    use_ssl: bool = False
    username: str = ""
    password: str = ""
    sender_email: str = "sabah.brifingi@firma.com"
    sender_name: str = "Sabah Brifingi AI"
    recipients: List[str] = []


class SendTestEmailDto(BaseModel):
    to_email: str
    config: Optional[SmtpConfigDto] = None


@router.get("/config", response_model=SmtpConfigDto)
def get_smtp_config(db: Session = Depends(get_db)):
    """Mevcut SMTP dağıtım yapılandırmasını döner."""
    setting = db.query(SystemSetting).filter(SystemSetting.key == "smtp_config").first()
    if setting and setting.value_json:
        return SmtpConfigDto(**setting.value_json)
    return SmtpConfigDto()


@router.post("/config", response_model=SmtpConfigDto)
def update_smtp_config(dto: SmtpConfigDto, db: Session = Depends(get_db)):
    """SMTP dağıtım yapılandırmasını günceller."""
    setting = db.query(SystemSetting).filter(SystemSetting.key == "smtp_config").first()
    if not setting:
        setting = SystemSetting(key="smtp_config", description="SMTP Dağıtım Ayarları")
        db.add(setting)
    
    setting.value_json = dto.model_dump()
    db.commit()
    
    # Global email dispatcher'ı güncelle
    email_dispatcher.settings = SmtpSettings(**dto.model_dump())
    return dto


@router.post("/test-connection")
def test_smtp_connection(dto: SmtpConfigDto):
    """Verilen SMTP ayarlarına göre sunucuya bağlanıp kimlik doğrulamasını test eder."""
    cfg = SmtpSettings(**dto.model_dump())
    return email_dispatcher.test_connection(cfg)


@router.post("/send-test")
def send_test_email(dto: SendTestEmailDto):
    """Belirtilen adrese test e-postası iletir."""
    cfg = SmtpSettings(**dto.config.model_dump()) if dto.config else email_dispatcher.settings
    return email_dispatcher.send_test_email(dto.to_email, cfg)
