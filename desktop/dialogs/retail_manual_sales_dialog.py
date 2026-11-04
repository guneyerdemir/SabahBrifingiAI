"""
SabahBrifingiAI Retail Edition — Masaüstü Manuel Satış Giriş Diyaloğu (PySide6)
İnternet kesintisinde veya POS arızasında kasiyerin yerel satış kaydı yapmasını sağlar.
"""

from decimal import Decimal
from datetime import datetime
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QComboBox, QTableWidget, QTableWidgetItem,
    QMessageBox, QHeaderView, QDoubleSpinBox
)
from PySide6.QtCore import Qt, Signal
from backend.app.models.base import SessionLocal
from backend.app.models.retail import RetailTenant, Branch, Product, ProductBatch, SalesTransaction, SalesItem
from backend.app.analytics.retail_kpi_engine import allocate_sales_item_fefo
from backend.app.core.types import UnitConverter
import uuid


class RetailManualSalesDialog(QDialog):
    sales_saved = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("🛒 Şarküteri Hızlı Satış / Fiş Girişi")
        self.resize(750, 520)
        self.setStyleSheet("""
            QDialog {
                background-color: #0f172a;
                color: #f8fafc;
                font-family: 'Segoe UI', sans-serif;
            }
            QLabel {
                color: #cbd5e1;
                font-size: 12px;
                font-weight: 500;
            }
            QLineEdit, QComboBox, QDoubleSpinBox {
                background-color: #1e293b;
                border: 1px solid #334155;
                border-radius: 6px;
                padding: 6px 10px;
                color: #ffffff;
                font-size: 13px;
            }
            QLineEdit:focus, QComboBox:focus, QDoubleSpinBox:focus {
                border-color: #3b82f6;
            }
            QTableWidget {
                background-color: #1e293b;
                border: 1px solid #334155;
                border-radius: 8px;
                gridline-color: #334155;
                color: #ffffff;
            }
            QHeaderView::section {
                background-color: #0f172a;
                color: #94a3b8;
                padding: 6px;
                border: none;
                font-weight: 700;
            }
            QPushButton {
                border-radius: 6px;
                padding: 8px 16px;
                font-weight: 600;
                font-size: 13px;
            }
            QPushButton#btnPrimary {
                background-color: #2563eb;
                color: #ffffff;
                border: none;
            }
            QPushButton#btnPrimary:hover {
                background-color: #1d4ed8;
            }
            QPushButton#btnSuccess {
                background-color: #16a34a;
                color: #ffffff;
                border: none;
            }
            QPushButton#btnSuccess:hover {
                background-color: #15803d;
            }
            QPushButton#btnDanger {
                background-color: #dc2626;
                color: #ffffff;
                border: none;
            }
        """)

        self.cart_items = []
        self._init_ui()
        self._load_branches()
        self._load_products()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(14)

        # 1. Başlık ve Şube Seçimi
        top_bar = QHBoxLayout()
        title = QLabel("🛒 Manuel Satış ve Fiş Kesme")
        title.setStyleSheet("font-size: 16px; font-weight: 800; color: #ffffff;")
        top_bar.addWidget(title)
        top_bar.addStretch()

        top_bar.addWidget(QLabel("Şube:"))
        self.branch_combo = QComboBox()
        self.branch_combo.setMinimumWidth(180)
        top_bar.addWidget(self.branch_combo)

        top_bar.addWidget(QLabel("Kasiyer:"))
        self.cashier_input = QLineEdit("Kasiyer_1")
        self.cashier_input.setMaximumWidth(120)
        top_bar.addWidget(self.cashier_input)

        layout.addLayout(top_bar)

        # 2. Ürün Ekleme Satırı
        add_bar = QHBoxLayout()
        add_bar.setSpacing(8)

        self.prod_combo = QComboBox()
        self.prod_combo.setMinimumWidth(240)
        self.prod_combo.currentIndexChanged.connect(self._on_product_selected)

        self.qty_spin = QDoubleSpinBox()
        self.qty_spin.setRange(0.001, 9999.000)
        self.qty_spin.setDecimals(3)
        self.qty_spin.setValue(1.000)
        self.qty_spin.setPrefix("Miktar: ")

        self.price_spin = QDoubleSpinBox()
        self.price_spin.setRange(0.01, 99999.00)
        self.price_spin.setDecimals(2)
        self.price_spin.setValue(0.00)
        self.price_spin.setPrefix("Birim Fiyat ₺: ")

        add_btn = QPushButton("+ Sepete Ekle")
        add_btn.setObjectName("btnPrimary")
        add_btn.setCursor(Qt.PointingHandCursor)
        add_btn.clicked.connect(self._add_to_cart)

        add_bar.addWidget(QLabel("Ürün:"))
        add_bar.addWidget(self.prod_combo)
        add_bar.addWidget(self.qty_spin)
        add_bar.addWidget(self.price_spin)
        add_bar.addWidget(add_btn)

        layout.addLayout(add_bar)

        # 3. Sepet Tablosu
        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["Barkod", "Ürün Adı", "Miktar", "Birim", "Birim Fiyat (₺)", "Satır Toplamı (₺)"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        layout.addWidget(self.table)

        # 4. Alt Toplam ve Kaydet
        bottom_bar = QHBoxLayout()
        clear_btn = QPushButton("Sepeti Temizle")
        clear_btn.setObjectName("btnDanger")
        clear_btn.clicked.connect(self._clear_cart)
        bottom_bar.addWidget(clear_btn)

        bottom_bar.addStretch()

        self.total_lbl = QLabel("Toplam Tutar: ₺ 0,00")
        self.total_lbl.setStyleSheet("font-size: 16px; font-weight: 800; color: #34d399; margin-right: 15px;")
        bottom_bar.addWidget(self.total_lbl)

        save_btn = QPushButton("💾 Fişi Kes ve FEFO Stoktan Düş")
        save_btn.setObjectName("btnSuccess")
        save_btn.setCursor(Qt.PointingHandCursor)
        save_btn.clicked.connect(self._save_transaction)
        bottom_bar.addWidget(save_btn)

        layout.addLayout(bottom_bar)

    def _load_branches(self):
        db = SessionLocal()
        try:
            branches = db.query(Branch).filter(Branch.is_active == True).order_by(Branch.name.asc()).all()
            for b in branches:
                self.branch_combo.addItem(b.name, b.id)
        finally:
            db.close()

    def _load_products(self):
        db = SessionLocal()
        try:
            products = db.query(Product).filter(Product.is_active == True).order_by(Product.name.asc()).all()
            self.products_map = {}
            for p in products:
                label = f"{p.name} ({p.unit}) - {p.barcode}"
                self.prod_combo.addItem(label, p.id)
                self.products_map[p.id] = p
        finally:
            db.close()

    def _on_product_selected(self, index: int):
        prod_id = self.prod_combo.currentData()
        if prod_id in self.products_map:
            p = self.products_map[prod_id]
            self.price_spin.setValue(float(p.default_sale_price) if p.default_sale_price else 250.00)
            if p.unit == "ADET":
                self.qty_spin.setDecimals(0)
                self.qty_spin.setSingleStep(1.0)
            else:
                self.qty_spin.setDecimals(3)
                self.qty_spin.setSingleStep(0.250)

    def _add_to_cart(self):
        prod_id = self.prod_combo.currentData()
        if not prod_id:
            return
        p = self.products_map[prod_id]
        qty = Decimal(str(self.qty_spin.value()))
        price = Decimal(str(self.price_spin.value()))
        line_total = UnitConverter.round_currency(qty * price)

        self.cart_items.append({
            "product_id": p.id,
            "barcode": p.barcode,
            "name": p.name,
            "unit": p.unit,
            "quantity": qty,
            "unit_price": price,
            "line_total": line_total
        })

        self._refresh_table()

    def _refresh_table(self):
        self.table.setRowCount(len(self.cart_items))
        total = Decimal("0.00")
        for row, it in enumerate(self.cart_items):
            self.table.setItem(row, 0, QTableWidgetItem(it["barcode"]))
            self.table.setItem(row, 1, QTableWidgetItem(it["name"]))
            self.table.setItem(row, 2, QTableWidgetItem(str(it["quantity"])))
            self.table.setItem(row, 3, QTableWidgetItem(it["unit"]))
            self.table.setItem(row, 4, QTableWidgetItem(f"₺ {it['unit_price']:,.2f}"))
            self.table.setItem(row, 5, QTableWidgetItem(f"₺ {it['line_total']:,.2f}"))
            total += it["line_total"]
        self.total_lbl.setText(f"Toplam Tutar: ₺ {total:,.2f}".replace(",", "X").replace(".", ",").replace("X", "."))

    def _clear_cart(self):
        self.cart_items.clear()
        self._refresh_table()

    def _save_transaction(self):
        if not self.cart_items:
            QMessageBox.warning(self, "Uyarı", "Sepette henüz ürün bulunmamaktadır.")
            return

        branch_id = self.branch_combo.currentData()
        cashier = self.cashier_input.text().strip() or "Kasiyer_1"
        receipt_no = f"MAN-{datetime.now().strftime('%Y%m%d%H%M%S')}"

        db = SessionLocal()
        try:
            tenant = db.query(RetailTenant).first()
            if not tenant:
                raise ValueError("Tenant bulunamadı.")

            tx_gross = sum((it["line_total"] for it in self.cart_items), Decimal("0.00"))
            tx_uuid = str(uuid.uuid4())

            tx = SalesTransaction(
                tenant_id=tenant.id,
                branch_id=branch_id,
                receipt_no=receipt_no,
                transaction_uuid=tx_uuid,
                cashier_id=cashier,
                payment_method="CASH",
                gross_amount=tx_gross,
                discount_amount=Decimal("0.00"),
                net_amount_ex_vat=UnitConverter.round_currency(tx_gross / Decimal("1.10")),
                vat_amount=tx_gross - UnitConverter.round_currency(tx_gross / Decimal("1.10")),
                total_cost_amount=Decimal("0.00"),
                status="PENDING_BATCH_ALLOCATION",
                data_source="MANUAL_ENTRY"
            )
            db.add(tx)
            db.flush()

            total_cogs = Decimal("0.00")
            for it in self.cart_items:
                net_ex = UnitConverter.round_currency(it["line_total"] / Decimal("1.10"))
                si = SalesItem(
                    transaction_id=tx.id,
                    product_id=it["product_id"],
                    quantity=it["quantity"],
                    unit=it["unit"],
                    unit_price_inc_vat=it["unit_price"],
                    discount_amount=Decimal("0.00"),
                    net_amount_ex_vat=net_ex,
                    vat_rate=Decimal("0.1000"),
                    total_cost_amount=Decimal("0.00")
                )
                db.add(si)
                db.flush()

                # FEFO Tahsisi
                allocs, item_cost, unalloc = allocate_sales_item_fefo(
                    db=db,
                    branch_id=branch_id,
                    product_id=it["product_id"],
                    required_qty=it["quantity"],
                    sales_item_id=si.id,
                    event_uuid=tx_uuid
                )
                si.total_cost_amount = item_cost
                total_cogs += item_cost

            tx.total_cost_amount = total_cogs
            tx.status = "COMPLETED"
            db.commit()

            QMessageBox.information(
                self, "Başarılı",
                f"Satış fişi başarıyla kaydedildi!\n\n"
                f"Fiş No: {receipt_no}\n"
                f"Toplam Tutar: ₺ {tx_gross:,.2f}\n"
                f"SMM (FEFO): ₺ {total_cogs:,.2f}"
            )
            self.sales_saved.emit()
            self.accept()

        except Exception as e:
            db.rollback()
            QMessageBox.critical(self, "Hata", f"Satış kaydedilirken hata oluştu: {str(e)}")
        finally:
            db.close()
