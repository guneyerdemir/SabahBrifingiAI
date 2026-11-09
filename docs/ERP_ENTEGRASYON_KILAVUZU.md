# SABAH BRİFİNGİ AI — ERP VE VERİ ENTEGRASYON KILAVUZU
## Kurumsal Karar Destek Platformu Veri Protokolü ve Entegrasyon Standartları

---

## 1. TEMEL ENTEGRASYON PRENSİPLERİ VE HUKUKİ/TEKNİK SINIRLAR

SabahBrifingiAI, işletmelerin mevcut kurumsal kaynak planlama (ERP) ve ticari yazılımları üzerinde çalışan **salt-okunur (read-only) bir üst analitik ve karar destek katmanıdır**.

### ⚠️ Katı Entegrasyon Kuralları
1. **Sıfır Yazma Politikası (Zero Write-Back):**
   SabahBrifingiAI hiçbir ERP veritabanına doğrudan kayıt eklemez, kayıt güncellemez veya silmez (`INSERT`, `UPDATE`, `DELETE`, `TRUNCATE`, `DROP` kesinlikle engellenmiştir).
2. **Kasa / POS İşlemi Yapmaz:**
   Perakende modülü fiş kesmez, satış işlemi üretmez, kasa açmaz. Yalnızca ERP'de dünün gerçekleşmiş satış belgelerini özetler.
3. **Doğrudan Çekirdek Tablolara Değil, Salt-Okunur View'lara Bağlantı:**
   ERP'nin canlı operasyonel tablolarında kilitlenme (deadlock) veya performans kaybı yaşanmaması için, sorgular yalnızca onaylı SQL Görünümleri (Views) üzerinden çekilir.
4. **Tenant ve Şube İzolasyonu:**
   Her veri kaydı zorunlu bir `tenant_id` ve şube/tesis kodu (`branch_code` / `machine_code`) ile ilişkilendirilir. Çapraz veri karışımı kriptografik ve şema düzeyinde izole edilmiştir.

---

## 2. DESTEKLENEN ENTEGRASYON METOTLARI

SabahBrifingiAI üç esnek entegrasyon yöntemini destekler:

```
[ ERP / SQL Veritabanı ] ──(Salt-Okunur SQL View)───┐
                                                    │
[ Otomatik Klasör ] ──────(inbox/ SHA-256 Tarama)───┼──► [ Kanonik Normalizasyon ] ──► [ Deterministik KPI ] ──► [ Masaüstü Yönetici Paneli ]
                                                    │
[ Manuel Yükleme ] ───────(.xlsx / .csv Dosyası)───┘
```

---

## 3. MODÜL KANONİK VERİ ŞEMALARI

### 3.1 ŞARKÜTERİ VE PERAKENDE MODÜLÜ (Format: `T-RET`)

Perakende ve şarküteri mağazalarından alınacak verilerin kanonik şeması aşağıda tanımlanmıştır:

#### A. Günlük Şube Satış & Ciro Verisi (`retail_sales_records`)
| Sütun Adı | Veri Tipi | Zorunlu? | Açıklama ve Örnek Değer |
| :--- | :--- | :---: | :--- |
| `record_date` | Date (YYYY-AA-GG) | Evet | Satışın gerçekleştiği tarih (`2026-11-08`) |
| `branch_code` | String | Evet | ERP şube kodu (`SUB-01`, `KADIKOY`) |
| `branch_name` | String | Evet | ERP şube adı (`Kadıköy Şubesi`) |
| `turnover` | Float / Decimal | Evet | Gerçekleşen net ciro (`125450.50`) |
| `target_turnover` | Float / Decimal | Hayır | Şubenin o günkü ciro hedefi (`130000.00`) |
| `gross_profit` | Float / Decimal | Hayır | Brüt kâr tutarı (`38400.00`) |
| `transaction_count`| Integer | Hayır | ERP kaynaklı satış belgesi sayısı (`412`) |
| `customer_count` | Integer | Hayır | Müşteri adedi (`395`) |

