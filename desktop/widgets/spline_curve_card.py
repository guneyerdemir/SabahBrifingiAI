"""
Sabah Brifingi AI — Ürün ve Hammadde Stok Durum Eğrisi Kartı (Koyu Tema)
Neon parlaklığında spline eğrileri, altın sarısı başlık metriği ve net okunabilirlik.
"""

from typing import Dict, Any
from PySide6.QtWidgets import (
    QFrame, QVBoxLayout, QHBoxLayout, QLabel, QWidget
)
from PySide6.QtCore import Qt, QPointF, QMargins
from PySide6.QtGui import QPainter, QColor, QPen, QFont
from PySide6.QtCharts import (
    QChart, QChartView, QSplineSeries, QValueAxis
)
from desktop.theme import AMBER_ACCENT, COLOR_GREEN, COLOR_CYAN

class StockCurveCard(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setProperty("class", "dark-card")
        self._init_ui()

    def _init_ui(self):
        self.main_layout = QVBoxLayout(self)
        self.main_layout.setContentsMargins(18, 16, 18, 16)
        self.main_layout.setSpacing(10)

        # Kart Başlığı
        header = QHBoxLayout()
        title_lbl = QLabel("Ürün - Hammadde Stok Durum Eğrisi")
        title_lbl.setProperty("class", "card-title-light")
        dots = QLabel("•••")
        dots.setStyleSheet("color: #64748b; font-weight: 800;")
        header.addWidget(title_lbl)
        header.addStretch()
        header.addWidget(dots)
        self.main_layout.addLayout(header)

        # İçerik Alanı: Sol tarafta Eğri Grafiği, Sağ tarafta 800.890 Göstergesi ve Stok Dağılımı
        content_box = QHBoxLayout()
        content_box.setSpacing(20)

        # 1. Spline Eğri Grafiği
        self.chart = QChart()
        self.chart.setBackgroundVisible(False)
        self.chart.legend().setVisible(True)
        self.chart.legend().setAlignment(Qt.AlignTop)
        self.chart.legend().setLabelColor(QColor("#cbd5e1"))
        self.chart.legend().setFont(QFont("Segoe UI", 9))
        self.chart.setMargins(QMargins(0, 0, 0, 0))
        self.chart.layout().setContentsMargins(0, 0, 0, 0)

        self.chart_view = QChartView(self.chart)
        self.chart_view.setRenderHint(QPainter.Antialiasing)
        self.chart_view.setFixedHeight(150)
        self.chart_view.setStyleSheet("background: transparent;")
        content_box.addWidget(self.chart_view, 3)

        # 2. Metrik Kutusu
        metric_box = QVBoxLayout()
        metric_box.setAlignment(Qt.AlignVCenter)
        metric_box.setSpacing(6)

        self.number_lbl = QLabel("800.890")
        self.number_lbl.setStyleSheet("font-size: 32px; font-weight: 900; color: #fbbf24; letter-spacing: 0.5px;")

        self.desc_lbl = QLabel(
            "Toplam Kümülatif Üretim ve Hammadde Tüketim Dengesi.\n"
            "Emniyet stoku seviyesi stabil seyretmektedir."
        )
        self.desc_lbl.setWordWrap(True)
        self.desc_lbl.setStyleSheet("font-size: 11px; color: #cbd5e1; line-height: 1.4;")

        # Stok rozetleri
        badges_layout = QHBoxLayout()
        badges_layout.setSpacing(8)

        self.badge_raw = QLabel("Hammadde: 45.200 Kg")
        self.badge_raw.setStyleSheet("background: rgba(16, 185, 129, 0.2); color: #34d399; font-size: 11px; font-weight: 800; padding: 5px 10px; border-radius: 6px; border: 1px solid rgba(16, 185, 129, 0.3);")

        self.badge_stock = QLabel("Mamul Stok: 88.400 Ad.")
        self.badge_stock.setStyleSheet("background: rgba(56, 189, 248, 0.2); color: #38bdf8; font-size: 11px; font-weight: 800; padding: 5px 10px; border-radius: 6px; border: 1px solid rgba(56, 189, 248, 0.3);")

        badges_layout.addWidget(self.badge_raw)
        badges_layout.addWidget(self.badge_stock)
        badges_layout.addStretch()

        metric_box.addWidget(self.number_lbl)
        metric_box.addWidget(self.desc_lbl)
        metric_box.addLayout(badges_layout)
        content_box.addLayout(metric_box, 2)

        self.main_layout.addLayout(content_box)

        # Eksenler
        grid_pen = QPen(QColor("#252d3d"))
        grid_pen.setWidth(1)

        self.axis_x = QValueAxis()
        self.axis_x.setLabelsColor(QColor("#cbd5e1"))
        self.axis_x.setGridLinePen(grid_pen)
        self.axis_x.setLabelFormat("%d")
        self.axis_x.setRange(1, 10)

        self.axis_y = QValueAxis()
        self.axis_y.setLabelsColor(QColor("#cbd5e1"))
        self.axis_y.setGridLinePen(grid_pen)
        self.axis_y.setLabelFormat("%d")

        self.chart.addAxis(self.axis_x, Qt.AlignBottom)
        self.chart.addAxis(self.axis_y, Qt.AlignLeft)

    def update_data(self, curve_data: Dict[str, Any]):
        self.chart.removeAllSeries()

        # 1. Ürün Çıktısı Spline Eğrisi (Amber)
        series_prod = QSplineSeries()
        series_prod.setName("Mamul Çıktısı")
        pen_prod = QPen(QColor(AMBER_ACCENT))
        pen_prod.setWidth(3)
        series_prod.setPen(pen_prod)

        # 2. Hammadde Tüketim Eğrisi (Yeşil)
        series_mat = QSplineSeries()
        series_mat.setName("Hammadde Stoku")
        pen_mat = QPen(QColor(COLOR_GREEN))
        pen_mat.setWidth(3)
        series_mat.setPen(pen_mat)

        # 3. Emniyet Stoku Eğrisi (Cyan)
        series_safe = QSplineSeries()
        series_safe.setName("Emniyet Eşiği")
        pen_safe = QPen(QColor(COLOR_CYAN))
        pen_safe.setWidth(2)
        pen_safe.setStyle(Qt.DashLine)
        series_safe.setPen(pen_safe)

        prods = curve_data.get("product_outputs", [])
        mats = curve_data.get("raw_material_kg", [])
        safes = curve_data.get("safety_stock", [])

        min_val = 999999
        max_val = 0

        for i in range(len(prods)):
            x = i + 1
            p_val = prods[i]
            m_val = mats[i]
            s_val = safes[i]

            series_prod.append(x, p_val)
            series_mat.append(x, m_val)
            series_safe.append(x, s_val)

            min_val = min(min_val, p_val, m_val, s_val)
            max_val = max(max_val, p_val, m_val, s_val)

        self.chart.addSeries(series_prod)
        self.chart.addSeries(series_mat)
        self.chart.addSeries(series_safe)

        series_prod.attachAxis(self.axis_x)
        series_prod.attachAxis(self.axis_y)
        series_mat.attachAxis(self.axis_x)
        series_mat.attachAxis(self.axis_y)
        series_safe.attachAxis(self.axis_x)
        series_safe.attachAxis(self.axis_y)

        self.axis_x.setRange(1, max(2, len(prods)))
        self.axis_y.setRange(max(0, min_val * 0.8), max_val * 1.15)

        self.number_lbl.setText(curve_data.get("headline_metric", "800.890"))
        self.badge_raw.setText(f"Hammadde: {curve_data.get('current_raw_material_stock', '45.200 Kg')}")
