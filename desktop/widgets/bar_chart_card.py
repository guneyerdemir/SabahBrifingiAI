"""
Sabah Brifingi AI — Gün Gün Gerçekleşen Hedef Grafiği (Koyu Tema)
Amber vs Elektrik Camgöbeği (Cyan) yüksek kontrastlı çubuklar ve net eksen yazıları.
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
from desktop.theme import AMBER_ACCENT, COLOR_CYAN

class DailyTrendBarChartCard(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setProperty("class", "dark-card")
        self._init_ui()

    def _init_ui(self):
        self.main_layout = QVBoxLayout(self)
        self.main_layout.setContentsMargins(18, 16, 18, 16)
        self.main_layout.setSpacing(6)

        # Kart Başlığı
        header = QHBoxLayout()
        title_lbl = QLabel("Günlük Hedef & Gerçekleşen")
        title_lbl.setProperty("class", "card-title-light")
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
        self.chart_view.setFixedHeight(145)
        self.chart_view.setStyleSheet("background: transparent;")
        self.main_layout.addWidget(self.chart_view)

        # Eksenler
        grid_pen = QPen(QColor("#252d3d"))
        grid_pen.setWidth(1)

        self.axis_x = QBarCategoryAxis()
        self.axis_x.setLabelsColor(QColor("#cbd5e1"))
        self.axis_x.setGridLinePen(grid_pen)

        self.axis_y = QValueAxis()
        self.axis_y.setLabelsColor(QColor("#cbd5e1"))
        self.axis_y.setGridLinePen(grid_pen)
        self.axis_y.setLabelFormat("%d")

        self.chart.addAxis(self.axis_x, Qt.AlignBottom)
        self.chart.addAxis(self.axis_y, Qt.AlignLeft)

    def update_data(self, trend_data: List[Dict[str, Any]]):
        self.chart.removeAllSeries()

        categories = [item["label"] for item in trend_data]
        self.axis_x.setCategories(categories)

        # 1. Hedef: Canlı Amber
        set_planned = QBarSet("Hedef")
        set_planned.setColor(QColor(AMBER_ACCENT))
        set_planned.setBorderColor(QColor(AMBER_ACCENT))

        # 2. Gerçekleşen: Parlak Elektrik Camgöbeği (Cyan)
        set_actual = QBarSet("Gerçekleşen")
        set_actual.setColor(QColor(COLOR_CYAN))
        set_actual.setBorderColor(QColor(COLOR_CYAN))

        max_val = 1000
        for item in trend_data:
            p = item["planned"]
            a = item["actual"]
            set_planned.append(p)
            set_actual.append(a)
            max_val = max(max_val, p, a)

        series = QBarSeries()
        series.append(set_planned)
        series.append(set_actual)
        series.setBarWidth(0.55)

        self.chart.addSeries(series)
        series.attachAxis(self.axis_x)
        series.attachAxis(self.axis_y)

        self.axis_y.setRange(0, max_val * 1.15)
