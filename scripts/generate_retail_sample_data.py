"""
SabahBrifingiAI Retail Edition — Sentetik Test Veri Üreticisi
3 Şube, 10 Kategori, 100 Gerçekçi Şarküteri Ürünü, Partiler, Tartılı Satışlar,
Doğrudan Fire ve Kesim Kayıtlarını oluşturur.
Çıktılar:
- data/sample/retail/gunluk_satislar_kadikoy.xlsx
- data/sample/retail/gunluk_satislar_besiktas.csv
- data/sample/retail/gunluk_satislar_bakirkoy.xlsx
- data/sample/retail/gunluk_fire_kayitlari.xlsx
- data/sample/retail/mal_kabul_irsaliyeleri.xlsx
"""

import sys
import os
import random
from pathlib import Path
from decimal import Decimal
from datetime import date, datetime, timedelta
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

SAMPLE_DIR = ROOT / "data" / "sample" / "retail"
SAMPLE_DIR.mkdir(parents=True, exist_ok=True)

# 10 Şarküteri Kategorisi ve Ürünleri
CATEGORIES = {
    "PEYNIR_SERT": "Sert ve Eski Peynirler",
    "PEYNIR_BEYAZ": "Beyaz Peynirler ve Tulumlar",
    "PEYNIR_TAZE": "Taze ve Yöresel Peynirler",
    "ET_SUCUK": "Sucuk Çeşitleri",
    "ET_PASTIRMA": "Pastırma ve Füme Etler",
    "ET_SALAM_SOSIS": "Salam ve Sosisler",
    "ZEYTIN_SIYAH": "Siyah Zeytinler",
    "ZEYTIN_YESIL": "Yeşil Zeytinler ve Dolgular",
    "TEREYAG_KAHVALTI": "Tereyağı ve Kaymaklar",
    "MEZE_PAKETLI": "Soslar, Mezeler ve Gurme Lezzetler"
}

