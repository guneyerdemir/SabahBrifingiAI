"""
Sabah Brifingi AI — Perakende Dashboard Ciro & Şube Kek Grafiği Kartı
Sol üst panel:
- Toplam Ciro, Fiş Adedi, Ortalama Sepet
- Şube Ciroları Dağılımı (Kek/Pasta Grafiği - QPieSeries)
"""

from typing import List, Dict, Any
from PySide6.QtWidgets import (
    QFrame, QVBoxLayout, QHBoxLayout, QLabel, QWidget
)
from PySide6.QtCore import Qt, QMargins
from PySide6.QtGui import QPainter, QColor, QFont
from PySide6.QtCharts import QChart, QChartView, QPieSeries, QPieSlice

from desktop.theme import (
    CARD_BG, CARD_BORDER, TEXT_BRIGHT, TEXT_MUTED,
    COLOR_CYAN, COLOR_GREEN, AMBER_BRIGHT
)


class RetailTurnoverPieCard(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setStyleSheet(f"""
            QFrame {{
                background-color: {CARD_BG};
                border: 1px solid {CARD_BORDER};
                border-radius: 8px;
            }}
        """)
        self.setFixedHeight(230)
        self._init_ui()

    def _init_ui(self):
        main_layout = QHBoxLayout(self)
        main_layout.setContentsMargins(12, 10, 12, 10)
        main_layout.setSpacing(12)

        # ---------------------------------------------------------------------
        # Sol Taraf: Ciro KPI Metrikleri
        # ---------------------------------------------------------------------
        kpi_widget = QWidget()
        kpi_widget.setFixedWidth(185)
        kpi_layout = QVBoxLayout(kpi_widget)
        kpi_layout.setContentsMargins(0, 0, 0, 0)
        kpi_layout.setSpacing(4)

        t_lbl = QLabel("💰 TOPLAM CİRO")
        t_lbl.setStyleSheet(f"font-size: 11px; font-weight: 800; color: {COLOR_CYAN}; letter-spacing: 0.5px;")

        self.val_turnover = QLabel("0,00 TL")
        self.val_turnover.setStyleSheet(f"font-size: 19px; font-weight: 900; color: {TEXT_BRIGHT};")

        self.lbl_receipts = QLabel("0 İşlem Kaydı")
        self.lbl_receipts.setStyleSheet(f"font-size: 11px; font-weight: 600; color: {TEXT_MUTED};")

        self.lbl_basket = QLabel("Ort. İşlem: 0,00 TL")
        self.lbl_basket.setStyleSheet(f"font-size: 11px; font-weight: 600; color: #a78bfa;")

        kpi_layout.addWidget(t_lbl)
        kpi_layout.addWidget(self.val_turnover)
        kpi_layout.addWidget(self.lbl_receipts)
        kpi_layout.addWidget(self.lbl_basket)
        kpi_layout.addStretch()

        # Altında mini açıklama
        desc = QLabel("Şube ciro payları kek grafiği")
        desc.setStyleSheet(f"font-size: 9px; color: {TEXT_MUTED}; font-style: italic;")
        kpi_layout.addWidget(desc)

        main_layout.addWidget(kpi_widget)

        # ---------------------------------------------------------------------
        # Sağ Taraf: Kek Grafiği (QPieSeries)
        # ---------------------------------------------------------------------
        self.series = QPieSeries()
        self.series.setHoleSize(0.38)  # Modern Donut/Kek görünümü

        self.chart = QChart()
        self.chart.addSeries(self.series)
        self.chart.setTitle("Şube Ciro Dağılımı")
        self.chart.setTitleFont(QFont("Segoe UI", 10, QFont.Bold))
        self.chart.setTitleBrush(QColor(TEXT_BRIGHT))
        self.chart.setBackgroundVisible(False)
        self.chart.setMargins(QMargins(0, 0, 0, 0))

        # Lejant
        legend = self.chart.legend()
        legend.setVisible(True)
        legend.setAlignment(Qt.AlignRight)
        legend.setFont(QFont("Segoe UI", 8, QFont.DemiBold))
        legend.setLabelColor(QColor(TEXT_BRIGHT))

        self.chart_view = QChartView(self.chart)
        self.chart_view.setRenderHint(QPainter.Antialiasing)
        self.chart_view.setStyleSheet("background: transparent;")

        main_layout.addWidget(self.chart_view, 1)

    def update_data(self, gross_turnover: float, receipt_count: int, avg_basket: float, pie_data: List[Dict[str, Any]]):
        gross_str = f"{gross_turnover:,.2f} TL".replace(",", "X").replace(".", ",").replace("X", ".")
        basket_str = f"{avg_basket:,.2f} TL".replace(",", "X").replace(".", ",").replace("X", ".")
        self.val_turnover.setText(gross_str)
        self.lbl_receipts.setText(f"📄 {receipt_count:,} Satış Belgesi".replace(",", "."))
        self.lbl_basket.setText(f"📊 Ort. İşlem: {basket_str}")

        self.series.clear()
        colors = [COLOR_CYAN, COLOR_GREEN, AMBER_BRIGHT, "#ec4899", "#8b5cf6"]

        for idx, item in enumerate(pie_data):
            name = item.get("name", "Şube")
            pct = item.get("pct", 0.0)
            val = item.get("turnover", 0.0)
            
            slice_item = self.series.append(f"{name} (%{pct:.1f})", val)
            color_hex = item.get("color", colors[idx % len(colors)])
            slice_item.setColor(QColor(color_hex))
            slice_item.setBorderColor(QColor("#0f172a"))
            slice_item.setBorderWidth(1)
            slice_item.setLabelVisible(False)  # Lejantta net görünüyor, grafiğin içi temiz kalsın
