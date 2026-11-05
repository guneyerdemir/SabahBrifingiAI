"""
SabahBrifingiAI Retail Edition — Masaüstü Doğrudan Fire ve Zayiat Giriş Diyaloğu (PySide6)
Reyon personelinin bozulma, küflenme veya son kullanma tarihi geçmiş fireleri
sebebiyle birlikte kaydederek stoktan ve kârdan düşmesini sağlar.
"""

from decimal import Decimal
from datetime import date
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QComboBox, QTextEdit, QMessageBox, QDoubleSpinBox
)
from PySide6.QtCore import Qt, Signal
from backend.app.models.base import SessionLocal
from backend.app.models.retail import RetailTenant, Branch, Product, ProductBatch, SpoilageRecord, InventoryMovement
from backend.app.core.types import UnitConverter
import uuid


class RetailSpoilageDialog(QDialog):
    spoilage_saved = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("🗑️ Reyon Fire ve Zayiat Bildirimi")
        self.setFixedSize(520, 560)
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
            QLineEdit, QComboBox, QDoubleSpinBox, QTextEdit {
                background-color: #1e293b;
                border: 1px solid #334155;
                border-radius: 6px;
                padding: 6px 10px;
                color: #ffffff;
                font-size: 13px;
            }
            QLineEdit:focus, QComboBox:focus, QDoubleSpinBox:focus, QTextEdit:focus {
                border-color: #ef4444;
            }
            QPushButton {
                border-radius: 6px;
                padding: 8px 16px;
                font-weight: 600;
                font-size: 13px;
            }
            QPushButton#btnDanger {
                background-color: #dc2626;
                color: #ffffff;
                border: none;
            }
            QPushButton#btnDanger:hover {
                background-color: #b91c1c;
            }
            QPushButton#btnCancel {
                background-color: #334155;
                color: #cbd5e1;
                border: none;
            }
        """)

        self._init_ui()
        self._load_branches()
        self._load_products()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(14)

        # Başlık
        title = QLabel("🗑️ Doğrudan Fire / Zayiat Bildirimi")
        title.setStyleSheet("font-size: 16px; font-weight: 800; color: #f87171;")
        layout.addWidget(title)

        sub = QLabel("Bu işlem doğrudan operasyonel brüt kârdan düşülür ve stok bakiyesini günceller.")
        sub.setStyleSheet("font-size: 11px; color: #94a3b8;")
        layout.addWidget(sub)

        # Şube
        layout.addWidget(QLabel("Şube:"))
        self.branch_combo = QComboBox()
        self.branch_combo.currentIndexChanged.connect(self._on_branch_or_product_changed)
        layout.addWidget(self.branch_combo)

        # Ürün
        layout.addWidget(QLabel("Ürün:"))
        self.prod_combo = QComboBox()
        self.prod_combo.currentIndexChanged.connect(self._on_branch_or_product_changed)
        layout.addWidget(self.prod_combo)

        # Parti (Batch)
        layout.addWidget(QLabel("Stok Partisi (LOT / SKT):"))
        self.batch_combo = QComboBox()
        layout.addWidget(self.batch_combo)

        # Fire Sebebi
        layout.addWidget(QLabel("Fire Sebebi:"))
        self.reason_combo = QComboBox()
        self.reason_combo.addItems([
            "SKT_EXPIRATION (Son Kullanma Tarihi Geçti)",
            "MOLD_SPOILAGE (Bozulma / Küflenme / Ekşime)",
            "COOLING_FAILURE (Soğuk Zincir Bozulması)",
            "HANDLING_DAMAGE (Düşme / Ezilme / Ambalaj Hasarı)",
            "CUSTOMER_TASTING (Müşteri Tadım İkramı)",
            "OTHER (Diğer Operasyonel Kayıp)"
        ])
        layout.addWidget(self.reason_combo)

        # Miktar
        layout.addWidget(QLabel("Fire Miktarı:"))
        self.qty_spin = QDoubleSpinBox()
        self.qty_spin.setRange(0.001, 999.000)
        self.qty_spin.setDecimals(3)
        self.qty_spin.setValue(0.500)
        layout.addWidget(self.qty_spin)

        # Açıklama
        layout.addWidget(QLabel("Açıklama / Not:"))
        self.notes_edit = QTextEdit()
        self.notes_edit.setMaximumHeight(60)
        self.notes_edit.setPlaceholderText("Gerekçe veya ek bilgi yazınız...")
        layout.addWidget(self.notes_edit)

        # Butonlar
        btn_bar = QHBoxLayout()
        cancel_btn = QPushButton("İptal")
        cancel_btn.setObjectName("btnCancel")
        cancel_btn.clicked.connect(self.reject)

        save_btn = QPushButton("🗑️ Fire Kaydını Kesinleştir")
        save_btn.setObjectName("btnDanger")
        save_btn.setCursor(Qt.PointingHandCursor)
        save_btn.clicked.connect(self._save_spoilage)

        btn_bar.addWidget(cancel_btn)
        btn_bar.addStretch()
        btn_bar.addWidget(save_btn)
        layout.addLayout(btn_bar)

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
                self.prod_combo.addItem(f"{p.name} ({p.unit})", p.id)
                self.products_map[p.id] = p
        finally:
            db.close()

    def _on_branch_or_product_changed(self):
        branch_id = self.branch_combo.currentData()
        prod_id = self.prod_combo.currentData()
        if not branch_id or not prod_id:
            return

        self.batch_combo.clear()
        db = SessionLocal()
        try:
            batches = db.query(ProductBatch).filter(
                ProductBatch.branch_id == branch_id,
                ProductBatch.product_id == prod_id,
                ProductBatch.is_active == True
            ).order_by(ProductBatch.expiration_date.asc()).all()

            for b in batches:
                label = f"{b.batch_code} (SKT: {b.expiration_date}) - Kalan: {b.current_quantity}"
                self.batch_combo.addItem(label, b.id)
        finally:
            db.close()

    def _save_spoilage(self):
        branch_id = self.branch_combo.currentData()
        prod_id = self.prod_combo.currentData()
        batch_id = self.batch_combo.currentData()
        reason = self.reason_combo.currentText().split(" ")[0]
        qty = Decimal(str(self.qty_spin.value()))
        notes = self.notes_edit.toPlainText().strip()

        if not batch_id:
            QMessageBox.warning(self, "Uyarı", "Lütfen bir parti seçin.")
            return

        db = SessionLocal()
        try:
            tenant = db.query(RetailTenant).first()
            batch = db.query(ProductBatch).filter(ProductBatch.id == batch_id).first()
            prod = db.query(Product).filter(Product.id == prod_id).first()

            if not batch or not prod:
                raise ValueError("Parti veya ürün bulunamadı.")

            if qty > batch.current_quantity:
                QMessageBox.warning(
                    self, "Yetersiz Stok",
                    f"Girilen fire miktarı ({qty}) parti mevcudundan ({batch.current_quantity}) büyük olamaz!"
                )
                return

            total_loss = UnitConverter.round_currency(qty * batch.unit_cost_ex_vat)

            sp = SpoilageRecord(
                tenant_id=tenant.id,
                branch_id=branch_id,
                product_id=prod_id,
                batch_id=batch_id,
                reason=reason,
                quantity=qty,
                base_unit=prod.unit,
                unit_cost=batch.unit_cost_ex_vat,
                total_loss_cost=total_loss,
                recorded_by="Reyon Sorumlusu",
                notes=notes,
                spoilage_date=date.today()
            )
            db.add(sp)
            db.flush()

            # Stok parti miktarını düş
            batch.current_quantity -= qty

            # Değiştirilemez stok hareketi kaydet
            mv = InventoryMovement(
                tenant_id=tenant.id,
                branch_id=branch_id,
                product_id=prod_id,
                batch_id=batch_id,
                movement_type="SPOILAGE",
                quantity_out=qty,
                base_unit=prod.unit,
                unit_cost=batch.unit_cost_ex_vat,
                total_cost=total_loss,
                source_type="SPOILAGE_RECORD",
                source_id=sp.id,
                created_by="Reyon Sorumlusu"
            )
            db.add(mv)
            db.commit()

            QMessageBox.information(
                self, "Kayıt Başarılı",
                f"Fire kaydı başarıyla işlendi!\n\n"
                f"Ürün: {prod.name}\n"
                f"Düşülen Miktar: {qty} {prod.unit}\n"
                f"Zayiat Maliyeti: ₺ {total_loss:,.2f}"
            )
            self.spoilage_saved.emit()
            self.accept()

        except Exception as e:
            db.rollback()
            QMessageBox.critical(self, "Hata", f"Fire kaydedilemedi: {str(e)}")
        finally:
            db.close()