# 100 Ürün Taslağı
PRODUCTS_DATA = [
    # Sert Peynirler
    ("PEYNIR_SERT", "869001001", "P-KASAR-01", "Trakya Eski Kaşar", "KG", True, 90, "200.00", "380.00"),
    ("PEYNIR_SERT", "869001002", "P-KASAR-02", "Kars Gravyeri", "KG", True, 120, "350.00", "650.00"),
    ("PEYNIR_SERT", "869001003", "P-KASAR-03", "İsli Çerkes Peyniri", "KG", True, 60, "220.00", "420.00"),
    ("PEYNIR_SERT", "869001004", "P-KASAR-04", "Divle Obruk Peyniri", "KG", True, 90, "380.00", "720.00"),
    ("PEYNIR_SERT", "869001005", "P-KASAR-05", "Mihaliç Kelle Peyniri", "KG", True, 90, "240.00", "450.00"),
    ("PEYNIR_SERT", "869001006", "P-KASAR-06", "Bergama Tulum Peyniri", "KG", True, 75, "250.00", "480.00"),
    ("PEYNIR_SERT", "869001007", "P-KASAR-07", "Ermenek Tulum Peyniri", "KG", True, 60, "230.00", "440.00"),
    ("PEYNIR_SERT", "869001008", "P-KASAR-08", "Parmesan İtalyan Grana", "KG", True, 180, "600.00", "1100.00"),
    ("PEYNIR_SERT", "869001009", "P-KASAR-09", "Gouda İthal Peynir", "KG", True, 90, "320.00", "590.00"),
    ("PEYNIR_SERT", "869001010", "P-KASAR-10", "Cheddar Kırmızı Peynir", "KG", True, 90, "310.00", "580.00"),

    # Beyaz Peynirler ve Tulumlar
    ("PEYNIR_BEYAZ", "869002001", "P-EZINE-01", "Ezine Tam Yağlı Koyun Peyniri", "KG", True, 60, "260.00", "480.00"),
    ("PEYNIR_BEYAZ", "869002002", "P-EZINE-02", "Ezine Keçi Peyniri", "KG", True, 60, "280.00", "520.00"),
    ("PEYNIR_BEYAZ", "869002003", "P-EZINE-03", "Ezine Klasik İnek Peyniri", "KG", True, 60, "210.00", "390.00"),
    ("PEYNIR_BEYAZ", "869002004", "P-TULUM-01", "Erzincan Şavak Tulum Peyniri", "KG", True, 90, "270.00", "490.00"),
    ("PEYNIR_BEYAZ", "869002005", "P-TULUM-02", "İzmir Teneke Tulum Peyniri", "KG", True, 75, "240.00", "440.00"),
    ("PEYNIR_BEYAZ", "869002006", "P-BEYAZ-01", "Edirne Sert Beyaz Peynir", "KG", True, 60, "230.00", "420.00"),
    ("PEYNIR_BEYAZ", "869002007", "P-BEYAZ-02", "Kandıra Manda Peyniri", "KG", True, 45, "320.00", "590.00"),
    ("PEYNIR_BEYAZ", "869002008", "P-BEYAZ-03", "Kırklareli Koyun Peyniri", "KG", True, 60, "270.00", "490.00"),
    ("PEYNIR_BEYAZ", "869002009", "P-BEYAZ-04", "Az Tuzlu Köy Peyniri", "KG", True, 30, "170.00", "320.00"),
    ("PEYNIR_BEYAZ", "869002010", "P-BEYAZ-05", "Hellim Kızartmalık Peynir", "PAKET", False, 90, "85.00", "150.00"),

    # Taze ve Yöresel Peynirler
    ("PEYNIR_TAZE", "869003001", "P-CECIL-01", "Erzurum Yağlı Çeçil Peyniri", "KG", True, 45, "190.00", "360.00"),
    ("PEYNIR_TAZE", "869003002", "P-DIL-01", "Taze Dil Peyniri", "KG", True, 30, "210.00", "380.00"),
    ("PEYNIR_TAZE", "869003003", "P-ORGULU-01", "Diyarbakır Örgü Peyniri", "KG", True, 60, "220.00", "390.00"),
    ("PEYNIR_TAZE", "869003004", "P-KOLOT-01", "Trabzon Kolot Peyniri (Kuymak)", "KG", True, 45, "195.00", "350.00"),
    ("PEYNIR_TAZE", "869003005", "P-LOR-01", "Tatlı Ayvalık Sepet Loru", "KG", True, 15, "80.00", "150.00"),
    ("PEYNIR_TAZE", "869003006", "P-KASAR-TAZE", "Taze Trakya Kaşar Peyniri", "KG", True, 45, "180.00", "330.00"),
    ("PEYNIR_TAZE", "869003007", "P-MOZZARELLA", "Taze Manda Mozzarella", "PAKET", False, 15, "95.00", "175.00"),
    ("PEYNIR_TAZE", "869003008", "P-BURRATA", "Gurme Burrata 150g", "PAKET", False, 12, "110.00", "210.00"),
    ("PEYNIR_TAZE", "869003009", "P-MASKA-01", "Mascarpone İtalyan Peyniri", "PAKET", False, 30, "120.00", "220.00"),
    ("PEYNIR_TAZE", "869003010", "P-LABNE-01", "Süzme Şarküteri Labnesi", "KG", True, 20, "90.00", "170.00"),

    # Sucuk Çeşitleri
    ("ET_SUCUK", "869004001", "E-SUCUK-01", "Afyon Geleneksel Kangal Sucuk", "KG", True, 60, "420.00", "750.00"),
    ("ET_SUCUK", "869004002", "E-SUCUK-02", "Kayseri Acılı Parmak Sucuk", "KG", True, 60, "440.00", "790.00"),
    ("ET_SUCUK", "869004003", "E-SUCUK-03", "Kayseri Çemenli Evlik Sucuk", "KG", True, 75, "460.00", "820.00"),
    ("ET_SUCUK", "869004004", "E-SUCUK-04", "Bolu Dağı Sarımsaklı Sucuk", "KG", True, 60, "410.00", "730.00"),
    ("ET_SUCUK", "869004005", "E-SUCUK-05", "Deve Sucuğu Ege Özel", "KG", True, 90, "520.00", "950.00"),
    ("ET_SUCUK", "869004006", "E-SUCUK-06", "Dana Baton Kasap Sucuk", "KG", True, 45, "380.00", "680.00"),
    ("ET_SUCUK", "869004007", "E-SUCUK-07", "Kuzu Sucuk Özel Baharatlı", "KG", True, 45, "490.00", "890.00"),
    ("ET_SUCUK", "869004008", "E-SUCUK-08", "Vakumlu Dilimli Sucuk 200g", "PAKET", False, 60, "110.00", "195.00"),
    ("ET_SUCUK", "869004009", "E-SUCUK-09", "Kokteyl Mini Sucuk", "KG", True, 45, "390.00", "690.00"),
    ("ET_SUCUK", "869004010", "E-SUCUK-10", "Trakya Fermente Mangallık Sucuk", "KG", True, 60, "430.00", "760.00"),

    # Pastırma ve Füme Etler
    ("ET_PASTIRMA", "869005001", "E-PAST-01", "Kayseri Antrikot Pastırma", "KG", True, 90, "850.00", "1550.00"),
    ("ET_PASTIRMA", "869005002", "E-PAST-02", "Kayseri Kontrfile Pastırma", "KG", True, 90, "780.00", "1390.00"),
    ("ET_PASTIRMA", "869005003", "E-PAST-03", "Çemensiz Antrikot Pastırma", "KG", True, 60, "890.00", "1650.00"),
    ("ET_PASTIRMA", "869005004", "E-PAST-04", "Kastamonu Tabak Pastırma", "KG", True, 75, "820.00", "1480.00"),
    ("ET_PASTIRMA", "869005005", "E-FUME-01", "Dana Antrikot Füme", "KG", True, 45, "650.00", "1180.00"),
    ("ET_PASTIRMA", "869005006", "E-FUME-02", "Kuru Et Boşnak Usulü", "KG", True, 90, "920.00", "1750.00"),
    ("ET_PASTIRMA", "869005007", "E-FUME-03", "Dana Nuar Füme", "KG", True, 45, "580.00", "1050.00"),
    ("ET_PASTIRMA", "869005008", "E-FUME-04", "Hindi Göğüs Füme", "KG", True, 30, "290.00", "520.00"),
    ("ET_PASTIRMA", "869005009", "E-FUME-05", "Bresaola İtalyan Kuru Et", "KG", True, 90, "1100.00", "2100.00"),
    ("ET_PASTIRMA", "869005010", "E-KAVURMA-01", "Rize Blok Dana Kavurma", "KG", True, 90, "590.00", "1050.00"),

    # Salam ve Sosisler
    ("ET_SALAM_SOSIS", "869006001", "E-SALAM-01", "Macar Salam Dana Blok", "KG", True, 45, "340.00", "620.00"),
    ("ET_SALAM_SOSIS", "869006002", "E-SALAM-02", "Fıstıklı Macar Salam", "KG", True, 45, "370.00", "670.00"),
    ("ET_SALAM_SOSIS", "869006003", "E-SALAM-03", "Karabiberli Dana Salam", "KG", True, 45, "350.00", "640.00"),
    ("ET_SALAM_SOSIS", "869006004", "E-SOSIS-01", "Dana Frankfurter Sosis", "KG", True, 30, "310.00", "560.00"),
    ("ET_SALAM_SOSIS", "869006005", "E-SOSIS-02", "Dana Bratwurst Izgara Sosis", "KG", True, 30, "330.00", "590.00"),
    ("ET_SALAM_SOSIS", "869006006", "E-SOSIS-03", "Dana Kasap Kangal Sosis", "KG", True, 30, "290.00", "520.00"),
    ("ET_SALAM_SOSIS", "869006007", "E-SOSIS-04", "Peynir Dolgulu Sosis", "KG", True, 30, "340.00", "610.00"),
    ("ET_SALAM_SOSIS", "869006008", "E-SALAM-DILIM", "Dilimli Hindi Salam 150g", "PAKET", False, 30, "45.00", "85.00"),
    ("ET_SALAM_SOSIS", "869006009", "E-SOSIS-KOKTEYL", "Kokteyl Dana Sosis 500g", "PAKET", False, 30, "150.00", "270.00"),
    ("ET_SALAM_SOSIS", "869006010", "E-JAMBON-01", "Dana Jambon Pişmiş", "KG", True, 30, "380.00", "680.00"),

    # Siyah Zeytinler
    ("ZEYTIN_SIYAH", "869007001", "Z-GEMLIK-01", "Gemlik Yağlı Sele Siyah Zeytin (S)", "KG", True, 180, "140.00", "270.00"),
    ("ZEYTIN_SIYAH", "869007002", "Z-GEMLIK-02", "Gemlik Mega Duble Siyah Zeytin (M)", "KG", True, 180, "160.00", "310.00"),
    ("ZEYTIN_SIYAH", "869007003", "Z-GEMLIK-03", "Gemlik Az Tuzlu Kuru Sele", "KG", True, 120, "180.00", "340.00"),
    ("ZEYTIN_SIYAH", "869007004", "Z-EDREMIT-01", "Edremit Yuvarlama Siyah Zeytin", "KG", True, 150, "130.00", "250.00"),
    ("ZEYTIN_SIYAH", "869007005", "Z-SIYAH-CIZIK", "Akhisar Çizik Siyah Zeytin", "KG", True, 150, "125.00", "240.00"),
    ("ZEYTIN_SIYAH", "869007006", "Z-KIRMA-SIYAH", "Ayvalık Taş Kırma Siyah Zeytin", "KG", True, 120, "135.00", "260.00"),
    ("ZEYTIN_SIYAH", "869007007", "Z-KALAMATA-01", "Kalamata Jumbo Siyah Zeytin", "KG", True, 180, "190.00", "360.00"),
    ("ZEYTIN_SIYAH", "869007008", "Z-SIYAH-DILIM", "Pizza Tipi Çekirdeksiz Dilimli", "KG", True, 90, "110.00", "210.00"),
    ("ZEYTIN_SIYAH", "869007009", "Z-SIYAH-EZME", "Baharatlı Siyah Zeytin Ezmesi", "KG", True, 60, "95.00", "180.00"),
    ("ZEYTIN_SIYAH", "869007010", "Z-SIYAH-KAVANOZ", "Kavanoz Sele Zeytin 800g", "ADET", False, 180, "160.00", "295.00"),

    # Yeşil Zeytinler
    ("ZEYTIN_YESIL", "869008001", "Z-YESIL-KIRMA", "Hatay Halhalı Taş Kırma Yeşil", "KG", True, 120, "150.00", "280.00"),
    ("ZEYTIN_YESIL", "869008002", "Z-YESIL-CIZIK", "Edremit Çizik Yeşil Zeytin", "KG", True, 150, "135.00", "260.00"),
    ("ZEYTIN_YESIL", "869008003", "Z-YESIL-BIBER", "Kırmızı Biber Dolgulu Yeşil", "KG", True, 120, "165.00", "310.00"),
    ("ZEYTIN_YESIL", "869008004", "Z-YESIL-BADEM", "Kavrulmuş Badem Dolgulu Yeşil", "KG", True, 90, "220.00", "420.00"),
    ("ZEYTIN_YESIL", "869008005", "Z-YESIL-SARIMSAK", "Sarımsak Dolgulu Ege Yeşili", "KG", True, 90, "175.00", "330.00"),
    ("ZEYTIN_YESIL", "869008006", "Z-YESIL-IZGARA", "Ege Otlu Izgara Yeşil Zeytin", "KG", True, 90, "185.00", "350.00"),
    ("ZEYTIN_YESIL", "869008007", "Z-YESIL-DOMAT", "Akhisar Domat Kırma Zeytin", "KG", True, 120, "145.00", "275.00"),
    ("ZEYTIN_YESIL", "869008008", "Z-YESIL-CEKIRDEK", "Kokteyl Çekirdeksiz Yeşil", "KG", True, 120, "130.00", "250.00"),
    ("ZEYTIN_YESIL", "869008009", "Z-YESIL-EZME", "Kekikli Yeşil Zeytin Ezmesi", "KG", True, 60, "105.00", "195.00"),
    ("ZEYTIN_YESIL", "869008010", "Z-YESIL-KAVANOZ", "Kavanoz Çizik Yeşil Zeytin 900g", "ADET", False, 180, "155.00", "285.00"),

    # Tereyağı ve Kaymak
    ("TEREYAG_KAHVALTI", "869009001", "T-TRABZON-01", "Trabzon Yayık Köy Tereyağı", "KG", True, 60, "290.00", "520.00"),
    ("TEREYAG_KAHVALTI", "869009002", "T-TRABZON-02", "Trabzon Tuzsuz Vakfıkebir Yağı", "KG", True, 60, "280.00", "500.00"),
    ("TEREYAG_KAHVALTI", "869009003", "T-MANDA-YAG", "Kandıra Manda Tereyağı", "KG", True, 45, "380.00", "690.00"),
    ("TEREYAG_KAHVALTI", "869009004", "T-KAYMAK-01", "Afyon Manda Kaymağı 200g", "PAKET", False, 7, "90.00", "170.00"),
    ("TEREYAG_KAHVALTI", "869009005", "T-BAL-01", "Karakovan Süzme Çiçek Balı", "KG", True, 360, "320.00", "620.00"),
    ("TEREYAG_KAHVALTI", "869009006", "T-BAL-PETEK", "Kars Kağızman Petek Balı", "KG", True, 360, "360.00", "690.00"),
    ("TEREYAG_KAHVALTI", "869009007", "T-TAHIN-01", "Antalya Çifte Kavrulmuş Tahin", "KG", True, 180, "140.00", "270.00"),
    ("TEREYAG_KAHVALTI", "869009008", "T-PEKMEZ-01", "Zile Üzüm Pekmezi Organik", "KG", True, 180, "130.00", "250.00"),
    ("TEREYAG_KAHVALTI", "869009009", "T-RECEL-VISNE", "Ev Yapımı Vişne Reçeli 500g", "ADET", False, 180, "65.00", "125.00"),
    ("TEREYAG_KAHVALTI", "869009010", "T-RECEL-INCIR", "Aydın İncir Reçeli 500g", "ADET", False, 180, "70.00", "135.00"),

    # Soslar, Mezeler ve Gurme Lezzetler
    ("MEZE_PAKETLI", "869010001", "M-ACUKA-01", "Cevizli Antakya Acukası", "KG", True, 30, "160.00", "310.00"),
    ("MEZE_PAKETLI", "869010002", "M-HAYDARI-01", "Süzme Yoğurtlu Meze Haydari", "KG", True, 12, "110.00", "210.00"),
    ("MEZE_PAKETLI", "869010003", "M-HUMUS-01", "Antakya Tahinli Humus", "KG", True, 15, "120.00", "230.00"),
    ("MEZE_PAKETLI", "869010004", "M-ATOM-01", "Közlenmiş Biberli Atom Meze", "KG", True, 15, "130.00", "250.00"),
    ("MEZE_PAKETLI", "869010005", "M-GAVUR-01", "Cevizli Gavurdağı Salatası", "KG", True, 10, "140.00", "270.00"),
    ("MEZE_PAKETLI", "869010006", "M-SARMA-01", "Zeytinyağlı Yaprak Sarma", "KG", True, 7, "150.00", "290.00"),
    ("MEZE_PAKETLI", "869010007", "M-KOPOGLU-01", "Köpoğlu Patlıcanlı Meze", "KG", True, 12, "125.00", "240.00"),
    ("MEZE_PAKETLI", "869010008", "M-CURD-01", "Girit Ezmesi Fıstıklı", "KG", True, 20, "180.00", "340.00"),
    ("MEZE_PAKETLI", "869010009", "M-TARAMA-01", "Havyarlı Balık Taraması 200g", "PAKET", False, 30, "120.00", "230.00"),
    ("MEZE_PAKETLI", "869010010", "M-SARK-TABAGI", "Gurme Şarküteri Tabağı 350g", "PAKET", False, 14, "210.00", "390.00"),
]