#### B. Stok ve SKT (Son Tüketim Tarihi) Radarı (`retail_inventory_records`)
| Sütun Adı | Veri Tipi | Zorunlu? | Açıklama ve Örnek Değer |
| :--- | :--- | :---: | :--- |
| `record_date` | Date (YYYY-AA-GG) | Evet | Envanter snapshot tarihi (`2026-11-08`) |
| `branch_code` | String | Evet | İlgili şube kodu (`SUB-01`) |
| `product_code` | String | Evet | ERP ürün barkodu/stok kodu (`STK-00123`) |
| `product_name` | String | Evet | Ürün adı (`Eski Kaşar Peyniri 500g`) |
| `category` | String | Evet | Kategori (`Süt & Peynir`, `Şarküteri`, `Et`) |
| `current_stock` | Float / Decimal | Evet | Mevcut stok miktarı (`45.5`) |
| `unit` | String | Evet | Birim (`KG`, `ADET`, `PAKET`) |
| `min_stock` | Float / Decimal | Hayır | Kritik stok uyarı eşiği (`10.0`) |
| `expiry_date` | Date (YYYY-AA-GG) | Hayır | Ürünün son tüketim tarihi (`2026-11-15`) |
| `spoilage_qty` | Float / Decimal | Hayır | Günlük fire / zayiat miktarı (`1.2`) |
| `spoilage_cost` | Float / Decimal | Hayır | Günlük fire maliyeti (`340.00`) |

---

### 3.2 İMALAT VE ÜRETİM MODÜLÜ (Format: `T-MFG`)

Fabrika ve atölyeler için üretim takip şeması aşağıda belirtilmiştir:

#### A. Üretim ve Duruş Takibi (`production_logs`)
| Sütun Adı | Veri Tipi | Zorunlu? | Açıklama ve Örnek Değer |
| :--- | :--- | :---: | :--- |
| `record_date` | Date (YYYY-AA-GG) | Evet | Üretim tarihi (`2026-11-08`) |
| `machine_code` | String | Evet | Makine veya hat kodu (`CNC-01`, `PRES-03`) |
| `shift` | String / Integer | Evet | Vardiya bilgisi (`1`, `2`, `3` veya `Gündüz`) |
| `operator_name` | String | Hayır | Vardiya operatörü (`Ahmet Yılmaz`) |
| `product_code` | String | Evet | Üretilen mamul kodu (`PRD-998`) |
| `product_name` | String | Evet | Mamul adı (`Gövde Kapağı Alüminyum`) |
| `planned_qty` | Float / Integer | Evet | Vardiya planı (`1200`) |
| `actual_qty` | Float / Integer | Evet | Gerçekleşen net üretim (`1140`) |
| `scrap_qty` | Float / Integer | Evet | Hatalı / ıskarta ürün adedi (`35`) |
| `standard_cycle_time` | Float | Hayır | Parça başı standart çevrim süresi sn (`4.5`) |
| `operating_minutes` | Float | Evet | Fiili çalışma süresi dakika (`420.0`) |
| `planned_minutes` | Float | Evet | Planlanan brüt çalışma dakika (`480.0`) |
| `downtime_minutes` | Float | Evet | Toplam plansız duruş dakika (`45.0`) |
| `downtime_reason` | String | Hayır | Duruş kategorisi (`AI4I Standartları`) |

#### B. Reçete ve Standart Sarfiyat Sapması
- `standard_consumption_qty`: Üretilen net sağlam parça için teorik reçete sarfiyatı.
- `actual_consumption_qty`: Depodan fiilen harcanan hammadde miktarı.
- **Sapma Oranı:** `((Fiili - Standart) / Standart) * 100` formülüyle %10 eşiğini aştığında otomatik kritik hammadde israf alarmı tetiklenir.

