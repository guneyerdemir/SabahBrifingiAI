# SABAH BRİFİNGİ AI — KURULUM VE KULLANIM KILAVUZU
## Üretim & Operasyon Yönetici Asistanı (Windows Yerel Dağıtım)

---

## 1. GİRİŞ VE SİSTEM MİMARİSİ
**Sabah Brifingi AI**, 30–150 çalışanı olan KOBİ imalat işletmelerinde (plastik enjeksiyon, talaşlı imalat, metal pres, montaj vb.) fabrika sahipleri ve üretim yöneticilerinin sabah operasyon toplantılarında ihtiyaç duyduğu kritik verileri özetleyen yerel bir asistan yazılımıdır.

### Temel Özellikler
- **%100 Yerel Veri Egemenliği (Local-First):** Tüm veriler fabrikanızın bilgisayarında SQLite veritabanında saklanır. Dış buluta hiçbir üretim verisi kontrolsüz gönderilmez.
- **İnternetsiz Çalışabilirlik:** Excel/CSV yükleme, veri doğrulama, KPI hesaplama motoru, kural tabanlı sapma tespiti, sabah brifingi üretimi ve PDF rapor çıktısı sıfır internet bağlantısı ile kusursuz çalışır.
- **Deterministik Matematik İlkesi:** Raporlardaki tüm oranlar ve sapmalar Python tarafında saf matematiksel kurallarla hesaplanır; yapay zekâ (LLM) asla sayı uydurmaz veya değiştirmez.

---

## 2. SİSTEM GEREKSİNİMLERİ
- **İşletim Sistemi:** Windows 10 veya Windows 11 (64-bit)
- **Python:** 3.11 veya üzeri
- **Node.js:** v18 veya üzeri (geliştirici modu için; derlenmiş sürümde gerekmez)
- **RAM:** En az 4 GB (Önerilen: 8 GB)
- **Disk Alanı:** 500 MB boş alan

---

## 3. ADIM ADIM KURULUM

### 3.1 Otomatik Kurulum (Önerilen)
1. Proje ana dizinindeki `scripts/setup.bat` dosyasına çift tıklayın.
2. Betik sırasıyla:
   - Python sanal ortamını (`.venv`) oluşturur.
   - Gerekli Python kütüphanelerini yükler.
   - Yönetici paneli arayüzünü derler (`npm run build`).
   - Gerçekçi örnek üretim ve duruş verilerini oluşturur.
3. Kurulum tamamlandığında ekranda başarı mesajı görüntülenecektir.

### 3.2 Manuel Kurulum (Alternatif)
Komut istemini (CMD veya PowerShell) proje dizininde açın:
```powershell
# 1. Sanal ortamı oluşturun ve aktifleştirin
python -m venv .venv
.venv\Scripts\activate

# 2. Python bağımlılıklarını yükleyin
pip install -r backend/requirements.txt

# 3. Frontend'i derleyin
cd frontend
npm install
npm run build
cd ..

# 4. Örnek verileri üretin
python scripts/generate_sample_data.py
```

---

## 4. UYGULAMANIN BAŞLATILMASI
1. `scripts/baslat.bat` dosyasına çift tıklayın.
2. Sistem otomatik olarak:
   - Yerel FastAPI sunucusunu `127.0.0.1:8000` adresinde başlatır.
   - Varsayılan web tarayıcınızda Sabah Brifingi Yönetim Panelini açar (`http://localhost:8000`).
3. Uygulamayı durdurmak için açılan siyah konsol penceresini kapatmanız veya `Ctrl + C` tuşlarına basmanız yeterlidir.

---

## 5. GÜNLÜK KULLANIM AKIŞI

### 5.1 Veri Yükleme (Excel veya CSV)
1. Üst sağ menüdeki **"Veri Yükle"** butonuna tıklayın.
2. Fabrikanızın üretim, duruş veya sipariş dosyasını (`.xlsx` veya `.csv`) seçin ya da sürükleyip bırakın.
3. Sistem dosyanızdaki sütunları otomatik inceleyecek ve standart alanlarla eşleştirecektir:
   - *Tarih, Makine, Vardiya, Planlanan Adet, Gerçekleşen Adet, Fire Adedi, Duruş Süresi, Sipariş No vb.*
4. Sütun eşleştirmelerini kontrol edip **"İçe Aktarmayı Onayla"** butonuna basın.