def generate_sample_sales_for_branch(branch_name: str, branch_code: str, num_receipts: int = 40):
    rows = []
    receipt_base = 1000 if branch_code == "KADIKOY" else (2000 if branch_code == "BESIKTAS" else 3000)
    
    # Dün ve önceki 2 gün
    today = date.today()
    yesterday = today - timedelta(days=1)

    for i in range(num_receipts):
        rec_no = f"FIS-{yesterday.strftime('%Y%m%d')}-{receipt_base + i}"
        cashier = f"Kasiyer_{random.choice(['Ahmet', 'Merve', 'Can', 'Elif'])}"
        pay_method = random.choice(["KREDI_KARTI", "KREDI_KARTI", "NAKIT", "YEMEK_KARTI"])
        
        # 1-4 kalem
        num_items = random.randint(1, 4)
        for _ in range(num_items):
            cat, barcode, sku, name, unit, is_weighted, shelf_days, cost_str, price_str = random.choice(PRODUCTS_DATA)
            price = Decimal(price_str)
            
            if is_weighted:
                # 0.250 kg ile 1.500 kg arası
                qty = Decimal(str(round(random.uniform(0.200, 1.450), 3)))
            else:
                qty = Decimal(str(random.randint(1, 3)))
                
            discount = Decimal("0.00")
            if random.random() < 0.15: # %15 ihtimalle kampanya indirimi
                discount = Decimal(str(round(float(price * qty) * 0.10, 2)))
                
            gross_amount = round(float(price * qty), 2)
            net_amount = round(gross_amount - float(discount), 2)

            rows.append({
                "fis_no": rec_no,
                "tarih": yesterday.isoformat(),
                "saat": f"{random.randint(9, 21):02d}:{random.randint(0, 59):02d}",
                "barkod": barcode,
                "stok_kodu": sku,
                "urun_adi": name,
                "kategori": CATEGORIES[cat],
                "miktar": float(qty),
                "birim": unit,
                "birim_fiyat": float(price),
                "indirim_tutari": float(discount),
                "satir_tutari": net_amount,
                "kdv_orani": 0.01,
                "odeme_yontemi": pay_method,
                "kasiyer": cashier
            })

    return pd.DataFrame(rows)

