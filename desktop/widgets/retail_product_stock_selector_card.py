"""
Sabah Brifingi AI — Malzeme Seçimli Stok Grafiği Kartı
Sol alt panel:
- Açılır seçme listesinde (QComboBox) tüm malzemeler (kritik olanlar en başta ⚠️ işaretli)
- Seçilen ürünün toplam stoku ve emniyet stoku karşılaştırması
- Şubelere göre stok dağılımını gösteren renkli çubuk grafiği (QBarSeries)
"""

from typing import List, Dict, Any
from PySide6.QtWidgets import (
    QFrame, QVBoxLayout, QHBoxLayout, QLabel, QComboBox, QWidget
)
from PySide6.QtCore import Qt, QMargins
from PySide6.QtGui import QPainter, QColor, QFont
from PySide6.QtCharts import (
    QChart, QChartView, QBarSeries, QBarSet, QBarCategoryAxis, QValueAxis
)

from desktop.data_service import DataService
from desktop.theme import (
    CARD_BG, CARD_BORDER, TEXT_BRIGHT, TEXT_MUTED,
    COLOR_CYAN, COLOR_GREEN, COLOR_RED, AMBER_BRIGHT
)


class RetailProductStockSelectorCard(QFrame):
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
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(12, 10, 12, 10)
        main_layout.setSpacing(6)

        # ---------------------------------------------------------------------
        # 1. Başlık ve Açılır Liste (QComboBox)
        # ---------------------------------------------------------------------
        top_row = QHBoxLayout()
        top_row.setContentsMargins(0, 0, 0, 0)
        top_row.setSpacing(8)

        lbl = QLabel("📦 STOK & MALZEME:")
        lbl.setStyleSheet(f"font-size: 11px; font-weight: 800; color: {COLOR_CYAN};")

        self.combo_products = QComboBox()
        self.combo_products.setStyleSheet(f"""
            QComboBox {{
                background-color: #1e293b;
                color: {TEXT_BRIGHT};
                border: 1px solid #334155;
                border-radius: 4px;
                padding: 3px 8px;
                font-size: 11px;
                font-weight: 600;
            }}
            QComboBox::drop-down {{
                border: none;
                width: 20px;
            }}
            QComboBox QAbstractItemView {{
                background-color: #1e293b;
                color: {TEXT_BRIGHT};
                selection-background-color: #3b82f6;
                selection-color: #ffffff;
                border: 1px solid #334155;
            }}
        """)
        self.combo_products.currentIndexChanged.connect(self._on_product_selected)

        top_row.addWidget(lbl)
        top_row.addWidget(self.combo_products, 1)
        main_layout.addLayout(top_row)

        # ---------------------------------------------------------------------
        # 2. Ürün Stok Özeti ve Kritik Uyarı Rozeti
        # ---------------------------------------------------------------------
        summary_row = QHBoxLayout()
        summary_row.setContentsMargins(0, 0, 0, 0)

        self.lbl_stock_summary = QLabel("Mevcut: 0 KG | Emniyet: 0 KG")
        self.lbl_stock_summary.setStyleSheet(f"font-size: 11px; font-weight: 700; color: {TEXT_MUTED};")

        self.lbl_status_badge = QLabel("STOK GÜVENLİ")
        self.lbl_status_badge.setStyleSheet(f"""
            background-color: rgba(16, 185, 129, 0.2);
            color: {COLOR_GREEN};
            border: 1px solid {COLOR_GREEN};
            border-radius: 4px;
            padding: 2px 6px;
            font-size: 9px;
            font-weight: 800;
        """)

        summary_row.addWidget(self.lbl_stock_summary)
        summary_row.addStretch()
        summary_row.addWidget(self.lbl_status_badge)
        main_layout.addLayout(summary_row)

        # ---------------------------------------------------------------------
        # 3. Şube Dağılım Bar Grafiği (QChart)
        # ---------------------------------------------------------------------
        self.chart = QChart()
        self.chart.setBackgroundVisible(False)
        self.chart.setMargins(QMargins(0, 0, 0, 0))
        self.chart.legend().setVisible(False)

        self.axis_x = QBarCategoryAxis()
        self.axis_x.setLabelsColor(QColor(TEXT_MUTED))
        self.axis_x.setLabelsFont(QFont("Segoe UI", 8, QFont.Bold))
        self.axis_x.setGridLineVisible(False)

        self.axis_y = QValueAxis()
        self.axis_y.setLabelsColor(QColor(TEXT_MUTED))
        self.axis_y.setLabelsFont(QFont("Segoe UI", 7))
        self.axis_y.setGridLineColor(QColor("#2d3748"))
        self.axis_y.setLabelFormat("%.0f")

        self.chart.addAxis(self.axis_x, Qt.AlignBottom)
        self.chart.addAxis(self.axis_y, Qt.AlignLeft)

        self.chart_view = QChartView(self.chart)
        self.chart_view.setRenderHint(QPainter.Antialiasing)
        self.chart_view.setStyleSheet("background: transparent;")
        main_layout.addWidget(self.chart_view, 1)

    def populate_products(self, products_list: List[Dict[str, Any]]):
        self.combo_products.blockSignals(True)
        self.combo_products.clear()
        for p in products_list:
            self.combo_products.addItem(p["display_name"], p["id"])
        self.combo_products.blockSignals(False)

        if products_list:
            self.combo_products.setCurrentIndex(0)
            self._load_product_data(products_list[0]["id"])

    def _on_product_selected(self, index: int):
        if index < 0:
            return
        prod_id = self.combo_products.currentData()
        if prod_id:
            self._load_product_data(prod_id)

    def _load_product_data(self, product_id: str):
        data = DataService.get_retail_product_stock_chart_data(product_id)
        total = data.get("total_stock", 0.0)
        min_st = data.get("min_stock", 0.0)
        unit = data.get("unit", "KG")
        is_crit = data.get("is_critical", False)

        self.lbl_stock_summary.setText(f"Toplam: {total:.1f} {unit} | Emniyet Eşiği: {min_st:.1f} {unit}")

        if is_crit:
            self.lbl_status_badge.setText("🚨 KRİTİK EŞİK ALTINDA")
            self.lbl_status_badge.setStyleSheet(f"""
                background-color: rgba(239, 68, 68, 0.2);
                color: {COLOR_RED};
                border: 1px solid {COLOR_RED};
                border-radius: 4px;
                padding: 2px 6px;
                font-size: 9px;
                font-weight: 800;
            """)
        else:
            self.lbl_status_badge.setText("✅ STOK YETERLİ")
            self.lbl_status_badge.setStyleSheet(f"""
                background-color: rgba(16, 185, 129, 0.2);
                color: {COLOR_GREEN};
                border: 1px solid {COLOR_GREEN};
                border-radius: 4px;
                padding: 2px 6px;
                font-size: 9px;
                font-weight: 800;
            """)

        # Bar grafiğini güncelle
        self.chart.removeAllSeries()
        branches = data.get("branches", [])
        if not branches:
            return

        bar_set = QBarSet("Stok")
        bar_set.setColor(QColor(COLOR_RED if is_crit else COLOR_CYAN))
        bar_set.setBorderColor(QColor("#0f172a"))

        categories = []
        max_val = min_st

        for b in branches:
            categories.append(b["branch_name"])
            qty = b["quantity"]
            bar_set.append(qty)
            if qty > max_val:
                max_val = qty

        series = QBarSeries()
        series.append(bar_set)
        series.setLabelsVisible(True)
        series.setLabelsFormat("@value " + unit)
        series.setLabelsPosition(QBarSeries.LabelsOutsideEnd)

        self.chart.addSeries(series)
        series.attachAxis(self.axis_x)
        series.attachAxis(self.axis_y)

        self.axis_x.setCategories(categories)
        self.axis_y.setRange(0, max_val * 1.25 if max_val > 0 else 10)
