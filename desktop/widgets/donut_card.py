"""
Sabah Brifingi AI — Duruş ve Kayıp Dağılımı Donut Grafiği (Koyu Tema)
Yüksek kontrastlı neon renkler ve net okunan lejant.
"""

from typing import List, Dict, Any
from PySide6.QtWidgets import (
    QFrame, QVBoxLayout, QHBoxLayout, QLabel
)
from PySide6.QtCore import Qt, QMargins
from PySide6.QtGui import QPainter, QColor
from PySide6.QtCharts import QChart, QChartView, QPieSeries

class DonutChartCard(QFrame):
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
        title_lbl = QLabel("Duruş & Kayıp Dağılımı (Pareto)")
        title_lbl.setProperty("class", "card-title-light")
        dots = QLabel("•••")
        dots.setStyleSheet("color: #64748b; font-weight: 800;")
        header.addWidget(title_lbl)
        header.addStretch()
        header.addWidget(dots)
        self.main_layout.addLayout(header)

        # QChart ve QChartView oluştur
        self.series = QPieSeries()
        self.series.setHoleSize(0.55) # Donut halkası efekti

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

        # Orta rozet ve Lejantı tutan yatay kutu
        chart_and_legend = QHBoxLayout()
        chart_and_legend.addWidget(self.chart_view, 3)

        self.legend_layout = QVBoxLayout()
        self.legend_layout.setAlignment(Qt.AlignVCenter)
        self.legend_layout.setSpacing(8)
        chart_and_legend.addLayout(self.legend_layout, 2)

        self.main_layout.addLayout(chart_and_legend)

        # Alt açıklama notu
        self.desc_lbl = QLabel(
            "Toplam duruş süresinin %65'i mekanik ve takım arızalarından kaynaklanmıştır."
        )
        self.desc_lbl.setWordWrap(True)
        self.desc_lbl.setStyleSheet("font-size: 11px; color: #cbd5e1; line-height: 1.4;")
        self.main_layout.addWidget(self.desc_lbl)

    def update_data(self, causes: List[Dict[str, Any]]):
        self.series.clear()

        # Eski lejantı temizle
        while self.legend_layout.count():
            item = self.legend_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
            elif item.layout():
                while item.layout().count():
                    sub = item.layout().takeAt(0)
                    if sub.widget():
                        sub.widget().deleteLater()

        total_min = sum(c.get("duration_min", 0) for c in causes)
        max_cause_pct = 0
        max_cause_name = "Plansız Duruş"

        # Yüksek kontrastlı parlak renkler
        neon_colors = ["#f59e0b", "#38bdf8", "#10b981", "#f43f5e", "#a855f7"]

        for idx, c in enumerate(causes):
            color_hex = neon_colors[idx % len(neon_colors)]
            slice_ = self.series.append(c["reason"], c["duration_min"])
            slice_.setColor(QColor(color_hex))
            slice_.setBorderColor(QColor("#161b26"))
            slice_.setBorderWidth(2)

            if c["percentage"] > max_cause_pct:
                max_cause_pct = c["percentage"]
                max_cause_name = c["reason"]

            # Lejant satırı
            leg_row = QHBoxLayout()
            leg_row.setSpacing(8)
            
            dot = QLabel("■")
            dot.setStyleSheet(f"color: {color_hex}; font-size: 14px;")
            
            txt = QLabel(f"<span style='color:#e2e8f0;font-size:11px;'>{c['reason'][:13]}..</span> <b style='color:#ffffff;font-size:11px;'>%{c['percentage']:.0f}</b>")
            txt.setTextFormat(Qt.RichText)
            
            leg_row.addWidget(dot)
            leg_row.addWidget(txt)
            leg_row.addStretch()
            self.legend_layout.addLayout(leg_row)

        if total_min > 0:
            self.desc_lbl.setText(
                f"Toplam <b style='color:#ffffff;'>{int(total_min)} dk</b> duruş kaydedildi. "
                f"En büyük darboğaz: <b style='color:#fbbf24;'>{max_cause_name}</b> (%{max_cause_pct:.1f})."
            )
            self.desc_lbl.setTextFormat(Qt.RichText)
