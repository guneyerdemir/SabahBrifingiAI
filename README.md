# Sabah Brifingi AI — Üretim Yönetici Asistanı
> 30–150 çalışanı bulunan KOBİ üretim işletmeleri için yerel, güvenli ve yapay zekâ destekli günlük sabah brifingi ve karar destek sistemi.

---

## 🚀 Proje Hakkında
Fabrika sahipleri ve genel müdürler; günlük üretim miktarları, hedef gerçekleşmeleri, makine duruşları, fire oranları ve sipariş gecikmelerini görmek için farklı ERP ekranlarını incelemek veya çalışanlardan Excel raporları beklemek zorunda kalırlar.

**Sabah Brifingi AI**, operasyonel verileri (Excel, CSV veya ERP) okuyarak her iş günü sabahı yöneticiye şu soruların cevabını net, tek bir ekranda ve A4 PDF formatında sunar:
- Dün ne kadar üretim yapıldı ve hedef neydi?
- Hangi makine veya vardiya hedefin gerisinde kaldı?
- En önemli duruş nedenleri nelerdi ve hangi makineler kronik duruş yaşadı?
- Ne kadar fire oluştu ve tolerans aşıldı mı?
- Hangi siparişlerin termin tarihi geçti veya bugün teslim edilmeli?
- **Bugün hangi operasyonel konulara öncelik verilmesi gerekiyor?**

---

## 🔒 Yerel Mimari ve Güvenlik (%100 Local-First)
- **Yerel Varsayılan:** Operasyonel veriler yerel SQLite veritabanında saklanır. Kullanıcı ayarlardan uzak bir AI sağlayıcısı seçerse filtrelenmiş brifing özeti bu sağlayıcıya gönderilir; tamamen çevrimdışı kullanım için `INTERNAL` veya yerel Ollama seçilmelidir.
- **İnternetsiz Çalışabilirlik:** Excel yükleme, KPI hesaplama, kural motoru, raporlama ve PDF üretimi internetsiz çalışır.
- **Deterministik Matematik:** Sayısal veriler Python deterministik formülleriyle hesaplanır. Yapay zekâ (LLM) asla sayı uydurmaz veya veriyi tahrif edemez.
- **Excel Formül Enjeksiyonu Koruması:** Kullanıcı tablolarındaki `=,+,-,@` gibi tehlikeli karakterler temizlenir.

---

## ⚡ Hızlı Başlangıç (Windows)

### 1. Kurulum (Tek Seferlik)
`scripts\setup.bat` dosyasına çift tıklayın.

### 2. Uygulamayı Başlatma
- **Masaüstü Uygulaması (PySide6 GUI):** `scripts\baslat_gui.bat` dosyasına çift tıklayın. (Modern yerel masaüstü arayüzü, sıfır port/tarayıcı bağımlılığı)
- **Web Tarayıcı Sürümü:** `scripts\baslat.bat` dosyasına çift tıklayın. Varsayılan tarayıcınızda açılacaktır: **`http://localhost:8000`**

### 3. Testleri Çalıştırma
`scripts\test_calistir.bat` dosyasına çift tıklayarak tüm otomatik birim ve entegrasyon testlerini koşturabilirsiniz.

---

## 📂 Proje Dizin Yapısı
- `desktop/`: PySide6 (Qt6) modern masaüstü uygulaması, grafikler, navigasyon ve diyaloğu.
- `backend/`: FastAPI, SQLAlchemy modelleri, analitik KPI ve kural motoru, PDF üretici.
- `frontend/`: React 18, TypeScript, Vite, endüstriyel koyu tema, interaktif paneller.
- `data/sample/`: Örnek plastik enjeksiyon ve CNC talaşlı imalat veri setleri (.xlsx, .csv).
- `data/storage/`: Yerel SQLite veritabanı (`sabah_brifingi.db`) ve üretilen PDF dosyaları.
- `docs/`: Mimari tasarım, kurulum kılavuzu ve ERP entegrasyon dokümantasyonu.
- `scripts/`: Windows tek tıkla çalıştırma ve kurulum betikleri (`baslat_gui.bat`, `baslat.bat`).

Hızlı Başlatma Komutları
cmd
# 1. 10 İşletme Senaryosunu Doğrula
.\.venv\Scripts\python scripts/verify_10_retail_scenarios.py
# 2. PySide6 Masaüstü Uygulamasını Başlat
scripts\baslat_gui.bat
# 3. FastAPI Sunucusunu ve Web Arayüzünü Başlat
scripts\baslat.bat
