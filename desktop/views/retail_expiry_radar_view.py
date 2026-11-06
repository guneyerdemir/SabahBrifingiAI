"""
Sabah Brifingi AI — Perakende SKT Miat Risk Radarı Ekranı
Tüm aktif partilerin raf ömrü ve son tüketim tarihi risklerini takip eder.
FEFO önceliği, indirim önerileri ve imha/iade izolasyonu sağlar.
"""

from datetime import date
from typing import Dict, Any, List
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QFrame,
    QTableWidget, QTableWidgetItem, QHeaderView, QComboBox, QPushButton, QMessageBox
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont
from PySide6.QtCharts import (
    QChart, QChartView, QPieSeries, QPieSlice
)

from desktop.data_service import DataService, SessionLocal
from desktop.theme import (
    CARD_BG, CARD_BORDER, TEXT_BRIGHT, TEXT_MUTED,
    COLOR_CYAN, COLOR_GREEN, COLOR_RED, AMBER_BRIGHT
)


class RetailExpiryRadarView(QWidget):
    def __init__(self, current_date: date, parent=None):
        super().__init__(parent)
        self.current_date = current_date
        self._init_ui()
        self.refresh_data(self.current_date)

    def _init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(14, 10, 14, 14)
        main_layout.setSpacing(12)

        # ---------------------------------------------------------------------
        # 1. Başlık ve KPI Özet Kartı
        # ---------------------------------------------------------------------
        header_card = QFrame()
        header_card.setStyleSheet(f"""
            QFrame {{
                background-color: {CARD_BG};
                border: 1px solid {CARD_BORDER};
                border-left: 4px solid {AMBER_BRIGHT};
                border-radius: 8px;
                padding: 12px 16px;
            }}
        """)
        h_layout = QHBoxLayout(header_card)
        h_layout.setContentsMargins(0, 0, 0, 0)

        t_box = QVBoxLayout()
        t_box.setSpacing(2)
        self.title_lbl = QLabel(f"⚠️ SKT & FEFO Raf Ömrü Risk Radarı — {self.current_date}")
        self.title_lbl.setStyleSheet(f"font-size: 15px; font-weight: 800; color: {TEXT_BRIGHT};")

        sub_lbl = QLabel("Tüm şubelerdeki aktif partilerin miat risk analizi, erken kampanya ve zayiat önleme kokpiti")
        sub_lbl.setStyleSheet(f"font-size: 11px; color: {TEXT_MUTED};")
        t_box.addWidget(self.title_lbl)
        t_box.addWidget(sub_lbl)
        h_layout.addLayout(t_box)

        h_layout.addStretch()

        self.lbl_crit_badge = QLabel("🚨 0 Kritik Parti")
        self.lbl_crit_badge.setStyleSheet(f"""
            background-color: rgba(239, 68, 68, 0.2);
            color: {COLOR_RED};
            border: 1px solid {COLOR_RED};
            border-radius: 6px;
            padding: 6px 12px;
            font-size: 11px;
            font-weight: 800;
        """)

        self.lbl_warn_badge = QLabel("⚠️ 0 Kampanya Partisi")
        self.lbl_warn_badge.setStyleSheet(f"""
            background-color: rgba(245, 158, 11, 0.2);
            color: {AMBER_BRIGHT};
            border: 1px solid {AMBER_BRIGHT};
            border-radius: 6px;
            padding: 6px 12px;
            font-size: 11px;
            font-weight: 800;
        """)

        h_layout.addWidget(self.lbl_crit_badge)
        h_layout.addWidget(self.lbl_warn_badge)
        main_layout.addWidget(header_card)

        # ---------------------------------------------------------------------
        # 2. Orta Blok: Filtreleme ve Tablo
        # ---------------------------------------------------------------------
        content_card = QFrame()
        content_card.setStyleSheet(f"""
            QFrame {{
                background-color: {CARD_BG};
                border: 1px solid {CARD_BORDER};
                border-radius: 8px;
            }}
        """)
        c_layout = QVBoxLayout(content_card)
        c_layout.setContentsMargins(12, 12, 12, 12)
        c_layout.setSpacing(10)

        # Filtre Çubuğu
        filter_row = QHBoxLayout()
        filter_row.setContentsMargins(0, 0, 0, 0)
        filter_row.setSpacing(10)

        f_lbl = QLabel("🔍 Risk Seviyesi Filtresi:")
        f_lbl.setStyleSheet(f"font-size: 11px; font-weight: 700; color: {COLOR_CYAN};")

        self.combo_filter = QComboBox()
        self.combo_filter.setStyleSheet(f"""
            QComboBox {{
                background-color: #1e293b;
                color: {TEXT_BRIGHT};
                border: 1px solid #334155;
                border-radius: 4px;
                padding: 4px 10px;
                font-size: 11px;
                font-weight: 600;
            }}
            QComboBox QAbstractItemView {{
                background-color: #1e293b;
                color: {TEXT_BRIGHT};
                selection-background-color: #3b82f6;
            }}
        """)
        self.combo_filter.addItem("Tüm Aktif Partiler", "ALL")
        self.combo_filter.addItem("🚨 Kritik Partiler (< 3 Gün / Dolmuş)", "CRITICAL")
        self.combo_filter.addItem("⚠️ Kampanya / Erken Tüketim (3 - 7 Gün)", "WARNING")
        self.combo_filter.currentIndexChanged.connect(self._apply_filter)

        filter_row.addWidget(f_lbl)
        filter_row.addWidget(self.combo_filter)
        filter_row.addStretch()

        btn_action_all = QPushButton("🏷️ Erken İndirim Listesini Dışa Aktar")
        btn_action_all.setStyleSheet(f"""
            QPushButton {{
                background-color: #3b82f6;
                color: #ffffff;
                font-weight: 700;
                font-size: 11px;
                border: none;
                border-radius: 4px;
                padding: 6px 14px;
            }}
            QPushButton:hover {{
                background-color: #2563eb;
            }}
        """)
        btn_action_all.setCursor(Qt.PointingHandCursor)
        btn_action_all.clicked.connect(self._export_discount_list)
        filter_row.addWidget(btn_action_all)

        c_layout.addLayout(filter_row)

        # Detay Tablosu
        self.table = QTableWidget()
        self.table.setColumnCount(8)
        self.table.setHorizontalHeaderLabels([
            "Risk Seviyesi", "Parti / Lot No", "Ürün Adı", "Şube",
            "SKT Tarihi", "Kalan Gün", "Kalan Stok", "Risk Tutar (TL)"
        ])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.setAlternatingRowColors(True)
        self.table.setStyleSheet("""
            QTableWidget {
                background-color: #0f172a;
                alternate-background-color: #1e293b;
                gridline-color: #334155;
                color: #f8fafc;
                font-size: 11px;
                border: none;
            }
            QHeaderView::section {
                background-color: #1e293b;
                color: #94a3b8;
                font-weight: 700;
                font-size: 11px;
                padding: 6px;
                border: 1px solid #334155;
            }
        """)
        c_layout.addWidget(self.table, 1)

        main_layout.addWidget(content_card, 1)

    def refresh_data(self, target_date: date):
        self.current_date = target_date
        self.title_lbl.setText(f"⚠️ SKT & FEFO Raf Ömrü Risk Radarı — {self.current_date}")

        db = SessionLocal()
        try:
            from backend.app.models.retail import ProductBatch, Product, Branch, RetailTenant
            tenant = db.query(RetailTenant).filter_by(id="T-RET").first() or db.query(RetailTenant).first()
            if not tenant:
                return

            batches = db.query(ProductBatch).join(Product).join(Branch).filter(
                ProductBatch.tenant_id == tenant.id,
                ProductBatch.is_active == True,
                ProductBatch.current_quantity > 0
            ).all()

            today = date.today()
            self.all_rows = []
            crit_count = 0
            warn_count = 0

            for b in batches:
                days_left = (b.expiration_date - today).days
                cost_tl = float(b.current_quantity * b.unit_cost_ex_vat)
                
                if days_left <= 2:
                    severity = "CRITICAL"
                    crit_count += 1
                elif days_left <= 7:
                    severity = "WARNING"
                    warn_count += 1
                else:
                    severity = "SAFE"

                self.all_rows.append({
                    "severity": severity,
                    "batch_code": b.batch_code,
                    "product_name": b.product.name,
                    "branch_name": b.branch.name.replace(" Şubesi", "").replace(" (Merkez)", ""),
                    "expiration_date": str(b.expiration_date),
                    "days_left": days_left,
                    "quantity": float(b.current_quantity),
                    "unit": b.product.unit,
                    "risk_tl": cost_tl
                })

            # Kalan güne göre en acil olanlar en üste
            self.all_rows.sort(key=lambda x: x["days_left"])

            self.lbl_crit_badge.setText(f"🚨 {crit_count} Kritik Parti (<3 Gün)")
            self.lbl_warn_badge.setText(f"⚠️ {warn_count} Kampanya Partisi (3-7 Gün)")

            self._apply_filter()

        finally:
            db.close()

    def _apply_filter(self):
        f_type = self.combo_filter.currentData()
        filtered = [r for r in self.all_rows if f_type == "ALL" or r["severity"] == f_type]

        self.table.setRowCount(len(filtered))
        for row_idx, r in enumerate(filtered):
            # 1. Rozet
            sev = r["severity"]
            if sev == "CRITICAL":
                badge_str = "🚨 ACİL"
                color = COLOR_RED
            elif sev == "WARNING":
                badge_str = "⚠️ KAMPANYA"
                color = AMBER_BRIGHT
            else:
                badge_str = "✅ GÜVENLİ"
                color = COLOR_GREEN

            b_item = QTableWidgetItem(badge_str)
            b_item.setForeground(QColor(color))
            b_item.setFont(QFont("Segoe UI", 9, QFont.Bold))
            b_item.setTextAlignment(Qt.AlignCenter)

            batch_item = QTableWidgetItem(r["batch_code"])
            prod_item = QTableWidgetItem(r["product_name"])
            prod_item.setFont(QFont("Segoe UI", 10, QFont.Bold))
            branch_item = QTableWidgetItem(r["branch_name"])

            exp_item = QTableWidgetItem(r["expiration_date"])
            exp_item.setTextAlignment(Qt.AlignCenter)

            days_item = QTableWidgetItem(f"{r['days_left']} Gün")
            days_item.setTextAlignment(Qt.AlignCenter)
            days_item.setForeground(QColor(color))
            days_item.setFont(QFont("Segoe UI", 9, QFont.Bold))

            qty_item = QTableWidgetItem(f"{r['quantity']:.1f} {r['unit']}")
            qty_item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)

            risk_item = QTableWidgetItem(f"₺{r['risk_tl']:,.2f}".replace(",", "X").replace(".", ",").replace("X", "."))
            risk_item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            risk_item.setFont(QFont("Segoe UI", 10, QFont.Bold))
            risk_item.setForeground(QColor(AMBER_BRIGHT))

            self.table.setItem(row_idx, 0, b_item)
            self.table.setItem(row_idx, 1, batch_item)
            self.table.setItem(row_idx, 2, prod_item)
            self.table.setItem(row_idx, 3, branch_item)
            self.table.setItem(row_idx, 4, exp_item)
            self.table.setItem(row_idx, 5, days_item)
            self.table.setItem(row_idx, 6, qty_item)
            self.table.setItem(row_idx, 7, risk_item)

    def _export_discount_list(self):
        urgent = [r for r in self.all_rows if r["severity"] in ["CRITICAL", "WARNING"]]
        if not urgent:
            QMessageBox.information(self, "İndirim Listesi", "Şu an acil indirim veya kampanya önerilen parti bulunmuyor.")
            return

        total_risk = sum(r["risk_tl"] for r in urgent)
        msg = f"Toplam {len(urgent)} acil parti tespit edildi.\nTahmini Risk Tutarı: ₺{total_risk:,.2f}\n\nBu partiler şube reyonlarında 'Günün İndirimi' sepetine yönlendirilmelidir."
        QMessageBox.information(self, "Kampanya & FEFO Önerisi", msg)

