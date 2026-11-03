"""
Sabah Brifingi AI — Ana Dashboard Görünümü
Kullanıcının paylaştığı referans paneliyle 1:1 örtüşen yerleşim:
- Sol: Makine Gerçekleşme Çubukları & Toplam Çıktı Değeri
- Orta: Duruş & Kayıp Pareto Donut Grafiği
- Sağ: Son Sipariş Takip Listesi & Gün Gün Hedef vs Gerçekleşen Grafiği
- Alt: Ürün - Hammadde Stok Durum Eğrisi (Spline Curve)
"""

from datetime import date
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QScrollArea, QFrame, QSizePolicy
)
from PySide6.QtCore import Qt

from desktop.data_service import DataService
from desktop.widgets.progress_card import MachineProgressCard, TotalOutputCard
from desktop.widgets.donut_card import DonutChartCard
from desktop.widgets.orders_card import OrdersSummaryCard
from desktop.widgets.bar_chart_card import DailyTrendBarChartCard
from desktop.widgets.spline_curve_card import StockCurveCard

class DashboardView(QWidget):
    def __init__(self, current_date: date, parent=None):
        super().__init__(parent)
        self.current_date = current_date
        self._init_ui()
        self.refresh_data(self.current_date)

    def _init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(10, 4, 10, 10)
        main_layout.setSpacing(12)

        # Scroll Alanı (Tüm ekran çözünürlüklerine uyum için)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setStyleSheet("background: transparent;")

        container = QWidget()
        container.setStyleSheet("background: transparent;")
        grid_layout = QVBoxLayout(container)
        grid_layout.setContentsMargins(0, 0, 0, 0)
        grid_layout.setSpacing(12)

        # 1. Üst Kısım: 3 Kolonlu Ana Grid
        top_row = QHBoxLayout()
        top_row.setSpacing(12)

        # Kolon 1 (Sol): Skills Earned + All Time Earnings
        col_left = QVBoxLayout()
        col_left.setSpacing(12)
        self.progress_card = MachineProgressCard()
        self.output_card = TotalOutputCard()
        col_left.addWidget(self.progress_card, 3)
        col_left.addWidget(self.output_card, 1)
        top_row.addLayout(col_left, 3)

        # Kolon 2 (Orta): Monthly investment (Donut)
        col_center = QVBoxLayout()
        col_center.setSpacing(12)
        self.donut_card = DonutChartCard()
        col_center.addWidget(self.donut_card)
        top_row.addLayout(col_center, 3)

        # Kolon 3 (Sağ): Last sales + Activity
        col_right = QVBoxLayout()
        col_right.setSpacing(12)
        self.orders_card = OrdersSummaryCard()
        self.bar_chart_card = DailyTrendBarChartCard()
        col_right.addWidget(self.orders_card, 1)
        col_right.addWidget(self.bar_chart_card, 1)
        top_row.addLayout(col_right, 3)

        grid_layout.addLayout(top_row)

        # 2. Alt Kısım: World Activity (Ürün - Hammadde Stok Eğrisi)
        self.stock_card = StockCurveCard()
        grid_layout.addWidget(self.stock_card)

        scroll.setWidget(container)
        main_layout.addWidget(scroll)

    def refresh_data(self, target_date: date):
        self.current_date = target_date

        # 1. Makine Gerçekleşmeleri
        machines = DataService.get_machine_attainments(target_date)
        self.progress_card.update_data(machines)

        # 2. Toplam Çıktı / Değer
        metric = DataService.get_total_output_metric(target_date)
        self.output_card.set_value(metric["formatted_val"], metric["total_qty"])

        # 3. Duruş Donut Dağılımı
        downtime_causes = DataService.get_downtime_distribution(target_date)
        self.donut_card.update_data(downtime_causes)

        # 4. Kritik Siparişler
        orders = DataService.get_recent_orders(limit=4)
        self.orders_card.update_data(orders)

        # 5. Gün Gün Hedef vs Gerçekleşen (Son 7 gün)
        trend = DataService.get_daily_trend_series(num_days=7, end_date=target_date)
        self.bar_chart_card.update_data(trend)

        # 6. Ürün - Hammadde Stok Eğrisi
        stock_curve = DataService.get_product_stock_curve(num_days=10, end_date=target_date)
        self.stock_card.update_data(stock_curve)
