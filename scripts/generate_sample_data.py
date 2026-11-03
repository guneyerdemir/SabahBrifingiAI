import os
import csv
from datetime import date, timedelta
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
SAMPLE_DIR = BASE_DIR / "data" / "sample"
SAMPLE_DIR.mkdir(parents=True, exist_ok=True)

def generate_sample_data():
    today = date.today()
    yesterday = today - timedelta(days=1)
    d_str = str(yesterday)
    
    # 1. Üretim Kayıtları (Excel & CSV için liste)
    # Plastik Enjeksiyon & CNC Talaşlı İmalat Senaryosu
    production_rows = [
        # Tarih, Vardiya, Hat, Makine, Ürün Kodu, Ürün Adı, Planlanan, Gerçekleşen, Sağlam, Fire, Planlanan Süre (dk), Gerçek Çalışma (dk)
        [d_str, "Vardiya 1", "Enjeksiyon Hattı", "ENJ-01", "PL-101", "Otomotiv Kablo Klipsi", 2500, 2400, 2350, 50, 480, 460],
        [d_str, "Vardiya 1", "Enjeksiyon Hattı", "ENJ-02", "PL-205", "Elektrik Sigorta Kutusu Gövde", 1800, 1450, 1370, 80, 480, 390],
        [d_str, "Vardiya 1", "CNC Bölümü", "CNC-01", "TL-401", "Hidrolik Valf Gövdesi", 600, 580, 575, 5, 480, 470],
        [d_str, "Vardiya 1", "CNC Bölümü", "CNC-02", "TL-402", "Pirinç Rekor Bağlantı", 1200, 1150, 1120, 30, 480, 450],
        [d_str, "Vardiya 1", "Pres Hattı", "PRS-01", "MT-801", "Metal Braket L-Tipi", 3500, 3100, 3020, 80, 480, 420],
        
        [d_str, "Vardiya 2", "Enjeksiyon Hattı", "ENJ-01", "PL-101", "Otomotiv Kablo Klipsi", 2500, 2480, 2430, 50, 480, 475],
        [d_str, "Vardiya 2", "Enjeksiyon Hattı", "ENJ-02", "PL-205", "Elektrik Sigorta Kutusu Gövde", 1800, 1300, 1180, 120, 480, 360],
        [d_str, "Vardiya 2", "CNC Bölümü", "CNC-01", "TL-401", "Hidrolik Valf Gövdesi", 600, 520, 510, 10, 480, 430],
        [d_str, "Vardiya 2", "CNC Bölümü", "CNC-02", "TL-402", "Pirinç Rekor Bağlantı", 1200, 1190, 1170, 20, 480, 470],
        [d_str, "Vardiya 2", "Pres Hattı", "PRS-01", "MT-801", "Metal Braket L-Tipi", 3500, 2800, 2690, 110, 480, 390],
    ]
    
    # 2. Duruş Kayıtları
    downtime_rows = [
        # Tarih, Vardiya, Makine, Kategori, Duruş Nedeni, Süre (dk)
        [d_str, "Vardiya 1", "ENJ-02", "UNPLANNED", "Kalıp Sıcaklık Kontrol Cihazı Arızası", 65],
        [d_str, "Vardiya 1", "ENJ-02", "UNPLANNED", "Hammadde Tıkanması / Dozaj Hatası", 25],
        [d_str, "Vardiya 1", "PRS-01", "SETUP", "Kalıp Değişimi ve Ayar", 60],
        [d_str, "Vardiya 2", "ENJ-02", "UNPLANNED", "Rezistans Yanması", 85],
        [d_str, "Vardiya 2", "ENJ-02", "UNPLANNED", "Hammadde Tıkanması / Dozaj Hatası", 35],
        [d_str, "Vardiya 2", "PRS-01", "UNPLANNED", "Sürücü Besleme Sensörü Hatası", 45],
        [d_str, "Vardiya 2", "CNC-01", "BREAK", "Planlı Bakım ve Yağlama", 30],
    ]
    
    # 3. Sipariş Kayıtları
    order_rows = [
        # Sipariş No, Müşteri Adı, Ürün Kodu, Sipariş Miktarı, Sevk Edilen, Termin Tarihi, Durum
        ["SIP-2026-081", "Borusan Otomotiv Yan Sanayi", "PL-101", 5000, 4880, str(yesterday - timedelta(days=1)), "PENDING"], # 1 gün gecikmiş!
        ["SIP-2026-082", "Schneider Elektrik San.", "PL-205", 3500, 1500, str(yesterday), "PENDING"], # Dün teslim edilmeliydi!
        ["SIP-2026-083", "Festool Makine A.Ş.", "TL-401", 1200, 1200, str(yesterday), "DELIVERED"], # Gününde teslim edildi
        ["SIP-2026-084", "ECA Pres Valf Grubu", "TL-402", 2400, 2350, str(today), "PENDING"], # Bugün termin
        ["SIP-2026-085", "Tofaş Türk Otomobil Fab.", "MT-801", 7000, 5500, str(today + timedelta(days=1)), "PENDING"], # Yarın termin
    ]

    # CSV Olarak Kaydet (Duruş ve Sipariş)
    downtime_file = SAMPLE_DIR / "ornek_durus_verisi.csv"
    with open(downtime_file, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f, delimiter=";")
        writer.writerow(["Tarih", "Vardiya", "Makine", "Kategori", "Duruş Nedeni", "Duruş Süresi (dk)"])
        writer.writerows(downtime_rows)
    print(f"Oluşturuldu: {downtime_file}")

    order_file = SAMPLE_DIR / "ornek_siparis_verisi.csv"
    with open(order_file, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f, delimiter=";")
        writer.writerow(["Sipariş No", "Müşteri Adı", "Ürün Kodu", "Sipariş Miktarı", "Sevk Edilen", "Termin Tarihi", "Durum"])
        writer.writerows(order_rows)
    print(f"Oluşturuldu: {order_file}")

    # CSV Olarak Üretim Kaydet
    prod_csv_file = SAMPLE_DIR / "ornek_uretim_verisi.csv"
    with open(prod_csv_file, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f, delimiter=";")
        writer.writerow(["Tarih", "Vardiya", "Hat", "Makine", "Ürün Kodu", "Ürün Adı", "Planlanan Adet", "Gerçekleşen Adet", "Sağlam Adet", "Fire Adedi", "Planlanan Süre (dk)", "Gerçek Çalışma (dk)"])
        writer.writerows(production_rows)
    print(f"Oluşturuldu: {prod_csv_file}")

    # Excel (.xlsx) Üretim Kaydı da oluşturulabilir
    try:
        import openpyxl
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Günlük Üretim"
        ws.append(["Tarih", "Vardiya", "Hat", "Makine", "Ürün Kodu", "Ürün Adı", "Planlanan Adet", "Gerçekleşen Adet", "Sağlam Adet", "Fire Adedi", "Planlanan Süre (dk)", "Gerçek Çalışma (dk)"])
        for row in production_rows:
            ws.append(row)
        excel_file = SAMPLE_DIR / "ornek_uretim_verisi.xlsx"
        wb.save(excel_file)
        print(f"Oluşturuldu: {excel_file}")
    except Exception as e:
        print(f"Excel dosyası oluşturulamadı (openpyxl henüz kurulmamış olabilir): {e}")

if __name__ == "__main__":
    generate_sample_data()
