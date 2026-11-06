"""
Sabah Brifingi AI — Şarküteri Kategori Bazlı Ciro Dağılımı Donut Grafiği (Koyu Tema)
Peynir, Et/Şarküteri, Meze, Zeytin ve Süt reyonlarının ciro paylarını yüksek kontrastlı neon renklerle sunar.
"""

from typing import List, Dict, Any
from PySide6.QtWidgets import (
    QFrame, QVBoxLayout, QHBoxLayout, QLabel, QWidget
)
from PySide6.QtCore import Qt, QMargins
from PySide6.QtGui import QPainter, QColor
from PySide6.QtCharts import QChart, QChartView, QPieSeries, QPieSlice

from desktop.theme import CARD_BG, CARD_BORDER, TEXT_BRIGHT, TEXT_MUTED


class RetailCategoryDonutCard(QFrame):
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
        title_lbl = QLabel("🧀 Kategori Bazlı Ciro Dağılımı")
        title_lbl.setStyleSheet(f"font-size: 14px; font-weight: 800; color: {TEXT_BRIGHT};")
        dots = QLabel("•••")
        dots.setStyleSheet("color: #64748b; font-weight: 800;")
        header.addWidget(title_lbl)
        header.addStretch()
        header.addWidget(dots)
        self.main_layout.addLayout(header)

        # QPieSeries Donut
        self.series = QPieSeries()
        self.series.setHoleSize(0.55)  # Modern donut boşluğu

        self.chart = QChart()
        self.chart.addSeries(self.series)
        self.chart.legend().hide()
        self.chart.setBackgroundVisible(False)
        self.chart.setMargins(QMargins(0, 0, 0, 0))
        self.chart.layout().setContentsMargins(0, 0, 0, 0)

        self.chart_view = QChartView(self.chart)
        self.chart_view.setRenderHint(QPainter.Antialiasing)
        self.chart_view.setFixedHeight(160)
        self.chart_view.setStyleSheet("background: transparent;")

        # Grafik ve Lejantı tutan yatay kutu
        chart_and_legend = QHBoxLayout()
        chart_and_legend.addWidget(self.chart_view, 3)

        self.legend_layout = QVBoxLayout()
        self.legend_layout.setAlignment(Qt.AlignVCenter)
        self.legend_layout.setSpacing(8)
        chart_and_legend.addLayout(self.legend_layout, 2)

        self.main_layout.addLayout(chart_and_legend)

        # Alt açıklama notu
        self.desc_lbl = QLabel("En yüksek ciro katkısı Peynir ve Şarküteri reyonlarından sağlanmaktadır.")
        self.desc_lbl.setWordWrap(True)
        self.desc_lbl.setStyleSheet(f"font-size: 11px; color: {TEXT_MUTED}; line-height: 1.4;")
        self.main_layout.addWidget(self.desc_lbl)

    def update_data(self, categories: List[Dict[str, Any]]):
        self.series.clear()

        # Eski lejant satırlarını temizle
        while self.legend_layout.count():
            item = self.legend_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        if not categories:
            empty_lbl = QLabel("İncelenen tarihte kategori satışı bulunamadı.")
            empty_lbl.setStyleSheet(f"font-size: 11px; color: {TEXT_MUTED};")
            self.legend_layout.addWidget(empty_lbl)
            return

        top_cat = categories[0]
        self.desc_lbl.setText(
            f"En yüksek ciro katkısı %{top_cat['pct']} ile '{top_cat['name']}' reyonundan sağlanmıştır."
        )

        for cat in categories:
            amt = cat["amount"]
            color = cat["color"]
            label = cat["name"]
            pct = cat["pct"]

            pie_slice = self.series.append(label, amt)
            pie_slice.setColor(QColor(color))
            pie_slice.setBorderColor(QColor(CARD_BG))
            pie_slice.setBorderWidth(2)

            # Lejant Satırı
            row = QHBoxLayout()
            row.setSpacing(8)

            dot = QLabel()
            dot.setFixedSize(10, 10)
            dot.setStyleSheet(f"background-color: {color}; border-radius: 5px;")

            txt_box = QVBoxLayout()
            txt_box.setSpacing(1)

            name_lbl = QLabel(label)
            name_lbl.setStyleSheet(f"font-size: 11px; font-weight: 700; color: {TEXT_BRIGHT};")

            val_lbl = QLabel(f"₺ {amt:,.0f} (%{pct})")
            val_lbl.setStyleSheet(f"font-size: 10px; color: {TEXT_MUTED};")

            txt_box.addWidget(name_lbl)
            txt_box.addWidget(val_lbl)

            row.addWidget(dot)
            row.addLayout(txt_box)
            row.addStretch()

            container = QWidget()
            container.setLayout(row)
            self.legend_layout.addWidget(container)