#### C. AI4I Duruş Kategorizasyon Standartları
Sistem, makine arızalarını aşağıdaki endüstri standardı kategorilerde izler:
- `Power Failure (Güç/Elektrik Kesintisi)`
- `Tool Wear Failure (Takım/Bıçak Aşınması)`
- `Overstrain Failure (Aşırı Yükleme/Sıkışma)`
- `Heat Dissipation Failure (Isı Dağılımı/Soğutma Arızası)`
- `Random Failures (Rastgele Mekanik/Pnömatik Arızalar)`

---

## 4. BİRİM DÖNÜŞÜMLERİ VE HASSASİYET KURALLARI

1. **Ağırlık ve Hacim Standartları:**
   - `GR` -> `KG`: Sistem 1.000 gr'ı otomatik olarak 1,000 kg'a dönüştürür.
   - `ADET` / `PAKET` / `KOLİ`: Koli çarpanı tanımlanmışsa koli adetleri birim adede dönüştürülür.
2. **Finansal Hassasiyet:**
   - Tüm ciro, maliyet ve kâr tutarları Türk Lirası cinsinden 2 ondalık basamak hassasiyetle saklanır (`Decimal(12, 2)`).
   - Ekranda ve PDF çıktılarında standart kurumsal Türk Lirası biçimi uygulanır: `125.450,50 TL`.
3. **Mükerrer Kayıt Engelleme (Idempotency):**
   - Dosya yüklemelerinde SHA-256 sağlama toplamı kaydedilir (`UploadBatch.file_hash`).
   - Aynı dosya veya aynı tarih-şube-makine anahtarı tekrar yüklendiğinde mükerrer satır eklenmez, kayıtlar kontrollü güncellenir veya kullanıcı uyarılır.

---

## 5. ÖRNEK GÜVENLİ SQL VIEW TANIMLARI (LOGO / MİKRO / MSSQL)

### Perakende Şube Ciro View (`vw_SabahBrifingi_PerakendeCiro`)
```sql
CREATE VIEW vw_SabahBrifingi_PerakendeCiro AS
SELECT 
    CONVERT(DATE, INVOICE_DATE) AS record_date,
    BRANCH_CODE AS branch_code,
    BRANCH_NAME AS branch_name,
    SUM(NET_TOTAL) AS turnover,
    ISNULL(TARGET_TOTAL, 0) AS target_turnover,
    SUM(GROSS_PROFIT) AS gross_profit,
    COUNT(DISTINCT DOC_NUMBER) AS transaction_count
FROM ERP_SALES_INVOICES WITH (NOLOCK)
WHERE CANCELLED = 0
GROUP BY CONVERT(DATE, INVOICE_DATE), BRANCH_CODE, BRANCH_NAME, TARGET_TOTAL;
```

### İmalat Üretim & Duruş View (`vw_SabahBrifingi_ImalatTakip`)
```sql
CREATE VIEW vw_SabahBrifingi_ImalatTakip AS
SELECT 
    CONVERT(DATE, WORK_DATE) AS record_date,
    MACHINE_CODE AS machine_code,
    SHIFT_ID AS shift,
    OPERATOR_NAME AS operator_name,
    ITEM_CODE AS product_code,
    ITEM_NAME AS product_name,
    PLANNED_QTY AS planned_qty,
    PRODUCED_QTY AS actual_qty,
    SCRAP_QTY AS scrap_qty,
    PLANNED_MINUTES AS planned_minutes,
    ACTIVE_MINUTES AS operating_minutes,
    DOWNTIME_MINUTES AS downtime_minutes,
    DOWNTIME_REASON AS downtime_reason
FROM ERP_PRODUCTION_ORDERS WITH (NOLOCK)
WHERE STATUS = 'COMPLETED';
```
*(ERP kullanıcısına yalnızca bu view'lar üzerinde `GRANT SELECT` yetkisi verilmelidir).*

