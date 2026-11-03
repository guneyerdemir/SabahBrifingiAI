"""
Sabah Brifingi AI — Çalışma Takvimi ve Vardiya Yöneticisi
Fabrika çalışma günleri, vardiya saatleri ve resmi tatil hesaplamaları.
"""
from datetime import date, datetime, timedelta
from typing import List, Dict, Any, Optional
from pydantic import BaseModel


class ShiftDefinition(BaseModel):
    id: int
    name: str
    start_time: str  # "08:00"
    end_time: str    # "16:00"
    is_night_shift: bool = False


class CalendarSettings(BaseModel):
    work_saturday: bool = True
    work_sunday: bool = False
    shifts: List[ShiftDefinition] = [
        ShiftDefinition(id=1, name="1. Vardiya (Gündüz)", start_time="08:00", end_time="16:00", is_night_shift=False),
        ShiftDefinition(id=2, name="2. Vardiya (Akşam)", start_time="16:00", end_time="00:00", is_night_shift=False),
        ShiftDefinition(id=3, name="3. Vardiya (Gece)", start_time="00:00", end_time="08:00", is_night_shift=True),
    ]
    # Yıl bağımsız sabit resmi tatiller (MM-DD formatında)
    fixed_holidays: List[str] = [
        "01-01",  # Yılbaşı
        "04-23",  # Ulusal Egemenlik ve Çocuk Bayramı
        "05-01",  # Emek ve Dayanışma Günü
        "05-19",  # Atatürk'ü Anma, Gençlik ve Spor Bayramı
        "07-15",  # Demokrasi ve Milli Birlik Günü
        "08-30",  # Zafer Bayramı
        "10-29",  # Cumhuriyet Bayramı
    ]
    # Yıla özel tatiller veya dini bayramlar (YYYY-MM-DD formatında)
    custom_holidays: List[str] = []


class CalendarManager:
    """
    Çalışma takvimi, iş günleri ve vardiya hesaplayıcısı.
    """
    def __init__(self, settings: Optional[CalendarSettings] = None):
        self.settings = settings or CalendarSettings()

    def is_holiday(self, check_date: date) -> bool:
        """Belirtilen gün resmi tatil mi kontrol eder."""
        mm_dd = check_date.strftime("%m-%d")
        yyyy_mm_dd = check_date.strftime("%Y-%m-%d")
        
        if mm_dd in self.settings.fixed_holidays:
            return True
        if yyyy_mm_dd in self.settings.custom_holidays:
            return True
        return False

    def is_working_day(self, check_date: date) -> bool:
        """Belirtilen gün fabrikanın çalışma günü müdür?"""
        weekday = check_date.weekday()  # Pazartesi: 0, Pazar: 6
        
        # Pazar günü kontrolü
        if weekday == 6 and not self.settings.work_sunday:
            return False
        
        # Cumartesi günü kontrolü
        if weekday == 5 and not self.settings.work_saturday:
            return False
            
        # Resmi tatil kontrolü
        if self.is_holiday(check_date):
            return False
            
        return True

    def get_previous_working_day(self, reference_date: date) -> date:
        """
        Sabah brifinginin hedef alacağı bir önceki çalışma gününü döner.
        Örn: Pazartesi sabahı brifinginde, eğer Cumartesi çalışılıyorsa Cumartesi,
        çalışılmıyorsa Cuma gününü tespit eder.
        """
        candidate = reference_date - timedelta(days=1)
        # En fazla 14 gün geriye git (uzun bayram tatilleri için koruma)
        for _ in range(14):
            if self.is_working_day(candidate):
                return candidate
            candidate -= timedelta(days=1)
        return reference_date - timedelta(days=1)

    def get_shifts(self) -> List[ShiftDefinition]:
        """Tanımlı vardiyaları döner."""
        return self.settings.shifts


# Varsayılan global takvim yöneticisi örneği
calendar_manager = CalendarManager()
