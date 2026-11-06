# SabahBrifingiAI — Test Veri Paketi Manifestosu

Bu belge, SabahBrifingiAI şarküteri (perakende) ve üretim modüllerinin doğrulanabilir, tekrarlanabilir ve bağımsız biçimde test edilmesi amacıyla hazırlanan veri paketinin kaynaklarını, lisans durumlarını, veri şemalarını ve senaryo haritasını tanımlar.

---

## 1. Açık Veri Kaynakları İncelemesi ve Lisans Durumu

| Veri Kaynağı | URL | Lisans / Kullanım Şartı | Durum | Atıf / Not |
|---|---|---|---|---|
| **UCI AI4I 2020 Predictive Maintenance** | `https://archive.ics.uci.edu/dataset/601/ai4i+2020+predictive+maintenance+dataset` | Creative Commons Attribution 4.0 International (CC BY 4.0) | **İndirildi** (`data/test_data/raw/ai4i2020.csv`) | Matzka, S. (2020). Explainable Artificial Intelligence for Predictive Maintenance Applications. Endüstriyel makine duruş ve arıza desenleri (TWF, HDF, PWF, OSF, RNF) için kullanıldı. |
| **UCI Online Retail II** | `https://archive.ics.uci.edu/dataset/502/online+retail+ii` | Creative Commons Attribution 4.0 International (CC BY 4.0) | **İndirildi** (`data/test_data/raw/online_retail_sample.csv`) | Chen, D., Sain, S.L., & Guo, K. (2012). Gerçek perakende işlem sepeti, miktar dağılımı ve fiyat örüntüleri için kullanıldı. |
| **dunnhumby The Complete Journey** | `https://www.dunnhumby.com/source-files/` | Özel Akademik Lisans (Gated Form / Başvuru Şartı) | **Doğrulandı / İndirme Form Arkasında** | İlgili sayfa incelenmiş olup (`GatedForm-style__GatedFormTriggerWrapperStyled`) doğrudan ve otomatik halka açık indirme bağlantısı sunulmamakta, kurumsal/akademik kayıt formu doldurulması zorunlu tutulmaktadır. Sistem ilkesi gereği veriyi indirmiş gibi davranılmamış, sepet frekans örüntüleri UCI verileriyle modellenmiştir. |

---

## 2. Veri Şemaları

### 2.1. UCI AI4I 2020 Ham Şeması
- `UDI`: Kayıt no (1 - 10000)
- `Product ID`: Ürün kodu (L/M/H kalite sınıfı)
- `Type`: Makine varyantı (L=50%, M=30%, H=20%)
- `Air temperature [K]`: Ortam sıcaklığı (Kelvin)
- `Process temperature [K]`: Proses sıcaklığı (Kelvin)
- `Rotational speed [rpm]`: Devir hızı
- `Torque [Nm]`: Tork değeri
- `Tool wear [min]`: Takım aşınma süresi
- `Machine failure`: Genel arıza bayrağı (0 veya 1)
- `TWF`: Takım Aşınması Arızası (Tool Wear Failure)
- `HDF`: Isı Dağılımı Arızası (Heat Dissipation Failure)
- `PWF`: Güç / Voltaj Arızası (Power Failure)
- `OSF`: Aşırı Yük Arızası (Overstrain Failure)
- `RNF`: Rastgele Arıza (Random Failure)

### 2.2. UCI Online Retail II Ham Şeması
- `Invoice`: Fatura numarası (İptaller 'C' ile başlar)
- `StockCode`: Ürün stok kodu
- `Description`: Ürün adı/açıklaması
- `Quantity`: Satış adedi (İadeler negatif değer)
- `InvoiceDate`: Fatura tarih ve saati
- `Price`: Birim fiyat (£)
- `Customer ID`: Müşteri no
- `Country`: Ülke

---

## 3. Ortak Veri Modeli (Common Multi-Tenant Architecture)

SabahBrifingiAI test altyapısı aşağıdaki kurumsal varlıklar üzerinden çok kiracılı ve ilişkili çalışır:

