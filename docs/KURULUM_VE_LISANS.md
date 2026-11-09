# SABAH BRİFİNGİ AI — KURULUM, LİSANS VE FELAKET KURTARMA KILAVUZU
## Kurumsal Yönetici Karar Destek Platformu (Windows Dağıtımı)

---

## 1. ÜRÜN TANIMI VE MİMARİ İLKELER

**Sabah Brifingi AI**, perakende (şarküteri, market, zincir mağaza) ve imalat sanayi (metal, talaşlı, plastik, montaj) işletmelerinin üst düzey yöneticileri ve fabrika/şube müdürleri için tasarlanmış **yerel (local-first) bir yönetici karar destek platformudur**.

### ⚠️ Kesin Ürün Sınırları ve Kimliği
- **POS / Kasa Değildir:** SabahBrifingiAI kesinlikle satış, fiş/fatura kesme, kasa açma, ödeme alma veya tahsilat işlemi yapmaz.
- **ERP Değiştirici Değildir:** Müşterinin mevcut ERP/Ticari yazılımına (Logo, Mikro, Netsis, SAP vb.) hiçbir koşulda `INSERT`, `UPDATE`, `DELETE` veya `ALTER` sorguları göndermez; ERP'deki verileri salt-okunur (read-only) analiz eder.
- **%100 Yerel Veri Egemenliği:** Müşterinin finansal cirosu, stokları veya üretim sırları hiçbir harici bulut servisine kontrolsüz aktarılmaz. Tüm KPI ve analizler yerel deterministik motor tarafından hesaplanır.

---

## 2. SİSTEM GEREKSİNİMLERİ

| Bileşen | Minimum Gereksinim | Önerilen Kurumsal Konfigürasyon |
| :--- | :--- | :--- |
| **İşletim Sistemi** | Windows 10 (64-bit, v1909+) | Windows 11 Pro / Enterprise (64-bit) veya Windows Server 2019/2022 |
| **İşlemci (CPU)** | Intel Core i3 / AMD Ryzen 3 (4 Çekirdek) | Intel Core i5 / AMD Ryzen 5 (6+ Çekirdek) |
| **Bellek (RAM)** | 4 GB RAM | 8 GB veya 16 GB RAM |
| **Disk Alanı** | 1 GB kullanılabilir SSD alanı | 5 GB SSD (düzenli yedekler ve loglar için) |
| **Ekran Çözünürlüğü** | 1366 × 768 piksel | 1920 × 1080 (Full HD) veya üzeri, Yüksek DPI destekli |
| **Yazılım Çalışma Zamanı** | Python 3.11+ (Geliştirici modu için) | Müstakil Exe (PyInstaller paketi, dış Python gerektirmez) |

---

## 3. ADIM ADIM KURULUM VE BAŞLATMA

### 3.1 Müstakil Paket Kurulumu (Üretim Ortamı / Müşteri Bilgisayarı)
1. Dağıtılan `SabahBrifingiAI_v1.0.0.zip` paketini hedef bilgisayarda `C:\Program Files\SabahBrifingiAI` veya `C:\SabahBrifingiAI` dizinine açın.
2. `SabahBrifingiAI.exe` dosyasına çift tıklayın veya masaüstü kısayolunu oluşturun.
3. Uygulama ilk açılışta donanım parmak izini (HWID) okuyarak lisans aktivasyon penceresini sunacaktır.

### 3.2 Geliştirici & Test Ortamı Kurulumu
```powershell
# 1. Proje dizinine geçin
cd C:\SabahBrifingiAI

# 2. Sanal ortamı aktifleştirin
.venv\Scripts\activate

# 3. Bağımlılıkları kontrol edin
pip install -r backend/requirements.txt

# 4. Veritabanını ilklendirin
python -c "from backend.app.models.base import Base, engine; import backend.app.models; Base.metadata.create_all(bind=engine)"

# 5. Masaüstü uygulamasını başlatın
python -m desktop.app
```

---

## 4. DONANIM BAZLI (HWID) ED25519 LİSANSLAMA SİSTEMİ

SabahBrifingiAI, kurumsal dağıtımlarda izinsiz çoğaltmayı ve yetkisiz kullanımı engellemek için **Ed25519 eliptik eğri dijital imza mimarisi** ve **Donanım Kimliği (HWID)** doğrulaması kullanır.

### 4.1 Lisans Doğrulama Mimarisi
- **İstemci Güvenliği:** Müşteri uygulamasında yalnızca Ed25519 Genel Anahtarı (Public Key) bulunur. Lisans üreten Özel Anahtar (Private Key) kesinlikle dağıtılan yazılımın içine konulmaz.
- **Donanım Bağlantısı (HWID):** Cihazın CPU serisi, Anakart UUID'si ve birincil MAC adresi üzerinden SHA-256 tabanlı benzersiz bir `HWID` hesaplanır.
- **Çevrimdışı Aktivasyon:** İnternet bağlantısı olmayan kapalı fabrika ağlarında dahi lisans dosyası (`license.key`) ile %100 çevrimdışı doğrulanır.
- **Hoşgörü Süresi (Grace Period):** İlk kurulumda lisans anahtarı girilene kadar müşterinin sistemi tanıması amacıyla 30 günlük deneme modu güvenli sayaçla işletilir.

