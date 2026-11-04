"""
SabahBrifingiAI Retail Edition — Canlı SQLite Veritabanı Tohumlama Scripti
Sabah brifingi, masaüstü GUI ve API'nin gerçek verilerle çalışması için
Tenant, Şubeler, Kategoriler, Ürünler, Partiler ve Satış/Fire/Mal Kabul hareketlerini yükler.
"""

import sys
from pathlib import Path
from decimal import Decimal
from datetime import date, datetime, timedelta
import random

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.app.models.base import Base, engine, SessionLocal
from backend.app.models.retail import (
    RetailTenant, Branch, VatRate, ProductCategory, Product, ProductBatch,
    InventoryMovement, SalesTransaction, SalesItem, SalesItemBatchAllocation,
    SpoilageRecord, CuttingAndPrepLog, StockTransfer, StockTransferItem
)
from backend.app.adapters.retail_excel_adapter import RetailExcelAdapter
from scripts.generate_retail_sample_data import CATEGORIES, PRODUCTS_DATA

def seed_retail_db():
    print("Veritabanı tabloları doğrulanıyor...")
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()

    try:
        # 1. Tenant
        tenant = db.query(RetailTenant).filter_by(code="LEZZET_SAR").first()
        if not tenant:
            tenant = RetailTenant(
                code="LEZZET_SAR",
                name="Lezzet Şarküteri Gıda Tic. A.Ş.",
                tax_number="1234567890"
            )
            db.add(tenant)
            db.flush()
            print(f"[+] Tenant oluşturuldu: {tenant.name}")

        # 2. KDV Oranları
        vat_rates = {}
        for name, rate, desc in [
            ("Temel Gıda (%1)", Decimal("0.0100"), "Temel Gıda"),
            ("İşlenmiş Gıda (%10)", Decimal("0.1000"), "Şarküteri"),
            ("Genel KDV (%20)", Decimal("0.2000"), "Genel")
        ]:
            vr = db.query(VatRate).filter_by(name=name).first()
            if not vr:
                vr = VatRate(name=name, rate=rate)
                db.add(vr)
                db.flush()
            vat_rates[name] = vr

        # 3. Şubeler
        branch_configs = [
            ("KADIKOY", "Kadıköy Şubesi", Decimal("45000.00")),
            ("BESIKTAS", "Beşiktaş Şubesi", Decimal("35000.00")),
            ("BAKIRKOY", "Bakırköy Şubesi", Decimal("40000.00"))
        ]
        branches = {}
        for code, name, target in branch_configs:
            br = db.query(Branch).filter_by(tenant_id=tenant.id, code=code).first()
            if not br:
                br = Branch(
                    tenant_id=tenant.id,
                    code=code,
                    name=name,
                    city="İstanbul",
                    target_daily_turnover=target,
                    last_sync_at=datetime.utcnow() - timedelta(minutes=random.randint(5, 45))
                )
                db.add(br)
                db.flush()
                print(f"[+] Şube oluşturuldu: {name}")
            branches[code] = br

        # 4. Kategoriler
        categories = {}
        for code, name in CATEGORIES.items():
            cat = db.query(ProductCategory).filter_by(tenant_id=tenant.id, code=code).first()
            if not cat:
                cat = ProductCategory(tenant_id=tenant.id, code=code, name=name)
                db.add(cat)
                db.flush()
            categories[code] = cat

        # 5. Ürünler ve Partiler
        today = date.today()
        prod_count = 0
        batch_count = 0

        for cat_code, barcode, sku, name, unit, is_weighted, shelf_days, cost_str, price_str in PRODUCTS_DATA:
            p = db.query(Product).filter_by(tenant_id=tenant.id, sku_code=sku).first()
            cost = Decimal(cost_str)
            price = Decimal(price_str)
            vat = vat_rates["İşlenmiş Gıda (%10)"]

            if not p:
                p = Product(
                    tenant_id=tenant.id,
                    category_id=categories[cat_code].id,
                    vat_rate_id=vat.id,
                    sku_code=sku,
                    barcode=barcode,
                    name=name,
                    unit=unit,
                    is_weighted=is_weighted,
                    shelf_life_days=shelf_days,
                    min_stock_level=Decimal("10.000") if is_weighted else Decimal("15.000")
                )
                db.add(p)
                db.flush()
                prod_count += 1

            # Her şube için 1-2 parti oluştur
            for br_code, branch in branches.items():
                existing_batch = db.query(ProductBatch).filter_by(
                    tenant_id=tenant.id, branch_id=branch.id, product_id=p.id
                ).first()

                if not existing_batch:
                    # 1. Normal parti (SKT: shelf_days sonra)
                    batch1 = ProductBatch(
                        tenant_id=tenant.id,
                        branch_id=branch.id,
                        product_id=p.id,
                        batch_code=f"LOT-{p.sku_code}-{branch.code}-01",
                        initial_quantity=Decimal("45.000"),
                        current_quantity=Decimal("35.000"),
                        unit_cost_ex_vat=cost,
                        expiration_date=today + timedelta(days=shelf_days),
                        is_active=True
                    )
                    db.add(batch1)
                    db.flush()

                    # İlk stok girişi hareketi
                    mv1 = InventoryMovement(
                        tenant_id=tenant.id,
                        branch_id=branch.id,
                        product_id=p.id,
                        batch_id=batch1.id,
                        movement_type="GOODS_RECEIPT",
                        quantity_in=Decimal("45.000"),
                        base_unit=p.unit,
                        unit_cost=cost,
                        total_cost=cost * Decimal("45.000"),
                        source_type="INITIAL_SEED",
                        source_id="INITIAL_SEED",
                        created_by="system_seed"
                    )
                    db.add(mv1)
                    batch_count += 1

                    # Bazı ürünlere SKT'si yaklaşan kritik parti ekle (radar testi için)
                    if "KASAR" in sku or "EZINE" in sku or "SUCUK" in sku:
                        batch_risk = ProductBatch(
                            tenant_id=tenant.id,
                            branch_id=branch.id,
                            product_id=p.id,
                            batch_code=f"LOT-{p.sku_code}-{branch.code}-EXP",
                            initial_quantity=Decimal("15.000"),
                            current_quantity=Decimal("8.500"),
                            unit_cost_ex_vat=cost,
                            expiration_date=today + timedelta(days=random.randint(1, 4)),
                            is_active=True
                        )
                        db.add(batch_risk)
                        db.flush()
                        mv2 = InventoryMovement(
                            tenant_id=tenant.id,
                            branch_id=branch.id,
                            product_id=p.id,
                            batch_id=batch_risk.id,
                            movement_type="GOODS_RECEIPT",
                            quantity_in=Decimal("15.000"),
                            base_unit=p.unit,
                            unit_cost=cost,
                            total_cost=cost * Decimal("15.000"),
                            source_type="INITIAL_SEED_RISK",
                            source_id="INITIAL_SEED_RISK",
                            created_by="system_seed"
                        )
                        db.add(mv2)
                        batch_count += 1

        db.commit()
        print(f"[+] {prod_count} yeni ürün eklendi.")
        print(f"[+] Toplam {batch_count} stok partisi oluşturuldu.")

        # 6. Örnek Excel Satışlarını İçeri Aktar
        sample_dir = ROOT / "data" / "sample" / "retail"
        kadikoy_file = sample_dir / "gunluk_satislar_kadikoy.xlsx"
        besiktas_file = sample_dir / "gunluk_satislar_besiktas.csv"
        bakirkoy_file = sample_dir / "gunluk_satislar_bakirkoy.xlsx"
        fire_file = sample_dir / "gunluk_fire_kayitlari.xlsx"

        if kadikoy_file.exists():
            parsed_kdk = RetailExcelAdapter.parse_and_validate(kadikoy_file)
            res_kdk = RetailExcelAdapter.commit_to_database(
                db, parsed_kdk, tenant.id, branches["KADIKOY"].id, imported_by="seeder"
            )
            print(f"[+] Kadıköy Excel Satış Aktarımı: {res_kdk['committed_receipts_count']} fiş kaydedildi.")

        if besiktas_file.exists():
            parsed_bes = RetailExcelAdapter.parse_and_validate(besiktas_file)
            res_bes = RetailExcelAdapter.commit_to_database(
                db, parsed_bes, tenant.id, branches["BESIKTAS"].id, imported_by="seeder"
            )
            print(f"[+] Beşiktaş CSV Satış Aktarımı: {res_bes['committed_receipts_count']} fiş kaydedildi.")

        if bakirkoy_file.exists():
            parsed_bak = RetailExcelAdapter.parse_and_validate(bakirkoy_file)
            res_bak = RetailExcelAdapter.commit_to_database(
                db, parsed_bak, tenant.id, branches["BAKIRKOY"].id, imported_by="seeder"
            )
            print(f"[+] Bakırköy Excel Satış Aktarımı: {res_bak['committed_receipts_count']} fiş kaydedildi.")

        # 7. Örnek Fire Kayıtlarını Yükle
        if fire_file.exists():
            import pandas as pd
            df_fire = pd.read_excel(fire_file)
            fire_count = 0
            for _, r in df_fire.iterrows():
                br = db.query(Branch).filter_by(tenant_id=tenant.id, name=r["sube_adi"]).first()
                p = db.query(Product).filter_by(tenant_id=tenant.id, barcode=str(r["barkod"])).first()
                if br and p:
                    # Uygun bir parti bul
                    batch = db.query(ProductBatch).filter_by(
                        tenant_id=tenant.id, branch_id=br.id, product_id=p.id
                    ).first()
                    if batch:
                        qty = Decimal(str(r["miktar"]))
                        cost = Decimal(str(r["birim_maliyet"]))
                        tot = Decimal(str(r["toplam_tutar"]))

                        sp = SpoilageRecord(
                            tenant_id=tenant.id,
                            branch_id=br.id,
                            product_id=p.id,
                            batch_id=batch.id,
                            reason=r["fire_nedeni"],
                            quantity=qty,
                            base_unit=p.unit,
                            unit_cost=cost,
                            total_loss_cost=tot,
                            recorded_by=r.get("sorumlu_personel", "Reyon Sorumlusu"),
                            notes=r.get("aciklama", ""),
                            spoilage_date=datetime.strptime(str(r["tarih"])[:10], "%Y-%m-%d").date()
                        )
                        db.add(sp)
                        db.flush()

                        # Stoktan düş
                        batch.current_quantity = max(Decimal("0.000"), batch.current_quantity - qty)
                        mv = InventoryMovement(
                            tenant_id=tenant.id,
                            branch_id=br.id,
                            product_id=p.id,
                            batch_id=batch.id,
                            movement_type="SPOILAGE",
                            quantity_out=qty,
                            base_unit=p.unit,
                            unit_cost=cost,
                            total_cost=tot,
                            source_type="SPOILAGE",
                            source_id=sp.id,
                            created_by="seeder"
                        )
                        db.add(mv)
                        fire_count += 1
            db.commit()
            print(f"[+] {fire_count} adet fire kaydı işlendi.")

        print("\n[OK] Veritabanı tohumlama tamamlandı!")

    except Exception as e:
        db.rollback()
        print(f"HATA: Tohumlama başarısız: {e}")
        raise
    finally:
        db.close()

if __name__ == "__main__":
    seed_retail_db()