### 5.2 Sabah Brifingi Raporunun İncelenmesi
- **Yönetici Özeti:** Dünün en kritik 5 bulgusunu (üretim gerçekleşmesi, fire durumu, duruşlar, sipariş gecikmeleri) ilk bakışta gösterir.
- **Temel KPI Kartları:** Hedef gerçekleşme %, fire %, toplam duruş (dk) ve OTIF oranlarını hedeflerle karşılaştırmalı sunar.
- **Kritik Sapma ve Uyarılar:** Eşiği aşan plansız duruşları, kronik mikro arızaları ve geciken siparişleri kırmızı/sarı uyarı rozetleriyle listeler.
- **Öncelikli Aksiyonlar:** Üretim Müdürü, Bakım Şefi ve Kalite Sorumlusu için günün yapılması gereken somut görevlerini ve doğrulama yöntemlerini belirtir.
- **Makine & Vardiya Kırılımı:** Hangi makinenin hedefin gerisinde kaldığını gösteren görsel ilerleme çubukları sunar.

### 5.3 PDF Rapor İndirme
- Üst bardaki **"PDF İndir"** butonuna tıkladığınızda, o günün brifingini A4 formatında, kurumsal sabah toplantı dokümanı olarak anında bilgisayarınıza indirebilirsiniz. Dış internet gerekmez.

### 5.4 Otomasyon & Zamanlayıcı (APScheduler)
- Ayarlar menüsünden **"Otomasyon & Zamanlayıcı"** sekmesine gidin.
- Sabah çalışma saatini belirleyin (Varsayılan: `07:00`).
- Sistem her iş günü sabah fabrika çalışma takvimini denetler, bir önceki iş gününün verilerini ERP'den çeker, deterministik brifingi hazırlar ve PDF raporunu üretir.
- İstediğiniz an **"Şimdi Çalıştır (Manuel Tetikle)"** butonu ile sabah döngüsünü elle de başlatabilirsiniz.

### 5.5 Canlı ERP Entegrasyonu (Logo, Mikro, Netsis)
- Ayarlar menüsünden **"ERP Entegrasyonu"** sekmesine gidin.
- ERP türünüzü seçin: *Logo Tiger/GO, Mikro v15/v16/v17, Netsis veya Genel SQL View*.
- Salt okunur SQL bağlantı dizesini girin ve **"Bağlantıyı Test Et"** butonuna tıklayın.
- **"Görünümleri İncele"** butonu ile ERP'deki `vw_SabahBrifingi_Uretim`, `vw_SabahBrifingi_Duruslar` ve `vw_SabahBrifingi_Siparisler` şemalarını doğrulayın.
- Veritabanı bütünlüğünüz %100 güvendedir; sistem motoru DML (`INSERT`, `UPDATE`, `DELETE`) sorgularını katı biçimde engeller.

### 5.6 E-Posta (SMTP) Otomatik PDF Dağıtımı
- Ayarlar menüsünden **"E-Posta Dağıtımı"** sekmesine gidin.
- Fabrikanızın yerel veya kurumsal SMTP sunucu bilgilerini girin (Exchange, Office365, Gmail vb.).
- Sabah brifingi PDF'inin iletileceği yönetici e-posta listesini tanımlayın.
- **"Test E-postası Gönder"** butonu ile ayarlarınızı anında doğrulayın.

### 5.7 Çalışma Takvimi & Vardiya Yönetimi
- Ayarlar menüsünden **"Takvim & Vardiya"** sekmesine gidin.
- Cumartesi ve Pazar günleri çalışma durumunu açıp kapatabilirsiniz (Pazartesi sabahı brifingi, Cumartesi tatilse Cuma gününün verisini otomatik hedefler).
- Resmi tatiller ve vardiya saatleri fabrikanıza göre özelleştirilebilir.

---

## 6. YEDEKLEME VE GERİ YÜKLEME PROSEDÜRÜ

### 6.1 Veritabanı Yedeği Alma
Tüm veriler, ayarlar ve raporlar tek bir SQLite dosyasında tutulur:
`data/storage/sabah_brifingi.db`

**Yedek Alma Adımları:**
1. Uygulamayı durdurun.
2. `c:\SabahBrifingiAI\data\storage\sabah_brifingi.db` dosyasını kopyalayarak güvenli bir harici diske veya fabrika yedekleme klasörüne yapıştırın (Örn: `sabah_brifingi_yedek_20261003.db`).

### 6.2 Yedekten Geri Yükleme
1. Uygulamayı durdurun.
2. Mevcut `data/storage/sabah_brifingi.db` dosyasını silin veya adını değiştirin.
3. Yedeklediğiniz `.db` dosyasını bu dizine kopyalayıp adını `sabah_brifingi.db` yapın.
4. `baslat.bat` ile uygulamayı yeniden başlatın.
