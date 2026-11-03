# TEKNİK TASARIM VE MİMARİ DOKÜMANI (AŞAMA 0)
## Proje: Sabah Brifingi AI — Üretim Yönetici Asistanı
**Tarih:** 2026-10-03  
**Sürüm:** 1.0.0-draft  
**Durum:** Aşama 0 — Onay Bekleyen Tasarım  

---

## 1. ÇALIŞMA ORTAMI VE SİSTEM ANALİZİ

### 1.1 Mevcut Donanım ve Yazılım Altyapısı
- **İşletim Sistemi:** Windows (x64)
- **Python Sürümü:** Python 3.11.0 (Desteklenen: 3.11+)
- **Node.js Sürümü:** v22.19.0 (Desteklenen: 18+)
- **Paket Yöneticisi:** npm 10.9.3
- **Çalışma Dizini:** `c:\SabahBrifingiAI`

### 1.2 Temel Kısıtlar ve İşletim İlkeleri
1. **Yerel Veri Egemenliği (%100 Local-First):** Fabrika üretim verileri, duruş kayıtları, ıskarta bilgileri ve sipariş detayları hiçbir koşulda kontrolsüz biçimde üçüncü taraf bulut servislerine iletilmez. Varsayılan çalışma modu tamamen yerel (offline) mimaridir.
2. **İnternetsiz Çalışabilirlik:** Excel/CSV yükleme, veri temizleme ve doğrulama, KPI hesaplama motoru, kural tabanlı sapma tespiti, sabah brifingi üretimi ve PDF rapor çıktısı sıfır internet bağlantısı ile kusursuz çalışmalıdır.
3. **Deterministik Matematik İlkesi:** Raporlardaki tüm sayılar, oranlar, sapmalar ve yüzdeler Python tarafında deterministik algoritmalarla hesaplanır. Yapay zekâ (LLM) hesaplama yapmaz; yalnızca doğrulanmış istatistiksel sonuçları ve sapmaları doğal dilde özetler ve yöneticiye aksiyon diliyle aktarır. LLM bağlantısı olmasa dahi kural tabanlı motor aynı içerikte brifing üretir.
4. **Tek Tıkla Çalıştırma (Sıfır Terminal Zorunluluğu):** Fabrika yöneticisi veya üretim müdürü için `baslat.bat` (veya `start_app.bat`) betiği tek tıkla yerel backend'i ve kullanıcı arayüzünü ayağa kaldıracak, varsayılan tarayıcıda yönetim panelini açacaktır.

---

## 2. TEKNİK MİMARİ VE BİLEŞEN TASARIMI

### 2.1 Yüksek Seviye Mimari Şeması

```mermaid
graph TD
    subgraph "Kullanıcı Katmanı (Fabrika / Windows)"
        A[Fabrika Yöneticisi / Üretim Müdürü] -->|Tarayıcı Arayüzü| B[React + TypeScript + Vite UI]
        C[Excel / CSV Dosyaları] -->|Sürükle & Bırak / Yükleme| B
    end

    subgraph "Sunucu & Mantık Katmanı (Localhost - FastAPI)"
        B -->|REST API & JSON| D[FastAPI Backend]
        
        subgraph "Veri Giriş & Normalizasyon Motoru"
            D --> E[Excel / CSV Adapter]
            E --> F[Sütun Eşleme & Doğrulama]
            F --> G[Mükerrerlik & Anomali Filtresi]
        end
        
        subgraph "Analitik & Raporlama Çekirdeği"
            G --> H[(SQLite Veritabanı)]
            H --> I[Deterministik KPI Motoru]
            I --> J[Kural Tabanlı Sapma & Önceliklendirme Motoru]
            J --> K[Sabah Brifingi Rapor Motoru]
            K -->|İsteğe Bağlı & Güvenli Özet| L[LLM Katmanı (Opsiyonel / Yerel / API)]
            K --> M[Rapor Formatlayıcı (HTML & PDF)]
        end
    end

    subgraph "Gelecek Faz: ERP Veri Adaptörleri (Soyutlanmış Katman)"
        N[Logo / Mikro / Netsis / SQL Views] -.->|Salt Okunur Adaptör| E
    end
```