### 4.2 Lisans Aktivasyon Adımları
1. Uygulamayı ilk açtığınızda **"Lisans Aktivasyonu"** iletişim kutusu görüntülenir.
2. Ekranda beliren **Cihaz Donanım Kimliği (HWID)** kodunu (Örn: `A1B2-C3D4-E5F6-7890`) kopyalayarak yetkili satıcınıza / destek merkezine iletin.
3. Destek merkezi tarafından üretilen lisans imza kodunu penceredeki alana yapıştırın ve **"Lisansı Doğrula ve Kaydet"** butonuna basın.
4. Lisans anahtarı `data/storage/license.key` dosyasında kriptografik olarak saklanır ve modül yetkileri (Perakende / Üretim) derhal aktif olur.

---

## 5. ÇİFT KANALLI VERİ İÇE AKTARMA (INGESTION)

Uygulama iki bağımsız ve birbirini tamamlayan veri alım kanalını destekler:

### 5.1 Manuel Yükleme İletişim Kutusu (Sürükle-Bırak)
- Kullanıcı arayüzünde üst bardaki **"Veri Yükle"** butonuna basarak Excel (`.xlsx`) veya CSV dosyasını seçebilir.
- Dosya seçildiğinde SHA-256 dosya özeti hesaplanır. Daha önce yüklenmiş aynı dosyanın mükerrer yüklenmesi **Idempotency Kilitleri** ile otomatik engellenir.
- Kullanıcı modül türünü (Perakende Satış/Stok veya Üretim/Duruş) seçerek içe aktarımı güvenle tamamlar.

### 5.2 Arka Plan Otomatik Klasör İzleyici (FolderWatcherService)
- Ayarlar ekranından yerel veya ağ paylaşımındaki bir dinleme klasörü (`inbox/`) tanımlanır.
- İsteğe bağlı olarak **belirlenen zaman aralıklarında (örn. 60 saniye)** veya **günün belirli bir saatinde (örn. 07:00)** klasöre düşen yeni Excel/CSV dosyaları taranır.
- İşlenen dosyalar otomatik olarak `archive/` klasörüne, doğrulanamayan veya bozuk dosyalar ise `error/` klasörüne taşınır.
- Dosya seviyesinde SHA-256 hash kontrolü yapılarak aynı verinin iki kez işlenmesi ve raporları bozması imkansız hale getirilir.

---

## 6. VERİTABANI YÖNETİMİ, YEDEKLEME VE FELAKET KURTARMA

SabahBrifingiAI, yerel SQLite motoru üzerinde katı veri bütünlüğü ve kurtarma protokolleri çalıştırır.

### 6.1 Canlı Sıcak Yedekleme (Hot Backup)
- Veritabanı yedeği `backend/app/core/backup_service.py` modülü aracılığıyla SQLite Online Backup API (`sqlite3.Connection.backup`) kullanılarak uygulama çalışırken alınır.
- Yedekleme sırasında SQLite `PRAGMA integrity_check` çalıştırılır; dosya bütünlüğü bozuksa yedekleme reddedilir.
- Alınan yedeğin SHA-256 sağlama toplamı (checksum) bir meta dosyasında (`.meta.json`) saklanır.
- Maksimum yedek sayısı (varsayılan: 7) aşıldığında eski yedekler güvenle rotasyona tabi tutulur.

### 6.2 Felaket Kurtarma Prosedürü (Disaster Recovery)
Veritabanı bozulması, elektrik kesintisi veya işletim sistemi arızası durumunda:
1. `BackupService.restore_backup("sabah_brifingi_backup_YYYYMMDD_HHMMSS.db")` çağrıldığında:
   - Önce geri yüklenecek dosyanın SHA-256 özeti doğrulanır (değiştirilmiş veya bozuk dosyalar engellenir).
   - Geri yükleme başlamadan önce mevcut veritabanının otomatik **"pre-restore" kurtarma kopyası** alınır.
   - Dosya atomik olarak hedef veritabanının üzerine kopyalanır ve `PRAGMA integrity_check` ile son doğrulaması yapılır.
2. İşletme hiçbir veri kaybı yaşamadan en son sağlıklı duruma döner.

---

## 7. PYINSTALLER İLE KURUMSAL DERLEME ADIMLARI

Üretim ortamı için bağımsız Windows çalıştırılabilir dosyasını (`SabahBrifingiAI.exe`) paketlemek için:

```powershell
# Proje dizininde PyInstaller spec dosyasını çalıştırın
.venv\Scripts\pyinstaller SabahBrifingiAI.spec --clean --noconfirm
```

Derleme tamamlandığında:
- Dağıtım dosyaları `dist/SabahBrifingiAI/` klasöründe oluşacaktır.
- İçerisinde tüm Qt kütüphaneleri, bağımsız Python motoru, şablonlar ve SQLite depolama motoru yer alacaktır.

