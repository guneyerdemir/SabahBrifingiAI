from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field

class KpiItemDto(BaseModel):
    metric_key: str
    metric_name: str
    category: str
    metric_value: Optional[float]
    target_value: Optional[float] = None
    deviation_value: Optional[float] = None
    unit: str = "%"
    formula_repr: Optional[str] = None
    data_adequacy: str = "FULL" # FULL, PARTIAL, INSUFFICIENT

class MachinePerformanceDto(BaseModel):
    machine_code: str
    planned_qty: Optional[float] = None
    actual_qty: Optional[float] = None
    attainment_pct: Optional[float] = None
    scrap_qty: Optional[float] = None
    scrap_pct: Optional[float] = None
    downtime_min: float = 0.0
    status: str = "NORMAL" # NORMAL, WARNING, CRITICAL

class ShiftPerformanceDto(BaseModel):
    shift: str
    planned_qty: Optional[float] = None
    actual_qty: Optional[float] = None
    attainment_pct: Optional[float] = None
    scrap_qty: Optional[float] = None
    scrap_pct: Optional[float] = None

class DowntimeCauseDto(BaseModel):
    reason: str
    category: str
    total_duration_min: float
    percentage_of_total: float
    frequency: int