### 2.2 Teknoloji Yığını ve Seçim Gerekçeleri

| Katman | Teknoloji | Seçim Gerekçesi |
| :--- | :--- | :--- |
| **Backend Framework** | **FastAPI (Python 3.11)** | Yüksek performanslı asenkron yapı, otomatik OpenAPI (Swagger) dokümantasyonu, Pydantic v2 ile katı tip ve şema doğrulaması, hafif bellek ayak izi. |
| **Veritabanı / ORM** | **SQLite + SQLAlchemy 2.0** | Sıfır konfigürasyonla Windows'ta tek bir yerel dosya (`sabah_brifingi.db`) üzerinde çalışma, sıfır sunucu kurulum maliyeti, ACID uyumu. SQLAlchemy soyutlaması sayesinde Faz 3'te tek satır bağlantı dizesiyle PostgreSQL'e kesintisiz geçiş imkânı. |
| **Veri İşleme** | **Pandas + OpenPyXL** | Büyük Excel ve CSV tablolarının hızlı okunması, vektörize sütun hesaplamaları, eksik/boş değer manipülasyonu ve esnek veri tipi dönüştürme kabiliyeti. |
| **Frontend Framework** | **React 18 + TypeScript + Vite** | Hızlı geliştirme döngüsü, tip güvenliği, bileşen modülerliği. Üretilen statik dosyalar (`dist/`) doğrudan FastAPI static files üzerinden sunulabilir; böylece tek bir porttan (örn: `http://localhost:8000`) hem UI hem API çalıştırılarak son kullanıcıya iki ayrı pencere açtırma zahmeti ortadan kaldırılır. |
| **Görselleştirme & Arayüz** | **Tailwind CSS + Lucide Icons + Recharts** | Modern, kurumsal, endüstriyel "dark / clean executive" renk paleti, interaktif üretim grafikleri, duruş Pareto analizleri, mobil/tablet uyumu. |
| **PDF Çıktı Motoru** | **ReportLab / WeasyPrint (veya HTML-to-PDF)** | Dış ağa bağlanmadan, yerel şablonlarla kurumsal kimliğe uygun sabah brifingi PDF dokümanı oluşturma. |
| **Yapay Zekâ Katmanı** | **Soyut LLM Adaptörü (Rule-based Fallback + OpenAI / Anthropic / Ollama)** | Varsayılan olarak kapalı veya kural tabanlı çalışır. Anahtar girildiğinde veya yerel Ollama aktif olduğunda yalnızca sayısal özetleri ve uyarıları alıp profesyonel bir yönetici diliyle brifing metni üretir. |

---

## 3. VERİ MODELİ VE İLİŞKİSEL ŞEMA TASARIMI

Veritabanında her kayıt için kaynak izlenebilirliği (auditability), veri kalitesi takibi ve mükerrer kayıt kontrolü sağlanacaktır.

