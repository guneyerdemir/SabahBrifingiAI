import pytest
import csv
from pathlib import Path
from backend.app.adapters.excel_adapter import ExcelAdapter, parse_date_value, parse_float_value, normalize_text_key
from backend.app.core.security import sanitize_formula_injection

def test_formula_injection_sanitization():
    # Excel formül enjeksiyonu önleme
    assert sanitize_formula_injection("=cmd|' /C calc'!A0") == "'=cmd|' /C calc'!A0"
    assert sanitize_formula_injection("+123") == "'+123"
    assert sanitize_formula_injection("-50") == "'-50"
    assert sanitize_formula_injection("@SUM(A1:A5)") == "'@SUM(A1:A5)"
    assert sanitize_formula_injection("Normal Metin") == "Normal Metin"
    assert sanitize_formula_injection(123.45) == 123.45

def test_parse_float_value():
    assert parse_float_value(120) == 120.0
    assert parse_float_value("120") == 120.0
    assert parse_float_value("1.250,50") == 1250.50
    assert parse_float_value("1250,50 Adet") == 1250.50
    assert parse_float_value("  ") is None
    assert parse_float_value("hatali_sayi") is None

def test_parse_date_value():
    d1 = parse_date_value("2026-10-02")
    assert d1.year == 2026 and d1.month == 10 and d1.day == 2
    d2 = parse_date_value("02.10.2026")
    assert d2.year == 2026 and d2.month == 10 and d2.day == 2
    d3 = parse_date_value("02/10/2026")
    assert d3.year == 2026 and d3.month == 10 and d3.day == 2
    assert parse_date_value("gecersiz_tarih") is None
    assert parse_date_value("") is None

def test_csv_adapter_inspect_and_extract(tmp_path):
    # Geçici bir CSV dosyası oluştur
    csv_file = tmp_path / "test_uretim.csv"
    with open(csv_file, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f, delimiter=";")
        writer.writerow(["Tarih", "Makine", "Planlanan Adet", "Gerçekleşen Adet", "Fire Adedi"])
        writer.writerow(["2026-10-02", "ENJ-01", "2000", "1850", "30"])
        writer.writerow(["2026-10-02", "ENJ-02", "1500", "1200", "80"])
        writer.writerow(["2026-10-02", "ENJ-03", "1000", "gecersiz", "10"]) # Hatalı satır
        writer.writerow(["2026-10-02", "ENJ-04", "1000", "-500", "10"])     # Negatif değer hatası
        
    adapter = ExcelAdapter(str(csv_file))
    inspect_res = adapter.inspect()
    assert inspect_res["detected_type"] == "PRODUCTION"
    assert "Tarih" in inspect_res["suggested_mappings"]
    assert "Makine" in inspect_res["suggested_mappings"]
    
    extracted = adapter.extract_and_normalize(inspect_res["suggested_mappings"])
    assert extracted["total_rows"] == 4
    assert extracted["valid_rows"] == 2
    assert extracted["error_rows"] == 2
    assert len(extracted["records"]) == 2
    assert extracted["records"][0]["machine_code"] == "ENJ-01"
    assert extracted["records"][0]["planned_qty"] == 2000.0
    assert extracted["records"][0]["good_qty"] == 1820.0 # 1850 - 30 otomatik hesaplandı
