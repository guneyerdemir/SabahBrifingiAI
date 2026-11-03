from typing import Dict, List, Optional, Any
from datetime import date, datetime
from pydantic import BaseModel, Field

class ColumnMappingRequest(BaseModel):
    file_type: str = Field(..., description="PRODUCTION, DOWNTIME, ORDER veya COMBINED")
    mappings: Dict[str, str] = Field(..., description="Kaynak Excel sütunu -> Standart model alanı")

class PreviewRow(BaseModel):
    row_number: int
    data: Dict[str, Any]
    is_valid: bool = True
    errors: List[str] = []

class FileInspectResponse(BaseModel):
    file_name: str
    file_size_bytes: int
    detected_type: str
    detected_sheets: List[str] = []
    columns_found: List[str]
    suggested_mappings: Dict[str, str]
    total_preview_rows: int
    preview_data: List[Dict[str, Any]]

class ImportSummary(BaseModel):
    batch_id: str
    file_name: str
    dataset_type: str
    total_rows: int
    valid_rows: int
    error_rows: int
    errors_sample: List[Dict[str, Any]] = []
    period_start: Optional[date] = None
    period_end: Optional[date] = None
    status: str
    message: str