```mermaid
erDiagram
    TENANT ||--o{ UPLOAD_BATCH : "yüklemeler"
    UPLOAD_BATCH ||--o{ PRODUCTION_RECORD : "içerir"
    UPLOAD_BATCH ||--o{ DOWNTIME_RECORD : "içerir"
    UPLOAD_BATCH ||--o{ ORDER_RECORD : "içerir"
    TENANT ||--o{ DAILY_REPORT : "raporlar"
    DAILY_REPORT ||--o{ KPI_RESULT : "hesaplanan_metrikler"
    DAILY_REPORT ||--o{ ALERT_ITEM : "üretilen_uyarılar"
    DAILY_REPORT ||--o{ ACTION_ITEM : "önerilen_aksiyonlar"

    TENANT {
        string id PK
        string name
        string timezone
        json settings
        datetime created_at
    }

    UPLOAD_BATCH {
        string id PK
        string tenant_id FK
        string file_name
        string file_hash
        string dataset_type "PRODUCTION | DOWNTIME | ORDER | COMBINED"
        date data_period_start
        date data_period_end
        int total_rows
        int valid_rows
        int error_rows
        json error_details
        string status "PENDING | PROCESSED | FAILED"
        datetime uploaded_at
    }

    PRODUCTION_RECORD {
        string id PK
        string batch_id FK
        date record_date
        string shift
        string work_center
        string machine_code
        string product_code
        string product_name
        float planned_qty
        float actual_qty
        float good_qty
        float scrap_qty
        float planned_runtime_min
        float actual_runtime_min
        json raw_extra
    }

    DOWNTIME_RECORD {
        string id PK
        string batch_id FK
        date record_date
        string shift
        string machine_code
        string category "PLANNED | UNPLANNED | BREAK | SETUP"
        string reason
        float duration_min
        string root_cause_notes
    }

    ORDER_RECORD {
        string id PK
        string batch_id FK
        string order_no
        string customer_name
        string product_code
        float order_qty
        float delivered_qty
        date planned_delivery_date
        date actual_delivery_date
        string status "PENDING | DELIVERED | DELAYED | CANCELLED"
    }

    DAILY_REPORT {
        string id PK
        string tenant_id FK
        date report_date
        string title
        text executive_summary
        text ai_narrative
        float overall_attainment_pct
        float overall_scrap_pct
        float overall_downtime_pct
        int critical_alerts_count
        int open_actions_count
        json data_quality_summary
        datetime generated_at
    }

    KPI_RESULT {
        string id PK
        string report_id FK
        string metric_key
        string metric_name
        string category "PRODUCTION | QUALITY | DOWNTIME | DELIVERY"
        float metric_value
        float target_value
        string unit
        string formula_repr
        string data_adequacy "FULL | PARTIAL | INSUFFICIENT"
    }

    ALERT_ITEM {
        string id PK
        string report_id FK
        string severity "CRITICAL | WARNING | INFO"
        string category
        string title
        text message
        float actual_value
        float threshold_value
        json source_refs
    }

    ACTION_ITEM {
        string id PK
        string report_id FK
        string title
        text description
        string assigned_role "Üretim Müdürü | Bakım Şefi | Kalite Sorumlusu | Planlama"
        string priority "P1_URGENT | P2_HIGH | P3_NORMAL"
        string verification_method
    }
```

---

## 4. VERİ AKIŞI VE NORMALİZASYON MOTORU

### 4.1 Çoklu Format ve Esnek Sütun Eşleştirme Mimarisi
Fabrikalarda farklı ERP çıktılarında sütun isimleri değişiklik gösterir:
- Örneğin: `Tarih`, `Vardiya Tarihi`, `İş Emri Tarihi`, `Date`
- `Tezgâh`, `Makine Kodu`, `Hat`, `Machine ID`, `Kaynak`
- `Üretim Miktarı`, `Gerçekleşen`, `Actual Qty`, `Biten Adet`

**Sistem Yaklaşımı:**
1. **Dosya İnceleme & Güvenlik Filtresi:** Dosya boyutu sınırı (varsayılan: 50MB), MIME tipi ve uzantı doğrulaması (`.xlsx`, `.xls`, `.csv`). Formül enjeksiyonu (`=`, `+`, `-`, `@` ile başlayan stringler) temizlenir.
2. **Akıllı Sütun Eşleme Motoru (Fuzzy Matching):** Levenshtein mesafesi ve eşanlamlı sözlük yardımıyla kaynak sütunlar otomatik eşleştirilir ve kullanıcıya bir doğrulama arayüzü sunulur.
3. **Semantik Sıfır vs. Boş (Null) Ayrımı:**
   - Boş hücre asla otomatik `0` kabul edilmez; `None / NULL` (bilinmeyen değer) olarak saklanır.
   - Planlanan üretim 0 veya tanımsız ise gerçekleşme oranı `Tanımsız` (None) olarak işaretlenir; `ZeroDivisionError` oluşması engellenir.
