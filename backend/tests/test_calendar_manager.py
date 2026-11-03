import pytest
from datetime import date
from backend.app.analytics.calendar_manager import (
    CalendarManager,
    CalendarSettings,
    ShiftDefinition,
)

def test_calendar_working_days():
    # 2026-10-05 Pazartesi (Monday)
    # 2026-10-09 Cuma (Friday)
    # 2026-10-10 Cumartesi (Saturday)
    # 2026-10-11 Pazar (Sunday)
    settings = CalendarSettings(work_saturday=True, work_sunday=False)
    manager = CalendarManager(settings)

    monday = date(2026, 10, 5)
    friday = date(2026, 10, 9)
    saturday = date(2026, 10, 10)
    sunday = date(2026, 10, 11)

    assert manager.is_working_day(monday) is True
    assert manager.is_working_day(friday) is True
    assert manager.is_working_day(saturday) is True
    assert manager.is_working_day(sunday) is False

    # Cumartesi tatil yapıldığında
    settings_no_sat = CalendarSettings(work_saturday=False, work_sunday=False)
    manager_no_sat = CalendarManager(settings_no_sat)
    assert manager_no_sat.is_working_day(saturday) is False


def test_calendar_holidays():
    settings = CalendarSettings(
        fixed_holidays=["10-29", "01-01"],
        custom_holidays=["2026-03-20"]
    )
    manager = CalendarManager(settings)

    # 29 Ekim Cumhuriyet Bayramı
    cumhuriyet_bayrami = date(2026, 10, 29)
    assert manager.is_holiday(cumhuriyet_bayrami) is True
    assert manager.is_working_day(cumhuriyet_bayrami) is False

    # Özel tatil
    custom_day = date(2026, 3, 20)
    assert manager.is_holiday(custom_day) is True
    assert manager.is_working_day(custom_day) is False

    # Normal iş günü
    normal_day = date(2026, 10, 28)
    assert manager.is_holiday(normal_day) is False


def test_previous_working_day_calculation():
    # Cumartesi çalışılan senaryo: Pazartesi sabahı brifingi Cumartesiyi hedef alır
    mgr_sat = CalendarManager(CalendarSettings(work_saturday=True, work_sunday=False))
    monday = date(2026, 10, 5)
    prev = mgr_sat.get_previous_working_day(monday)
    assert prev == date(2026, 10, 3)  # Cumartesi

    # Cumartesi kapalı fabrika: Pazartesi sabahı brifingi Cuma gününü hedef alır
    mgr_no_sat = CalendarManager(CalendarSettings(work_saturday=False, work_sunday=False))
    prev_no_sat = mgr_no_sat.get_previous_working_day(monday)
    assert prev_no_sat == date(2026, 10, 2)  # Cuma


def test_shift_definitions():
    manager = CalendarManager()
    shifts = manager.get_shifts()
    assert len(shifts) >= 3
    assert shifts[0].id == 1
    assert "08:00" in shifts[0].start_time