def generate_sample_spoilage():
    rows = []
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    reasons = [
        ("SKT_DOLDU", "Son Kullanma Tarihi Geçti"),
        ("BOZULMA", "Tezgâhta Kuruma / Küflenme"),
        ("SOGUK_ZINCIR", "Soğuk Dolap Sıcaklık İhlali"),
        ("AMBALAJ_HASARI", "Vakum Bozulması")
    ]
    
    for branch in ["Kadıköy", "Beşiktaş", "Bakırköy"]:
        # 3-6 fire kaydı
        for _ in range(random.randint(3, 6)):
            cat, barcode, sku, name, unit, is_weighted, shelf_days, cost_str, price_str = random.choice(PRODUCTS_DATA)
            reason_code, reason_desc = random.choice(reasons)
            cost = Decimal(cost_str)
            qty = Decimal(str(round(random.uniform(0.150, 0.850), 3))) if is_weighted else Decimal("1")
            loss = round(float(qty * cost), 2)
            
            rows.append({
                "sube_adi": branch,
                "tarih": yesterday,
                "barkod": barcode,
                "urun_adi": name,
                "fire_miktari": float(qty),
                "birim": unit,
                "birim_maliyet": float(cost),
                "toplam_kayip_tl": loss,
                "fire_nedeni": reason_code,
                "aciklama": reason_desc,
                "kaydeden": "Sorumlu_Usta"
            })
    return pd.DataFrame(rows)