4. **Mükerrerlik Yönetimi:** Dosyanın SHA-256 hash'i alınır. Aynı dosya tekrar yüklendiğinde kullanıcı uyarılır (üzerine yaz veya yeni versiyon oluştur seçeneği sunulur).

---

## 5. DETERMINİSTİK KPI HESAPLAMA MOTORU

Tüm formüller tekil, saf (pure) ve birim testlerle korunan fonksiyonlar olarak `backend/app/analytics/kpi_engine.py` altında geliştirilecektir:

1. **Üretim Hedefi Gerçekleşme Oranı (%):**
   $$\text{Attainment} = \begin{cases} \frac{\sum \text{Gerçekleşen Üretim}}{\sum \text{Planlanan Üretim}} \times 100, & \sum \text{Planlanan} > 0 \\ \text{Tanımsız (None)}, & \sum \text{Planlanan} \le 0 \end{cases}$$
2. **Üretim Hedefi Sapması (Adet ve %):**
   $$\text{Sapma (Adet)} = \sum \text{Gerçekleşen} - \sum \text{Planlanan}$$
   $$\text{Sapma (\%)} = \frac{\text{Sapma (Adet)}}{\sum \text{Planlanan}} \times 100$$
3. **Fire / Iskarta Oranı (%):**
   $$\text{Fire Oranı} = \frac{\sum \text{Fire Adedi}}{\sum \text{Toplam Üretilen (Sağlam + Fire)}} \times 100$$
4. **Duruş Oranı (%):**
   $$\text{Duruş Oranı} = \frac{\sum \text{Duruş Süresi (dk)}}{\sum \text{Planlanan Çalışma Süresi (dk)}} \times 100$$
   - Plansız duruşlar, arıza duruşları ve kalıp değişim/ayar (setup) süreleri alt kırılımlar halinde ayrıştırılır.
5. **Zamanında ve Eksiksiz Sevkiyat Oranı (OTIF - On Time In Full %):**
   $$\text{OTIF} = \frac{\text{Gününde ve Tam Miktarda Sevk Edilen Sipariş Sayısı}}{\text{Vadesi Gelen Toplam Sipariş Sayısı}} \times 100$$
6. **Veri Tamlığı ve Güvenilirlik Skoru (%):**
   - Eksik alanlar, tanımsız duruş nedenleri veya planlanan miktarı girilmemiş kayıtların toplam kayıtlara oranı hesaplanarak rapora bir "Veri Güven Skoru" eklenir.

---

## 6. KURAL TABANLI UYARI VE ÖNCELİKLENDİRME MOTORU

Sistem eşikleri dışarıdan yapılandırılabilir (Configurable Thresholds) olarak saklanır:

| Kural Tanımı | Varsayılan Eşik Değeri | Seviye | Üretilen Aksiyon / İnceleme Önerisi |
| :--- | :--- | :--- | :--- |
| **Kritik Hedef Altı Üretim** | Gerçekleşme < %85 | `CRITICAL` | Vardiya ve makine bazında darboğaz incelemesi başlatılmalı. |
| **Yüksek Fire / Kalite Sapması** | Fire Oranı > %3.5 (veya hedef + %1.5) | `CRITICAL` | Kalıp/hammadde parti kontrolü ve ilk ürün onayı denetlenmeli. |
| **Aşırı Plansız Duruş** | Plansız Duruş > 60 dk (veya > %12) | `CRITICAL` | Bakım ekibi ile tekrarlayan arıza kök neden analizi (5 Neden) yapılmalı. |
| **Kronik Duruş Yaşayan Makine** | Aynı makinede günde 3+ mikro duruş | `WARNING` | Otonom bakım ve sensör temizliği kontrol edilmeli. |
| **Vadesi Geçmiş / Riskli Sipariş** | Termin tarihi dün veya bugün olan ve sevk oranı < %100 | `CRITICAL` | Müşteri temsilcisi ve lojistik ile acil sevkiyat revizyonu yapılmalı. |
| **Eksik Veri Kaydı** | Duruş nedeni belirtilmemiş duruş süresi > 30 dk | `INFO` | Operatör duruş bildirim disiplini vardiya amiriyle görüşülmeli. |

