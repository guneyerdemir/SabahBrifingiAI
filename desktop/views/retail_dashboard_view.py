"""
Sabah Brifingi AI — Şarküteri & Perakende Ergonomik Kokpit Dashboard Görünümü
Kullanıcı Direktifine Göre Tam Yerleşim:
- [Sol Üst]: Toplam Ciro, Fiş, Ortalama Sepet ve Şube Ciroları Kek Grafiği (QPieSeries)
- [Sağ Üst]: SKT Yaklaşan Ürünler Listesi (Kalan gün rozetleri, risk tutarı)
- [Sol Alt]: Malzeme Seçici Açılır Liste (QComboBox) ve Ürün Stok Dağılım Grafiği (QBarSeries)
- [Sağ Alt]: Tezgâh Fire Rakamları ve Şube Bazlı Fire Yüzdeleri
- [En Alt Tam Satır]: Şube Bazlı Satış Hedefi vs. Gerçekleşen Ciro Grafiği (QBarSeries)
"""

from datetime import date
from decimal import Decimal
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout
)
from PySide6.QtCore import Qt

from desktop.data_service import DataService
from desktop.widgets.retail_turnover_pie_card import RetailTurnoverPieCard
from desktop.widgets.retail_approaching_expiry_card import RetailApproachingExpiryCard
from desktop.widgets.retail_product_stock_selector_card import RetailProductStockSelectorCard
from desktop.widgets.retail_spoilage_card import RetailSpoilageCard
from desktop.widgets.retail_target_actual_card import RetailTargetVsActualCard


class RetailDashboardView(QWidget):
    def __init__(self, current_date: date, parent=None):
        super().__init__(parent)
        self.current_date = current_date
        self._init_ui()
        self.refresh_data(self.current_date)

    def _init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(10, 6, 10, 8)
        main_layout.setSpacing(8)

        # ---------------------------------------------------------------------
        # 1. Satır: [Sol Üst: Ciro & Şube Kek Grafiği] + [Sağ Üst: SKT Yaklaşanlar]
        # ---------------------------------------------------------------------
        row1 = QHBoxLayout()
        row1.setSpacing(8)

        self.card_turnover_pie = RetailTurnoverPieCard()
        self.card_expiry_list = RetailApproachingExpiryCard()

        row1.addWidget(self.card_turnover_pie, 5)
        row1.addWidget(self.card_expiry_list, 5)
        main_layout.addLayout(row1)

        # ---------------------------------------------------------------------
        # 2. Satır: [Sol Alt: Malzeme Seçimli Stok Grafiği] + [Sağ Alt: Fire Analizi]
        # ---------------------------------------------------------------------
        row2 = QHBoxLayout()
        row2.setSpacing(8)

        self.card_stock_selector = RetailProductStockSelectorCard()
        self.card_spoilage = RetailSpoilageCard()

        row2.addWidget(self.card_stock_selector, 5)
        row2.addWidget(self.card_spoilage, 5)
        main_layout.addLayout(row2)

        # ---------------------------------------------------------------------
        # 3. Satır: [En Alt Tam Satır: Şube Hedef vs Gerçekleşen Ciro]
        # ---------------------------------------------------------------------
        self.card_target_actual = RetailTargetVsActualCard()
        main_layout.addWidget(self.card_target_actual)

    def refresh_data(self, target_date: date):
        self.current_date = target_date

        try:
            # 1. Sabah Brifingi Özeti (Ciro, Fiş, Sepet)
            briefing = DataService.get_retail_briefing(self.current_date)
            summary = briefing.get("chain_summary", {})

            gross_val = float(summary.get("gross_turnover", Decimal("0.00")))
            rcount = summary.get("receipt_count", 0)
            avg_basket_val = float(summary.get("average_basket_size", Decimal("0.00")))

            # 2. Şube Ciroları Kek Grafiği Verisi
            pie_data = DataService.get_retail_branch_turnover_pie(self.current_date)
            self.card_turnover_pie.update_data(gross_val, rcount, avg_basket_val, pie_data)

            # 3. SKT Yaklaşan Ürünler Listesi Verisi
            expiry_data = DataService.get_retail_expiry_risk_distribution()
            urgent_items = expiry_data.get("urgent_items", [])
            self.card_expiry_list.update_data(urgent_items)

            # 4. Kritik Stok & Malzeme Listesi
            products = DataService.get_retail_products_with_stock()
            self.card_stock_selector.populate_products(products)

            # 5. Fire Rakamları ve Şube Bazlı Fire Yüzdeleri
            spoilage_data = DataService.get_retail_spoilage_dashboard_data(self.current_date)
            self.card_spoilage.update_data(spoilage_data)

            # 6. Şube Hedef vs Gerçekleşen Ciro Verisi
            target_actual_data = DataService.get_retail_branch_target_vs_actual(self.current_date)
            self.card_target_actual.update_data(target_actual_data)

        except Exception as e:
            import logging
            logging.error(f"RetailDashboardView refresh error: {e}", exc_info=True)
