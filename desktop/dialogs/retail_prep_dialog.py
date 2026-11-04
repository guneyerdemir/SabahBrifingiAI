"""
SabahBrifingiAI Retail Edition — Şarküteri Hazırlık ve Kesim / Reçete İşlemi Diyaloğu (PySide6)
Ana gövde peynir/sucuk kesimini, hazırlık kaybını ve yeni efektif birim maliyeti hesaplar.
"""

from decimal import Decimal
from datetime import date, datetime, timedelta
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QComboBox, QMessageBox, QDoubleSpinBox
)
from PySide6.QtCore import Qt, Signal
from backend.app.models.base import SessionLocal
from backend.app.models.retail import RetailTenant, Branch, Product, ProductBatch
from backend.app.analytics.atomic_prep_service import execute_cutting_prep


class RetailPrepDialog(QDialog):
    prep_saved = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("🔪 Şarküteri Kesim, Porsiyonlama ve Reçete Dönüşümü")
        self.setFixedSize(540, 520)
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
                border-color: #f59e0b;
            }
            QPushButton {
                border-radius: 6px;
                padding: 8px 16px;
                font-weight: 600;
                font-size: 13px;
            }
            QPushButton#btnAmber {
                background-color: #d97706;
                color: #ffffff;
                border: none;
            }
            QPushButton#btnAmber:hover {
                background-color: #b45309;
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

        title = QLabel("🔪 Kesim & Porsiyonlama Dönüşümü")
        title.setStyleSheet("font-size: 16px; font-weight: 800; color: #fbbf24;")
        layout.addWidget(title)

        info = QLabel(
            "Önemli Kural: Kesim kaybı maliyete kapitalize edilir; "
            "ikinci kez doğrudan fire gideri olarak düşülmez."
        )
        info.setStyleSheet("font-size: 11px; color: #94a3b8;")
        info.setWordWrap(True)
        layout.addWidget(info)

        # Şube
        layout.addWidget(QLabel("Şube:"))
        self.branch_combo = QComboBox()
        self.branch_combo.currentIndexChanged.connect(self._on_branch_changed)
        layout.addWidget(self.branch_combo)

        # Ana Ürün (Kesilen Ham Kalıp)
        layout.addWidget(QLabel("Kesilen Ana Ürün Partisi (Kaynak):"))
        self.parent_batch_combo = QComboBox()
        self.parent_batch_combo.currentIndexChanged.connect(self._on_parent_batch_changed)
        layout.addWidget(self.parent_batch_combo)

        # Hedef Ürün (Porsiyonlanmış veya Dilimlenmiş)
        layout.addWidget(QLabel("Elde Edilen Hedef Ürün (Çıktı):"))
        self.child_prod_combo = QComboBox()
        layout.addWidget(self.child_prod_combo)

        # Kesilen Brüt Miktar
        layout.addWidget(QLabel("Kesilen Brüt Miktar (KG):"))
        self.gross_spin = QDoubleSpinBox()
        self.gross_spin.setRange(0.100, 500.000)
        self.gross_spin.setDecimals(3)
        self.gross_spin.setValue(10.000)
        self.gross_spin.valueChanged.connect(self._update_calcs)
        layout.addWidget(self.gross_spin)

        # Satılabilir Net Miktar
        layout.addWidget(QLabel("Satılabilir Net Çıktı Miktarı (KG):"))
        self.net_spin = QDoubleSpinBox()
        self.net_spin.setRange(0.050, 500.000)
        self.net_spin.setDecimals(3)
        self.net_spin.setValue(9.600)
        self.net_spin.valueChanged.connect(self._update_calcs)
        layout.addWidget(self.net_spin)

        # Hesaplama Göstergesi
        self.calc_lbl = QLabel("Hesaplanan Fire: 0.400 KG (%4.00) | Efektif Maliyet Artışı: +%4.17")
        self.calc_lbl.setStyleSheet("font-size: 12px; font-weight: 700; color: #38bdf8; background: #1e293b; padding: 8px; border-radius: 6px;")
        layout.addWidget(self.calc_lbl)

        # Butonlar
        btn_bar = QHBoxLayout()
        cancel_btn = QPushButton("İptal")
        cancel_btn.setObjectName("btnCancel")
        cancel_btn.clicked.connect(self.reject)

        save_btn = QPushButton("🔪 Dönüşümü Tamamla ve Yeni Partiyi Oluştur")
        save_btn.setObjectName("btnAmber")
        save_btn.setCursor(Qt.PointingHandCursor)
        save_btn.clicked.connect(self._save_prep)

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
            for p in products:
                self.child_prod_combo.addItem(f"{p.name} ({p.unit})", p.id)
        finally:
            db.close()

    def _on_branch_changed(self):
        branch_id = self.branch_combo.currentData()
        if not branch_id:
            return
        self.parent_batch_combo.clear()
        db = SessionLocal()
        try:
            batches = db.query(ProductBatch).filter(
                ProductBatch.branch_id == branch_id,
                ProductBatch.current_quantity > Decimal("0.000"),
                ProductBatch.is_active == True
            ).all()

            for b in batches:
                prod = db.query(Product).filter(Product.id == b.product_id).first()
                p_name = prod.name if prod else "Ürün"
                label = f"{p_name} | {b.batch_code} (Mevcut: {b.current_quantity} KG, Alış: ₺{b.unit_cost_ex_vat})"
                self.parent_batch_combo.addItem(label, b.id)
        finally:
            db.close()

    def _on_parent_batch_changed(self):
        self._update_calcs()

    def _update_calcs(self):
        gross = Decimal(str(self.gross_spin.value()))
        net = Decimal(str(self.net_spin.value()))
        loss = max(Decimal("0.000"), gross - net)
        loss_pct = (loss / gross * 100) if gross > 0 else Decimal("0.00")
        eff_factor = (gross / net * 100 - 100) if net > 0 else Decimal("0.00")

        self.calc_lbl.setText(
            f"Hesaplanan Fire: {loss:.3f} KG (%{loss_pct:.2f}) | "
            f"Efektif Birim Maliyet Artışı: +%{eff_factor:.2f}"
        )

    def _save_prep(self):
        gross = Decimal(str(self.gross_spin.value()))
        net = Decimal(str(self.net_spin.value()))
        if net >= gross:
            QMessageBox.warning(self, "Geçersiz Miktar", "Net çıkış miktarı brüt giriş miktarından küçük olmalıdır.")
            return

        branch_id = self.branch_combo.currentData()
        parent_batch_id = self.parent_batch_combo.currentData()
        child_prod_id = self.child_prod_combo.currentData()

        if not parent_batch_id or not child_prod_id:
            QMessageBox.warning(self, "Eksik Seçim", "Lütfen kaynak parti ve hedef ürünü seçin.")
            return

        db = SessionLocal()
        try:
            tenant = db.query(RetailTenant).first()
            new_batch, log = execute_cutting_prep(
                db=db,
                tenant_id=tenant.id,
                branch_id=branch_id,
                parent_batch_id=parent_batch_id,
                child_product_id=child_prod_id,
                child_batch_code=f"LOT-PRP-{datetime.now().strftime('%Y%m%d%H%M')}",
                parent_consumed_qty=gross,
                net_produced_qty=net,
                expiration_date=date.today() + timedelta(days=30),
                operator_user_id="Usta_1"
            )
            eff_cost = new_batch.unit_cost_ex_vat
            log_id = log.id

            QMessageBox.information(
                self, "Dönüşüm Başarılı",
                f"Kesim ve hazırlık dönüşümü başarıyla tamamlandı!\n\n"
                f"Kesilen Miktar: {gross} KG\n"
                f"Elde Edilen Net Miktar: {net} KG\n"
                f"Yeni Efektif Birim Maliyet: ₺ {eff_cost:,.4f}\n"
                f"Log ID: {log_id}"
            )
            self.prep_saved.emit()
            self.accept()

        except Exception as e:
            db.rollback()
            QMessageBox.critical(self, "Hata", f"Dönüşüm gerçekleştirilemedi: {str(e)}")
        finally:
            db.close()