---

## 7. SABAH BRİFİNGİ RAPOR MOTORU VE YAPAY ZEKÂ KATMANI

Sabah Brifingi çıktısı 7 standart ana bölümden oluşur:
1. **Yönetici Özeti (Executive Briefing):** İlk bakışta anlaşılacak 4-5 kritik gösterge ve dünün özeti.
2. **Üretim Performansı:** Hat, makine ve vardiya kırılımlı gerçekleşme tablosu.
3. **Duruş ve Arıza Analizi:** En çok süre kaybettiren ilk 3 neden (Pareto) ve en sorunlu makineler.
4. **Kalite ve Fire Durumu:** Toplam fire adedi, fire oranı, en çok fire veren ürünler/kalıplar.
5. **Sipariş ve Sevkiyat Riskleri:** Geciken siparişler, bugünün ve yarının kritik sevkiyatları.
6. **Bugünün Öncelikli 3–5 Aksiyonu:** Sorumlu rol, öncelik seviyesi ve yapılacak doğrulama adımıyla somut aksiyon maddeleri.
7. **Veri Kalitesi ve Dipnotlar:** Rapor kesim zamanı, okunan satır sayıları, eksik alanlar.

### Yapay Zekâ Entegrasyonu Sınırları ve Güvenliği
- Yapay zekâya yalnızca filtrelenmiş JSON KPI özeti gönderilir; müşteri adları ve gizli maliyetler anonimleştirilebilir.
- Prompt şablonu katı kurallarla donatılmıştır: *"Verilen sayılar dışında sayı üretme, var olmayan kök neden uydurma, doğrudan aksiyon odaklı konuş."*
- API anahtarı girilmemişse, deterministik kural motoru şablon tabanlı (template-based) profesyonel Türkçe brifing metnini eksiksiz üretir.

---

## 8. GÜVENLİK, GİZLİLİK VE VERİ İZOLASYONU

