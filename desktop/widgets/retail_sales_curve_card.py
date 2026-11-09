"""
Sabah Brifingi AI — Şarküteri Gün İçi Satış ve Yoğunluk Eğrisi Kartı (Koyu Tema)
Spline eğrisi, tezgâh yoğunluğu, ciro akışı ve ortalama sepet metrikleri.
"""

from typing import List, Dict, Any
from PySide6.QtWidgets import (
    QFrame, QVBoxLayout, QHBoxLayout, QLabel, QWidget
)
from PySide6.QtCore import Qt, QPointF, QMargins
from PySide6.QtGui import QPainter, QColor, QPen, QFont
from PySide6.QtCharts import (
    QChart, QChartView, QSplineSeries, QValueAxis, QCategoryAxis
)
from desktop.theme import CARD_BG, CARD_BORDER, TEXT_BRIGHT, TEXT_MUTED, COLOR_CYAN, COLOR_GREEN, AMBER_BRIGHT


class RetailSalesCurveCard(QFrame):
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
        self.main_layout.setSpacing(10)

        # Kart Başlığı
        header = QHBoxLayout()
        title_lbl = QLabel("📈 Gün İçi Satış & Tezgâh Yoğunluk Akışı")
        title_lbl.setStyleSheet(f"font-size: 14px; font-weight: 800; color: {TEXT_BRIGHT};")
        dots = QLabel("•••")
        dots.setStyleSheet("color: #64748b; font-weight: 800;")
        header.addWidget(title_lbl)
        header.addStretch()
        header.addWidget(dots)
        self.main_layout.addLayout(header)

        # İçerik Alanı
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

        self.number_lbl = QLabel("70.000,00 TL")
        self.number_lbl.setStyleSheet(f"font-size: 30px; font-weight: 900; color: {AMBER_BRIGHT}; letter-spacing: 0.5px;")

        self.desc_lbl = QLabel(
            "Toplam Kümülatif Günlük Satış Hacmi.\n"
            "Tezgâh yoğunluğu 16:30 – 19:30 saatleri arasında tepe noktasına ulaşmıştır."
        )
        self.desc_lbl.setWordWrap(True)
        self.desc_lbl.setStyleSheet(f"font-size: 11px; color: {TEXT_MUTED}; line-height: 1.4;")

        # Rozetler
        badges_layout = QHBoxLayout()
        badges_layout.setSpacing(8)

        self.badge_tickets = QLabel("🧾 218 Satış Belgesi")
        self.badge_tickets.setStyleSheet("background: rgba(16, 185, 129, 0.2); color: #34d399; font-size: 11px; font-weight: 800; padding: 5px 10px; border-radius: 6px; border: 1px solid rgba(16, 185, 129, 0.3);")

        self.badge_basket = QLabel("🧺 Ort. İşlem: 321,00 TL")
        self.badge_basket.setStyleSheet("background: rgba(56, 189, 248, 0.2); color: #38bdf8; font-size: 11px; font-weight: 800; padding: 5px 10px; border-radius: 6px; border: 1px solid rgba(56, 189, 248, 0.3);")

        badges_layout.addWidget(self.badge_tickets)
        badges_layout.addWidget(self.badge_basket)
        badges_layout.addStretch()

        metric_box.addWidget(self.number_lbl)
        metric_box.addWidget(self.desc_lbl)
        metric_box.addLayout(badges_layout)
        content_box.addLayout(metric_box, 2)

        self.main_layout.addLayout(content_box)

        # Eksenler
        grid_pen = QPen(QColor("#252d3d"))
        grid_pen.setWidth(1)

        self.axis_x = QCategoryAxis()
        self.axis_x.setLabelsColor(QColor("#94a3b8"))
        self.axis_x.setGridLinePen(grid_pen)
        self.axis_x.setLabelsFont(QFont("Segoe UI", 8))

        self.axis_y = QValueAxis()
        self.axis_y.setLabelsColor(QColor("#94a3b8"))
        self.axis_y.setGridLinePen(grid_pen)
        self.axis_y.setLabelFormat("%.0f TL")
        self.axis_y.setLabelsFont(QFont("Segoe UI", 8))

        self.chart.addAxis(self.axis_x, Qt.AlignBottom)
        self.chart.addAxis(self.axis_y, Qt.AlignLeft)

    def update_data(self, trend_slots: List[Dict[str, Any]], total_turnover_str: str = "70.000,00 TL", total_tickets: int = 218, avg_basket_str: str = "321,00 TL"):
        self.chart.removeAllSeries()
        self.number_lbl.setText(total_turnover_str)
        self.badge_tickets.setText(f"🧾 {total_tickets} Satış Belgesi")
        self.badge_basket.setText(f"🧺 Ort. İşlem: {avg_basket_str}")

        if not trend_slots:
            return

        # 1. Kümülatif Ciro Eğrisi (Elektrik Camgöbeği)
        series_turnover = QSplineSeries()
        series_turnover.setName("Kümülatif Ciro (TL)")
        pen1 = QPen(QColor(COLOR_CYAN))
        pen1.setWidth(3)
        series_turnover.setPen(pen1)

        # 2. İşlem Yoğunluk Eğrisi (Zümrüt Yeşil - Scaled)
        series_tickets = QSplineSeries()
        series_tickets.setName("İşlem Hacmi")
        pen2 = QPen(QColor(COLOR_GREEN))
        pen2.setWidth(2)
        pen2.setStyle(Qt.DashLine)
        series_tickets.setPen(pen2)

        max_val = 1000.0
        for idx, s in enumerate(trend_slots):
            val = s["cumulative_turnover"]
            series_turnover.append(QPointF(float(idx), val))
            max_val = max(max_val, val)

        self.chart.addSeries(series_turnover)
        series_turnover.attachAxis(self.axis_x)
        series_turnover.attachAxis(self.axis_y)

        self.axis_y.setRange(0, max_val * 1.15)
        self.axis_x.setRange(0, len(trend_slots) - 1)

