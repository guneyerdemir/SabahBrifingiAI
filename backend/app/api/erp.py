"""
Sabah Brifingi AI — ERP Entegrasyon API Uç Noktaları
"""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from typing import Optional, Dict, Any
from datetime import date
from sqlalchemy.orm import Session

from backend.app.models.base import get_db
from backend.app.core.auth import require_roles, AuthenticatedUser
from backend.app.core.scheduler import automation_scheduler
from backend.app.adapters.erp.security import mask_connection_string
from backend.app.adapters.erp.implementations import (
    LogoErpAdapter,
    MikroErpAdapter,
    NetsisErpAdapter,
    GenericSqlAdapter,
    DemoErpSimulator,
)

router = APIRouter(prefix="/erp", tags=["ERP Integration"])


class ErpConnectionDto(BaseModel):
    erp_type: str = "DEMO_SIMULATOR"  # DEMO_SIMULATOR | LOGO | MIKRO | NETSIS | GENERIC_SQL
    connection_string: Optional[str] = ""
    production_view: Optional[str] = "vw_SabahBrifingi_Uretim"
    downtime_view: Optional[str] = "vw_SabahBrifingi_Duruslar"
    orders_view: Optional[str] = "vw_SabahBrifingi_Siparisler"


class ErpSyncDto(BaseModel):
    target_date: str  # YYYY-MM-DD
    erp_type: str = "DEMO_SIMULATOR"
    connection_string: Optional[str] = ""


def get_adapter(dto: ErpConnectionDto):
    if dto.erp_type == "DEMO_SIMULATOR":
        return DemoErpSimulator()
    elif dto.erp_type == "LOGO":
        return LogoErpAdapter(
            connection_string=dto.connection_string or "",
            production_view=dto.production_view or "vw_SabahBrifingi_Uretim",
            downtime_view=dto.downtime_view or "vw_SabahBrifingi_Duruslar",
            orders_view=dto.orders_view or "vw_SabahBrifingi_Siparisler",
        )
    elif dto.erp_type == "MIKRO":
        return MikroErpAdapter(
            connection_string=dto.connection_string or "",
            production_view=dto.production_view or "vw_Mikro_SabahBrifingi_Uretim",
            downtime_view=dto.downtime_view or "vw_Mikro_SabahBrifingi_Duruslar",
            orders_view=dto.orders_view or "vw_Mikro_SabahBrifingi_Siparisler",
        )
    elif dto.erp_type == "NETSIS":
        return NetsisErpAdapter(
            connection_string=dto.connection_string or "",
            production_view=dto.production_view or "vw_Netsis_SabahBrifingi_Uretim",
            downtime_view=dto.downtime_view or "vw_Netsis_SabahBrifingi_Duruslar",
            orders_view=dto.orders_view or "vw_Netsis_SabahBrifingi_Siparisler",
        )
    elif dto.erp_type == "GENERIC_SQL":
        return GenericSqlAdapter(
            connection_string=dto.connection_string or "",
            production_view=dto.production_view or "vw_SabahBrifingi_Uretim",
            downtime_view=dto.downtime_view or "vw_SabahBrifingi_Duruslar",
            orders_view=dto.orders_view or "vw_SabahBrifingi_Siparisler",
        )
    else:
        raise HTTPException(status_code=400, detail=f"Desteklenmeyen ERP türü: {dto.erp_type}")


@router.post("/test-connection")
def test_erp_connection(
    dto: ErpConnectionDto,
    current_user: AuthenticatedUser = Depends(require_roles(["ADMIN", "MANAGER"]))
):
    """ERP veritabanı bağlantısını ve salt okunur erişimi test eder."""
    try:
        adapter = get_adapter(dto)
        res = adapter.test_connection()
        return res
    except Exception as e:
        return {"success": False, "message": mask_connection_string(str(e)), "code": 500}


@router.post("/inspect")
def inspect_erp_views(
    dto: ErpConnectionDto,
    current_user: AuthenticatedUser = Depends(require_roles(["ADMIN", "MANAGER"]))
):
    """ERP'deki Sabah Brifingi SQL görünümlerinin varlığını ve şemasını kontrol eder."""
    try:
        adapter = get_adapter(dto)
        return adapter.inspect()
    except Exception as e:
        return {"all_views_ready": False, "error": mask_connection_string(str(e))}


@router.post("/sync")
def sync_erp_data(
    dto: ErpSyncDto,
    current_user: AuthenticatedUser = Depends(require_roles(["ADMIN", "MANAGER"])),
    db: Session = Depends(get_db)
):
    """Belirtilen günün verilerini ERP'den manuel olarak çekip yerel veritabanına aktarır."""
    try:
        d = date.fromisoformat(dto.target_date)
    except ValueError:
        raise HTTPException(status_code=400, detail="Geçersiz tarih formatı (YYYY-MM-DD bekleniyor).")

    # Mevcut scheduler üzerindeki ayarı geçici olarak güncelle
    automation_scheduler.config.erp_type = dto.erp_type
    automation_scheduler.config.erp_connection_string = dto.connection_string or ""

    result = automation_scheduler.sync_erp_data_for_date(db, d)
    return result