```
[ Tenant: T-MFG (Akdeniz Süt & Gıda A.Ş.) ]
       │ (Hammadde, Reçete, Üretim Emri, Makine & Duruş)
       ▼
[ Ürün / Ambalaj Çıkışı ] ── (Tedarikçi İlişkisi) ──► [ Tenant: T-RET (Gurme Şarküteri A.Ş.) ]
                                                            │
                                                            ├─► Kadıköy Şubesi (Merkez)
                                                            ├─► Beşiktaş Şubesi
                                                            └─► Bakırköy Şubesi
                                                                  │
                                                                  └─► Parti / Lot (SKT, FEFO)
                                                                  └─► Satış & Fire Analizi
```

- **T-MFG (Üretim Kiracısı):** Peynir mayalama, vakum paketleme, pastırma fırınlama hatları. Reçeteler, sarfiyatlar, vardiyalar ve arızalar.
- **T-RET (Perakende Kiracısı):** 3 şube, 6 kategori (Peynir, Şarküteri, Meze, Zeytin, Süt, Paketli Ürünler), 15+ parti, 50+ satış işlemi, fire ve iadeler.
- **T-OTHER (İzole Test Kiracısı):** Veri tabanı ve API seviyesinde cross-tenant veri sızıntısı olmadığını kanıtlamak için kullanılan üçüncü şirket.

---

## 4. 20 Senaryo Kataloğu

1. **Normal Operasyon:** Standart satış, normal fire (%1-2), plan dahilinde üretim.
2. **Yüksek Satış:** Bayram/hafta sonu cirosu, şube hedef aşımı (>%120).
3. **Kritik Stok:** Minimum emniyet stok seviyesi altına düşen parti ve ürünler.
4. **Stok Fazlası:** Satış hızı düşük, devir hızı 45 günü aşan stok riski.
5. **SKT Yaklaşması:** 3-7 gün içinde miadı dolacak taze süt ve meze partileri.
6. **SKT Geçmesi:** Miadı dolmuş ve FEFO gereği satıştan derhal çekilmiş karantina partileri.
7. **Yüksek Fire:** Soğuk zincir veya kesim/hazırlık kaynaklı eşik üstü (%6) fire kaybı.
8. **Alış Maliyeti Artışı:** Tedarikçiden gelen çiğ süt/et zammı (%25 artış).
9. **Brüt Kâr Marjı Erimesi:** Alış zammına rağmen satış fiyatının güncellenmemesi sonucu marj çöküşü (%38 -> %19).
10. **Makine Arızası:** AI4I PWF/HDF eşleşmeli 120 dakikalık paketleme hattı duruşu.
11. **Kronik Duruş:** Vardiya boyunca 5-10 dakikalık tekrarlayan mikro duruşlar (toplam >75 dk).
12. **Hedef Altında Kalma:** Üretim gerçekleşme oranının %75'in altına düşmesi.
13. **Reçete/Sarfiyat Sapması:** Standart gramajın üzerinde hammadde tüketimi (%12 aşım).
14. **Yüksek Iskarta / Kalite Reddi:** Sızdırmazlık veya bakteri testini geçemeyen partilerin ıskartaya ayrılması.
15. **Sevkiyat Gecikmesi:** Şubelere sevkiyat termininin aşılması.
16. **Eksik / Gecikmiş ERP Verisi:** Eksik tutarlı veya zaman damgası düşmemiş ham kayıtların izolasyonu.
17. **Mükerrer Kayıt (Replay):** Aynı ERP işlem no veya fatura ID'sinin tekrar gelmesi durumunda idempotency koruması.
18. **Hatalı Tarih / Zaman:** Gelecek tarihli veya 1970 varsayılan hatalı zaman damgalarının reddi.
19. **Negatif Stok Oluşumu Koruması:** Fiziksel stoğu aşan düşüm veya kesim denemelerinin engellenmesi.
20. **Cross-Tenant Güvenlik İhlali:** T-RET kiracısının T-MFG verisini sorgulama denemesinde 403 Forbidden / Boş sonuç koruması.

---

## 5. Tekrar Üretilebilirlik

Veri paketi deterministik olarak sabit rastgelelik tohumu (`seed=42`) ve Python `Decimal` yüksek duyarlıklı sayısal motoru ile üretilir:
```bash
python scripts/generate_comprehensive_test_package.py
```
Test ve doğrulama koşusu için:
```bash
python scripts/verify_20_comprehensive_scenarios.py
pytest backend/tests/test_kpi_verification_suite.py -v
```