1. **Formül Enjeksiyonu (CSV/Excel Formula Injection):** Kullanıcı yüklediği tablolardaki metin alanlarında `=cmd|`, `@SUM`, `-`, `+` gibi tehlikeli başlatıcılar varsa tırnak içine alınarak etkisizleştirilir.
2. **Girdi Doğrulama ve Boyut Sınırı:** Yüklenen dosyalar en fazla 50 MB olabilir; geçici dosyalar bellek içinde veya güvenli geçici dizinde işlenip derhal temizlenir.
3. **SQL Enjeksiyonu Koruması:** Doğrudan string birleştirme sorguları yasaktır; tüm sorgular SQLAlchemy ORM parametreli sorguları ile yürütülür.
4. **Hassas Veri Maskeleme:** Hata kayıtlarında veya log dosyalarında müşteri şifreleri, API anahtarları veya veritabanı bağlantı parolaları asla düz metin yazdırılmaz.
5. **Yerel Ağ ve CORS Güvenliği:** Backend yalnızca yerel `127.0.0.1` adresine bağlanır (veya yapılandırılmış yerel fabrika ağı IP'sine).

---

## 9. PROJE DOSYA VE DİZİN YAPISI

```
c:\SabahBrifingiAI\
│
├── backend/
│   ├── app/
│   │   ├── __init__.py
│   │   ├── main.py                  # FastAPI ana giriş noktası & static file serving
│   │   ├── core/                    # Konfigürasyon, güvenlik, logging
│   │   │   ├── __init__.py
│   │   │   ├── config.py
│   │   │   └── security.py
│   │   ├── models/                  # SQLAlchemy veritabanı tabloları
│   │   │   ├── __init__.py
│   │   │   ├── base.py
│   │   │   ├── production.py
│   │   │   ├── report.py
│   │   │   └── settings.py
│   │   ├── schemas/                 # Pydantic v2 veri şemaları (DTO)
│   │   │   ├── __init__.py
│   │   │   ├── upload.py
│   │   │   ├── kpi.py
│   │   │   └── report.py
│   │   ├── adapters/                # Veri kaynakları adaptörleri (Excel, CSV, ERP)
│   │   │   ├── __init__.py
│   │   │   ├── base.py              # BaseDataSourceAdapter soyut sınıfı
│   │   │   ├── excel_adapter.py     # Excel ve CSV okuyucu & normalizasyon
│   │   │   └── erp_mock.py          # Gelecek ERP entegrasyonu prototipi
│   │   ├── analytics/               # Deterministik hesaplama & kural motoru
│   │   │   ├── __init__.py
│   │   │   ├── kpi_engine.py        # Saf matematiksel KPI hesaplamaları
│   │   │   └── rules_engine.py      # Sapma tespiti, önceliklendirme ve uyarılar
│   │   ├── reporting/               # Sabah brifingi oluşturucu & AI katmanı
│   │   │   ├── __init__.py
│   │   │   ├── briefing_generator.py# 7 bölümlü rapor derleyici
│   │   │   ├── ai_assistant.py      # Opsiyonel LLM doğal dil entegrasyonu
│   │   │   └── pdf_exporter.py      # Yerel PDF çıktı motoru
│   │   └── api/                     # REST API Uç Noktaları
│   │       ├── __init__.py
│   │       ├── router.py
│   │       ├── upload.py
│   │       ├── reports.py
│   │       └── settings.py
│   ├── tests/                       # Otomatik pytest testleri
│   │   ├── __init__.py
│   │   ├── test_excel_adapter.py
│   │   ├── test_kpi_engine.py
│   │   ├── test_rules_engine.py
│   │   ├── test_briefing_generator.py
│   │   └── test_api_e2e.py
│   ├── requirements.txt             # Sabitlenmiş Python bağımlılıkları
│   └── .env.example
│
├── frontend/                        # React + TypeScript + Vite Dashboard
│   ├── src/
│   │   ├── assets/
│   │   ├── components/              # Yeniden kullanılabilir UI bileşenleri
│   │   │   ├── Header.tsx
│   │   │   ├── KpiCard.tsx
│   │   │   ├── ProductionChart.tsx
│   │   │   ├── DowntimePareto.tsx
│   │   │   ├── AlertsList.tsx
│   │   │   ├── PriorityActions.tsx
│   │   │   ├── OrderRiskTable.tsx
│   │   │   └── UploadModal.tsx
│   │   ├── pages/                   # Sayfalar
│   │   │   ├── Dashboard.tsx        # Günlük sabah brifingi ekranı
│   │   │   ├── History.tsx          # Geçmiş raporlar arşivi
│   │   │   ├── UploadWizard.tsx     # Veri yükleme ve sütun eşleme ekranı
│   │   │   └── SettingsPage.tsx     # Eşik değerleri ve sistem ayarları
│   │   ├── services/                # API istemcisi
│   │   │   └── api.ts
│   │   ├── types/                   # TypeScript arayüz tanımları
│   │   ├── App.tsx
│   │   ├── index.css                # Tailwind / Modern industrial dark theme
│   │   └── main.tsx
│   ├── package.json
│   ├── vite.config.ts
│   └── tsconfig.json
│
├── data/                            # Örnek ve yerel veriler
│   ├── sample/
│   │   ├── ornek_uretim_verisi.xlsx # Plastik Enjeksiyon & Talaşlı İmalat örneği
│   │   ├── ornek_durus_verisi.csv   # Duruş kayıtları örneği
│   │   └── ornek_siparis_verisi.csv # Sipariş ve termin verisi örneği
│   └── storage/                     # SQLite veritabanı ve yüklenen geçici dosyalar
│
├── docs/                            # Dokümantasyon
│   ├── technical_design_stage_0.md  # Bu tasarım dokümanı
│   ├── kurulum_ve_kullanim.md       # Windows son kullanıcı kılavuzu
│   └── erp_entegrasyon_rehberi.md   # İleride ERP adaptörü yazma kılavuzu
│
├── scripts/                         # Kolaylaştırma ve başlatma betikleri
│   ├── setup.bat                    # İlk kurulum (venv, pip, npm install & build)
│   ├── baslat.bat                   # Tek tıkla uygulamayı başlatma
│   └── test_calistir.bat            # Testleri tek tıkla koşturma
│
├── README.md
└── .gitignore
```

---

## 10. TEST VE KABUL STRATEJİSİ

Bölüm 16'daki tüm gereksinimleri karşılamak üzere `pytest` ile otomatik test paketi hazırlanacaktır:
1. **Veri Yükleme & Eşleme Testleri:**
   - Standart ve karmaşık Excel/CSV okuma.
   - Sütun eşleme (fuzzy matching) ve eksik sütun durumları.
   - Sayısal olmayan alanlar, geçersiz tarih formatları (`31/02/2026` vb.).
   - Mükerrer dosya ve satır engelleme.
2. **Matematiksel KPI Doğrulama Testleri:**
   - Planlanan üretim 0 iken sıfıra bölünme hatasının engellenmesi.
   - Fire adedi sağlam adetten büyük olduğunda anomali bayrağının açılması.
   - Negatif süre veya miktar tespiti.
   - Duruş kategorilerinin doğru toplam paydada hesaplanması.
3. **Kural & Sapma Motoru Testleri:**
   - Eşik altı üretimlerde `CRITICAL` uyarısı üretilmesi.
   - Tekrarlayan duruşların kronik arıza olarak raporlanması.
   - Vadesi geçmiş siparişlerin listelenmesi.
4. **Brifing ve Güvenlik Testleri:**
   - AI kapalıyken deterministik metin üretimi.
   - Formül enjeksiyonu temizliği (`=cmd|...`).
   - SQLite veritabanı bütünlüğü.

---

## 11. UYGULAMA PLANI (AŞAMA 1 — MVP İŞ SIRASI)

Aşama 1 geliştirmesi aşağıdaki sıralı adımlarla gerçekleştirilecektir:

- **Adım 1:** Temel dizin yapısı, bağımlılık dosyaları (`requirements.txt`, `package.json`), sanal ortam (venv) ve SQLite/SQLAlchemy modellerinin ayağa kaldırılması.
- **Adım 2:** Veri normalizasyon motoru (`BaseDataSourceAdapter`, `ExcelAdapter`) ve akıllı sütun eşleme katmanının kodlanması + birim testleri.
- **Adım 3:** Gerçekçi Türk KOBİ imalat verilerini (Plastik Enjeksiyon / Talaşlı İmalat) içeren zengin örnek Excel ve CSV dosyalarının üretilmesi.
- **Adım 4:** Deterministik KPI hesaplama motoru (`kpi_engine.py`) ve kural tabanlı uyarı sisteminin (`rules_engine.py`) yazılması + pytest doğrulama testleri.
- **Adım 5:** Sabah Brifingi rapor motorunun (`briefing_generator.py`) geliştirilmesi (7 ana bölüm, kural tabanlı yönetici özeti ve opsiyonel LLM desteği).
- **Adım 6:** FastAPI REST API uç noktalarının (`upload`, `reports`, `dashboard`, `settings`) tamamlanması ve uçtan uca testlerin yazılması.
- **Adım 7:** React + TypeScript + Vite ön yüzünün modern, endüstriyel, karanlık mod destekli yönetici paneli olarak tasarlanması; grafiklerin ve brifing kartlarının entegrasyonu.
- **Adım 8:** Windows için `setup.bat` ve `baslat.bat` çalıştırma betiklerinin hazırlanması, tüm testlerin çalıştırılıp Aşama 1 Sonuç Raporunun sunulması.
