"""
Sabah Brifingi AI — Perakende Şube Performansları Ekranı
Çok şubeli şarküteri zincirleri için şube bazlı ciro, hedef gerçekleşme,
sepet ortalaması, fiş adedi ve tezgâh firesi karşılaştırması.
"""

from datetime import date
from typing import Dict, Any, List
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QFrame,
    QTableWidget, QTableWidgetItem, QHeaderView, QScrollArea
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont
from PySide6.QtCharts import (
    QChart, QChartView, QBarSeries, QBarSet, QBarCategoryAxis, QValueAxis
)

from desktop.data_service import DataService
from desktop.theme import (
    CARD_BG, CARD_BORDER, TEXT_BRIGHT, TEXT_MUTED,
    COLOR_CYAN, COLOR_GREEN, COLOR_RED, AMBER_BRIGHT
)


class RetailBranchPerformanceView(QWidget):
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
        # 1. Başlık Kartı
        # ---------------------------------------------------------------------
        header_card = QFrame()
        header_card.setStyleSheet(f"""
            QFrame {{
                background-color: {CARD_BG};
                border: 1px solid {CARD_BORDER};
                border-left: 4px solid {COLOR_CYAN};
                border-radius: 8px;
                padding: 12px 16px;
            }}
        """)
        h_layout = QHBoxLayout(header_card)
        h_layout.setContentsMargins(0, 0, 0, 0)

        t_box = QVBoxLayout()
        t_box.setSpacing(2)
        self.title_lbl = QLabel(f"🏢 Şube Performans & Kârlılık Analizi — {self.current_date}")
        self.title_lbl.setStyleSheet(f"font-size: 15px; font-weight: 800; color: {TEXT_BRIGHT};")

        sub_lbl = QLabel("Çok şubeli şarküteri operasyonunda ciro, hedef gerçekleşme, sepet ve zayiat karnesi")
        sub_lbl.setStyleSheet(f"font-size: 11px; color: {TEXT_MUTED};")
        t_box.addWidget(self.title_lbl)
        t_box.addWidget(sub_lbl)
        h_layout.addLayout(t_box)

        h_layout.addStretch()

        self.badge_best = QLabel("🏆 En Başarılı: -")
        self.badge_best.setStyleSheet(f"""
            background-color: rgba(16, 185, 129, 0.15);
            color: {COLOR_GREEN};
            border: 1px solid {COLOR_GREEN};
            border-radius: 6px;
            padding: 6px 12px;
            font-size: 11px;
            font-weight: 700;
        """)
        h_layout.addWidget(self.badge_best)

        main_layout.addWidget(header_card)

        # ---------------------------------------------------------------------
        # 2. Üst Grafik: Şube Satış & Hedef Karşılaştırması
        # ---------------------------------------------------------------------
        chart_card = QFrame()
        chart_card.setFixedHeight(220)
        chart_card.setStyleSheet(f"""
            QFrame {{
                background-color: {CARD_BG};
                border: 1px solid {CARD_BORDER};
                border-radius: 8px;
            }}
        """)
        c_layout = QVBoxLayout(chart_card)
        c_layout.setContentsMargins(10, 6, 10, 6)

        self.chart = QChart()
        self.chart.setBackgroundVisible(False)
        self.chart.setTitle("Şube Bazlı Gerçekleşen Ciro ve Günlük Hedef Kıyaslaması")
        self.chart.setTitleFont(QFont("Segoe UI", 10, QFont.Bold))
        self.chart.setTitleBrush(QColor(TEXT_BRIGHT))

        self.axis_x = QBarCategoryAxis()
        self.axis_x.setLabelsColor(QColor(TEXT_BRIGHT))
        self.axis_x.setGridLineVisible(False)

        self.axis_y = QValueAxis()
        self.axis_y.setLabelsColor(QColor(TEXT_MUTED))
        self.axis_y.setGridLineColor(QColor("#2d3748"))
        self.axis_y.setLabelFormat("₺%.0f")

        self.chart.addAxis(self.axis_x, Qt.AlignBottom)
        self.chart.addAxis(self.axis_y, Qt.AlignLeft)

        self.chart_view = QChartView(self.chart)
        self.chart_view.setStyleSheet("background: transparent;")
        c_layout.addWidget(self.chart_view)

        main_layout.addWidget(chart_card)

        # ---------------------------------------------------------------------
        # 3. Alt Detay Tablosu
        # ---------------------------------------------------------------------
        table_card = QFrame()
        table_card.setStyleSheet(f"""
            QFrame {{
                background-color: {CARD_BG};
                border: 1px solid {CARD_BORDER};
                border-radius: 8px;
            }}
        """)
        t_layout = QVBoxLayout(table_card)
        t_layout.setContentsMargins(12, 12, 12, 12)
        t_layout.setSpacing(8)

        tbl_title = QLabel("📊 Şube Bazlı Detaylı Operasyonel Karne")
        tbl_title.setStyleSheet(f"font-size: 12px; font-weight: 700; color: {COLOR_CYAN};")
        t_layout.addWidget(tbl_title)

        self.table = QTableWidget()
        self.table.setColumnCount(7)
        self.table.setHorizontalHeaderLabels([
            "Şube Adı", "Gerçekleşen Ciro", "Hedef Ciro", "Hedef Aşımı (%)",
            "Fiş Sayısı", "Ort. Sepet", "Tezgâh Firesi & Zayiat"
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
        t_layout.addWidget(self.table, 1)

        main_layout.addWidget(table_card, 1)

    def refresh_data(self, target_date: date):
        self.current_date = target_date
        self.title_lbl.setText(f"🏢 Şube Performans & Kârlılık Analizi — {self.current_date}")

        try:
            briefing = DataService.get_retail_briefing(self.current_date)
            branches = briefing.get("branches", [])
            summary = briefing.get("chain_summary", {})

            best = summary.get("best_branch", "Belirlenmedi")
            self.badge_best.setText(f"🏆 Lider Şube: {best}")

            # Tabloyu Doldur
            self.table.setRowCount(len(branches))
            for row_idx, b in enumerate(branches):
                name_item = QTableWidgetItem(b.get("branch_name", "Şube"))
                name_item.setFont(QFont("Segoe UI", 10, QFont.Bold))

                gross_val = float(b.get("gross_turnover", 0.0))
                target_val = float(b.get("target_turnover", 0.0))
                attain_pct = float(b.get("attainment_pct", 0.0))

                gross_item = QTableWidgetItem(f"₺{gross_val:,.2f}".replace(",", "X").replace(".", ",").replace("X", "."))
                target_item = QTableWidgetItem(f"₺{target_val:,.2f}".replace(",", "X").replace(".", ",").replace("X", "."))
                
                attain_item = QTableWidgetItem(f"%{attain_pct:.1f}")
                attain_item.setTextAlignment(Qt.AlignCenter)
                if attain_pct >= 100:
                    attain_item.setForeground(QColor(COLOR_GREEN))
                else:
                    attain_item.setForeground(QColor(AMBER_BRIGHT))

                receipts_item = QTableWidgetItem(str(b.get("receipt_count", 0)))
                receipts_item.setTextAlignment(Qt.AlignCenter)

                basket_val = float(b.get("average_basket_size", 0.0))
                basket_item = QTableWidgetItem(f"₺{basket_val:,.2f}".replace(",", "X").replace(".", ",").replace("X", "."))

                spoil_val = float(b.get("direct_spoilage_cost", 0.0))
                spoil_pct = float(b.get("direct_spoilage_rate_pct", 0.0))
                spoil_item = QTableWidgetItem(f"₺{spoil_val:,.2f} (%{spoil_pct:.1f})".replace(",", "X").replace(".", ",").replace("X", "."))
                if spoil_val > 0:
                    spoil_item.setForeground(QColor(COLOR_RED))

                self.table.setItem(row_idx, 0, name_item)
                self.table.setItem(row_idx, 1, gross_item)
                self.table.setItem(row_idx, 2, target_item)
                self.table.setItem(row_idx, 3, attain_item)
                self.table.setItem(row_idx, 4, receipts_item)
                self.table.setItem(row_idx, 5, basket_item)
                self.table.setItem(row_idx, 6, spoil_item)

            # Bar Grafiği Güncelle
            self.chart.removeAllSeries()
            if branches:
                set_target = QBarSet("Günlük Hedef")
                set_target.setColor(QColor(COLOR_CYAN))
                set_target.setBorderColor(QColor("#0f172a"))

                set_actual = QBarSet("Gerçekleşen Ciro")
                set_actual.setColor(QColor(COLOR_GREEN))
                set_actual.setBorderColor(QColor("#0f172a"))

                categories = []
                max_val = 0.0
                for b in branches:
                    categories.append(b.get("branch_name", "Şube"))
                    g = float(b.get("gross_turnover", 0.0))
                    t = float(b.get("target_turnover", 0.0))
                    set_actual.append(g)
                    set_target.append(t)
                    if g > max_val:
                        max_val = g
                    if t > max_val:
                        max_val = t

                series = QBarSeries()
                series.append(set_target)
                series.append(set_actual)
                self.chart.addSeries(series)
                series.attachAxis(self.axis_x)
                series.attachAxis(self.axis_y)

                self.axis_x.setCategories(categories)
                self.axis_y.setRange(0, max_val * 1.2 if max_val > 0 else 1000)

        except Exception as e:
            import logging
            logging.error(f"RetailBranchPerformanceView error: {e}", exc_info=True)

