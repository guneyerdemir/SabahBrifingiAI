"""
Sabah Brifingi AI — Şube Ciro ve Zayiat/Fire Karşılaştırmalı Çift Renkli Çubuk Grafiği
Elektrik Camgöbeği (Ciro) vs. Neon Gül Kırmızısı (Zayiat/Fire) yüksek kontrastlı çubuklar.
"""

from typing import List, Dict, Any
from PySide6.QtWidgets import (
    QFrame, QVBoxLayout, QHBoxLayout, QLabel
)
from PySide6.QtCore import Qt, QMargins
from PySide6.QtGui import QPainter, QColor, QFont, QPen
from PySide6.QtCharts import (
    QChart, QChartView, QBarSeries, QBarSet, QBarCategoryAxis, QValueAxis
)
from desktop.theme import CARD_BG, CARD_BORDER, TEXT_BRIGHT, TEXT_MUTED, COLOR_CYAN, COLOR_RED


class RetailBranchBarCard(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setStyleSheet(f"""
            QFrame {{
                background-color: {CARD_BG};
                border: 1px solid {CARD_BORDER};
                border-radius: 10px;
                padding: 14px;
            }}
        """)
        self._init_ui()

    def _init_ui(self):
        self.main_layout = QVBoxLayout(self)
        self.main_layout.setContentsMargins(16, 14, 16, 14)
        self.main_layout.setSpacing(8)

        # Kart Başlığı
        header = QHBoxLayout()
        title_lbl = QLabel("🏢 Şube Ciro & Zayiat Karşılaştırması")
        title_lbl.setStyleSheet(f"font-size: 14px; font-weight: 800; color: {TEXT_BRIGHT};")
        dots = QLabel("•••")
        dots.setStyleSheet("color: #64748b; font-weight: 800;")
        header.addWidget(title_lbl)
        header.addStretch()
        header.addWidget(dots)
        self.main_layout.addLayout(header)

        # QChart oluştur
        self.chart = QChart()
        self.chart.setBackgroundVisible(False)
        self.chart.legend().setVisible(True)
        self.chart.legend().setAlignment(Qt.AlignBottom)
        self.chart.legend().setLabelColor(QColor("#cbd5e1"))
        self.chart.legend().setFont(QFont("Segoe UI", 9))
        self.chart.setMargins(QMargins(0, 0, 0, 0))
        self.chart.layout().setContentsMargins(0, 0, 0, 0)

        self.chart_view = QChartView(self.chart)
        self.chart_view.setRenderHint(QPainter.Antialiasing)
        self.chart_view.setFixedHeight(160)
        self.chart_view.setStyleSheet("background: transparent;")
        self.main_layout.addWidget(self.chart_view)

        # Eksenler
        grid_pen = QPen(QColor("#252d3d"))
        grid_pen.setWidth(1)

        self.axis_x = QBarCategoryAxis()
        self.axis_x.setLabelsColor(QColor("#cbd5e1"))
        self.axis_x.setGridLinePen(grid_pen)
        self.axis_x.setLabelsFont(QFont("Segoe UI", 9, QFont.Bold))

        self.axis_y = QValueAxis()
        self.axis_y.setLabelsColor(QColor("#94a3b8"))
        self.axis_y.setGridLinePen(grid_pen)
        self.axis_y.setLabelFormat("%.0f TL")
        self.axis_y.setLabelsFont(QFont("Segoe UI", 8))

        self.chart.addAxis(self.axis_x, Qt.AlignBottom)
        self.chart.addAxis(self.axis_y, Qt.AlignLeft)

    def update_data(self, branch_data: List[Dict[str, Any]]):
        self.chart.removeAllSeries()

        if not branch_data:
            return

        categories = [b["branch_name"] for b in branch_data]
        self.axis_x.clear()
        self.axis_x.append(categories)

        # 1. Ciro Seti (Cyan #38bdf8)
        turnover_set = QBarSet("Net Ciro (TL)")
        turnover_set.setColor(QColor(COLOR_CYAN))
        turnover_set.setBorderColor(QColor(COLOR_CYAN))

        # 2. Zayiat/Fire Seti (Neon Kırmızı #ef4444)
        spoilage_set = QBarSet("Zayiat & Fire (TL)")
        spoilage_set.setColor(QColor(COLOR_RED))
        spoilage_set.setBorderColor(QColor(COLOR_RED))

        max_val = 1000.0
        for b in branch_data:
            t = b["turnover"]
            s = b["spoilage"]
            turnover_set.append(t)
            spoilage_set.append(s)
            max_val = max(max_val, t, s)

        series = QBarSeries()
        series.append(turnover_set)
        series.append(spoilage_set)
        series.setBarWidth(0.55)

        self.chart.addSeries(series)
        series.attachAxis(self.axis_x)
        series.attachAxis(self.axis_y)

        self.axis_y.setRange(0, max_val * 1.15)

