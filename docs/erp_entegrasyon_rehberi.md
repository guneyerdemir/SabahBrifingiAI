# ERP ENTEGRASYON REHBERİ (AŞAMA 2 VE 3 İÇİN)
## Sabah Brifingi AI — Veri Adaptörü Geliştirme Kılavuzu

---

## 1. MİMARİ YAKLAŞIM
Sabah Brifingi AI, tüm veri kaynaklarını ortak bir soyutlama üzerinden okur:
`backend/app/adapters/base.py` dosyasında tanımlanan `BaseDataSourceAdapter` arayüzü.

Aşama 1'de bu arayüz `ExcelAdapter` tarafından uygulanmıştır. Aşama 2'de Logo, Mikro, Netsis, SAP veya özel MS SQL/PostgreSQL veritabanları için yeni adaptörler eklenecektir.

---

## 2. GÜVENLİK VE ENTEGRASYON İLKELERİ

1. **Salt Okunur (Read-Only) Zorunluluğu:**
   ERP veritabanına bağlanacak veritabanı kullanıcısına **yalnızca `SELECT` yetkisi** verilmelidir. `INSERT`, `UPDATE`, `DELETE` veya `ALTER` yetkileri kesinlikle yasaklanmalıdır.
2. **Doğrudan Tablolara Değil, Özel Görünümlere (SQL Views) Bağlantı:**
   ERP çekirdek tablolarındaki karmaşık ilişkilere doğrudan sorgu atmak yerine, fabrika IT ekibi veya ERP danışmanı tarafından hazırlanmış optimize SQL View'lar kullanılmalıdır:
   - `vw_SabahBrifingi_Uretim`
   - `vw_SabahBrifingi_Duruslar`
   - `vw_SabahBrifingi_Siparisler`
3. **Parametreli ve Sınırlı Sorgular:**
   Tüm sorgular tarih parametresiyle filtrelenmeli (`WHERE UretimTarihi = :target_date`), `TIMEOUT` (örn: 15 sn) ve kayıt sınırı konulmalıdır.
4. **Kimlik Bilgisi Güvenliği:**
   ERP bağlantı şifreleri kaynak kodda saklanmaz; yerel `.env` dosyası veya Windows Credential Manager üzerinden şifreli okunur.

---

## 3. ÖRNEK ERP ADAPTÖRÜ ŞABLONU (MSSQL / Logo Örneği)

```python
from typing import Dict, Any, List
from datetime import date
from sqlalchemy import create_engine, text
from backend.app.adapters.base import BaseDataSourceAdapter

class LogoErpAdapter(BaseDataSourceAdapter):
    """
    Logo Tiger / GO ERP sistemleri için salt-okunur SQL View adaptörü.
    """
    def __init__(self, connection_string: str):
        # Örnek: "mssql+pyodbc://readonly_user:password@192.168.1.100/LOGO_DB?driver=ODBC+Driver+17+for+SQL+Server"
        self.engine = create_engine(connection_string, echo=False, pool_timeout=15)
        
    def test_connection(self) -> bool:
        """Bağlantıyı doğrular."""
        try:
            with self.engine.connect() as conn:
                res = conn.execute(text("SELECT 1")).scalar()
                return res == 1
        except Exception:
            return False

    def inspect(self) -> Dict[str, Any]:
        """ERP view şemasını keşfeder."""
        return {
            "source_type": "LOGO_ERP",
            "supported_views": ["vw_SabahBrifingi_Uretim", "vw_SabahBrifingi_Duruslar"],
            "status": "READY"
        }

    def extract_and_normalize(self, target_date: date) -> Dict[str, Any]:
        """Belirtilen günün verilerini salt okunur çeker ve standart formata normalize eder."""
        query = text("""
            SELECT 
                Tarih AS record_date,
                Vardiya AS shift,
                MakineKodu AS machine_code,
                UrunKodu AS product_code,
                UrunAdi AS product_name,
                PlanlananAdet AS planned_qty,
                GerceklesenAdet AS actual_qty,
                FireAdedi AS scrap_qty
            FROM vw_SabahBrifingi_Uretim
            WHERE Tarih = :d
        """)
        
        with self.engine.connect() as conn:
            rows = conn.execute(query, {"d": target_date}).mappings().all()
            
        # Standardize kayıtlara dönüştür
        return {
            "valid_rows": len(rows),
            "records": [dict(r) for r in rows]
        }
```

---

## 4. DESTEKLENEN ERP SİSTEMLERİ VE BAĞLANTI TÜRLERİ

| ERP Sistemi | Önerilen Yöntem | Gerekli Protokol / Sürücü |
| :--- | :--- | :--- |
| **Logo Tiger / GO** | Salt-Okunur MS SQL View | ODBC Driver 17 / 18 for SQL Server (Port 1433) |
| **Mikro v16 / v17** | Salt-Okunur MS SQL View | pyodbc / MS SQL Server Driver |
| **Netsis** | Salt-Okunur SQL View veya Netsis REST API | MS SQL veya Netsis B2B REST |
| **Özel ERP / MES** | REST API veya CSV Dışa Aktarımı | JSON API / Sıkılaştırılmış Yerel Klasör İzleyici |
