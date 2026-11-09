"""
Sabah Brifingi AI — Şube Satış Hedefi vs. Gerçekleşen Ciro Kartı
En alt tam satır panel (Full Width):
- Şube bazında Hedef Ciro (Mavi) ve Gerçekleşen Ciro (Yeşil) yan yana çubuk grafiği (QBarSeries)
- Gerçekleşme oranı ve net rakamlar
"""

from typing import List, Dict, Any
from PySide6.QtWidgets import (
    QFrame, QVBoxLayout, QHBoxLayout, QLabel, QWidget
)
from PySide6.QtCore import Qt, QMargins
from PySide6.QtGui import QPainter, QColor, QFont
from PySide6.QtCharts import (
    QChart, QChartView, QBarSeries, QBarSet, QBarCategoryAxis, QValueAxis
)

from desktop.theme import (
    CARD_BG, CARD_BORDER, TEXT_BRIGHT, TEXT_MUTED,
    COLOR_CYAN, COLOR_GREEN
)


class RetailTargetVsActualCard(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setStyleSheet(f"""
            QFrame {{
                background-color: {CARD_BG};
                border: 1px solid {CARD_BORDER};
                border-radius: 8px;
            }}
        """)
        self.setFixedHeight(175)
        self._init_ui()

    def _init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(12, 8, 12, 8)
        main_layout.setSpacing(4)

        # ---------------------------------------------------------------------
        # 1. Başlık ve Lejant/Özet
        # ---------------------------------------------------------------------
        header_row = QHBoxLayout()
        header_row.setContentsMargins(0, 0, 0, 0)

        title = QLabel("🎯 ŞUBE BAZLI CİRO HEDEFİ & GERÇEKLEŞEN PERFORMANSI")
        title.setStyleSheet(f"font-size: 11px; font-weight: 800; color: {COLOR_GREEN}; letter-spacing: 0.5px;")

        self.lbl_summary = QLabel("Zincir Gerçekleşme: %0,0")
        self.lbl_summary.setStyleSheet("font-size: 11px; font-weight: 700; color: #38bdf8;")

        header_row.addWidget(title)
        header_row.addStretch()
        header_row.addWidget(self.lbl_summary)
        main_layout.addLayout(header_row)

        # ---------------------------------------------------------------------
        # 2. Karşılaştırmalı Bar Grafiği (QChart)
        # ---------------------------------------------------------------------
        self.chart = QChart()
        self.chart.setBackgroundVisible(False)
        self.chart.setMargins(QMargins(0, 0, 0, 0))

        # Lejant
        legend = self.chart.legend()
        legend.setVisible(True)
        legend.setAlignment(Qt.AlignTop)
        legend.setFont(QFont("Segoe UI", 8, QFont.Bold))
        legend.setLabelColor(QColor(TEXT_BRIGHT))

        self.axis_x = QBarCategoryAxis()
        self.axis_x.setLabelsColor(QColor(TEXT_BRIGHT))
        self.axis_x.setLabelsFont(QFont("Segoe UI", 8, QFont.DemiBold))
        self.axis_x.setGridLineVisible(False)

        self.axis_y = QValueAxis()
        self.axis_y.setLabelsColor(QColor(TEXT_MUTED))
        self.axis_y.setLabelsFont(QFont("Segoe UI", 7))
        self.axis_y.setGridLineColor(QColor("#2d3748"))
        self.axis_y.setLabelFormat("%.0f TL")

        self.chart.addAxis(self.axis_x, Qt.AlignBottom)
        self.chart.addAxis(self.axis_y, Qt.AlignLeft)

        self.chart_view = QChartView(self.chart)
        self.chart_view.setRenderHint(QPainter.Antialiasing)
        self.chart_view.setStyleSheet("background: transparent;")
        main_layout.addWidget(self.chart_view, 1)

    def update_data(self, data_list: List[Dict[str, Any]]):
        self.chart.removeAllSeries()
        if not data_list:
            return

        set_target = QBarSet("Günlük Hedef")
        set_target.setColor(QColor(COLOR_CYAN))
        set_target.setBorderColor(QColor("#0f172a"))

        set_actual = QBarSet("Gerçekleşen Ciro")
        set_actual.setColor(QColor(COLOR_GREEN))
        set_actual.setBorderColor(QColor("#0f172a"))

        categories = []
        max_val = 0.0
        tot_target = 0.0
        tot_actual = 0.0

        for item in data_list:
            b_name = item.get("branch_name", "Şube")
            t_val = item.get("target_tl", 0.0)
            a_val = item.get("actual_tl", 0.0)
            pct = item.get("achievement_pct", 0.0)

            tot_target += t_val
            tot_actual += a_val

            categories.append(f"{b_name} (%{pct:.0f})")
            set_target.append(t_val)
            set_actual.append(a_val)

            if t_val > max_val:
                max_val = t_val
            if a_val > max_val:
                max_val = a_val

        overall_pct = (tot_actual / tot_target * 100.0) if tot_target > 0 else 0.0
        tot_target_str = f"{tot_target:,.2f} TL".replace(",", "X").replace(".", ",").replace("X", ".")
        tot_actual_str = f"{tot_actual:,.2f} TL".replace(",", "X").replace(".", ",").replace("X", ".")
        self.lbl_summary.setText(f"Zincir Hedef: {tot_target_str}  |  Gerçekleşen: {tot_actual_str} (%{overall_pct:.1f})")

        series = QBarSeries()
        series.append(set_target)
        series.append(set_actual)
        series.setLabelsVisible(True)
        series.setLabelsFormat("@value TL")
        series.setLabelsPosition(QBarSeries.LabelsOutsideEnd)

        self.chart.addSeries(series)
        series.attachAxis(self.axis_x)
        series.attachAxis(self.axis_y)

        self.axis_x.setCategories(categories)
        self.axis_y.setRange(0, max_val * 1.25 if max_val > 0 else 1000)