def generate_sample_purchase_receipts():
    rows = []
    today = date.today()
    for branch in ["Kadıköy", "Beşiktaş", "Bakırköy"]:
        # 10 mal kabul kalemi
        for i in range(10):
            cat, barcode, sku, name, unit, is_weighted, shelf_days, cost_str, price_str = PRODUCTS_DATA[i * 10]
            cost = Decimal(cost_str)
            qty = Decimal(str(random.randint(15, 40))) if is_weighted else Decimal(str(random.randint(20, 50)))
            exp_date = (today + timedelta(days=shelf_days)).isoformat()
            
            rows.append({
                "irsaliye_no": f"IRS-2026-{random.randint(50000, 99999)}",
                "tedarikci": "Anadolu Gurme Gıda Dağıtım Ltd.",
                "sube_adi": branch,
                "tarih": today.isoformat(),
                "barkod": barcode,
                "urun_adi": name,
                "parti_no": f"LOT-{today.strftime('%Y%m')}-{i+1:03d}",
                "skt_tarihi": exp_date,
                "miktar": float(qty),
                "birim": unit,
                "kdv_haric_birim_fiyat": float(cost),
                "toplam_tutar": float(round(float(qty * cost), 2))
            })
    return pd.DataFrame(rows)

def main():
    print("Sentetik Şarküteri Veri Seti Oluşturuluyor...")
    
    # 1. Şube Satışları (Excel ve CSV)
    df_kdk = generate_sample_sales_for_branch("Kadıköy Şubesi", "KADIKOY", 50)
    df_kdk.to_excel(SAMPLE_DIR / "gunluk_satislar_kadikoy.xlsx", index=False)
    print(f"-> {SAMPLE_DIR / 'gunluk_satislar_kadikoy.xlsx'} oluşturuldu ({len(df_kdk)} satır).")

    df_besiktas = generate_sample_sales_for_branch("Beşiktaş Şubesi", "BESIKTAS", 45)
    df_besiktas.to_csv(SAMPLE_DIR / "gunluk_satislar_besiktas.csv", index=False, encoding="utf-8-sig")
    print(f"-> {SAMPLE_DIR / 'gunluk_satislar_besiktas.csv'} oluşturuldu ({len(df_besiktas)} satır).")

    df_bakirkoy = generate_sample_sales_for_branch("Bakırköy Şubesi", "BAKIRKOY", 60)
    df_bakirkoy.to_excel(SAMPLE_DIR / "gunluk_satislar_bakirkoy.xlsx", index=False)
    print(f"-> {SAMPLE_DIR / 'gunluk_satislar_bakirkoy.xlsx'} oluşturuldu ({len(df_bakirkoy)} satır).")

    # 2. Fire Kayıtları
    df_fire = generate_sample_spoilage()
    df_fire.to_excel(SAMPLE_DIR / "gunluk_fire_kayitlari.xlsx", index=False)
    print(f"-> {SAMPLE_DIR / 'gunluk_fire_kayitlari.xlsx'} oluşturuldu ({len(df_fire)} satır).")

    # 3. Mal Kabul İrsaliyeleri
    df_irsaliye = generate_sample_purchase_receipts()
    df_irsaliye.to_excel(SAMPLE_DIR / "mal_kabul_irsaliyeleri.xlsx", index=False)
    print(f"-> {SAMPLE_DIR / 'mal_kabul_irsaliyeleri.xlsx'} oluşturuldu ({len(df_irsaliye)} satır).")

    print("\n[OK] Tum sentetik veriler basariyla uretildi!")

if __name__ == "__main__":
    main()
