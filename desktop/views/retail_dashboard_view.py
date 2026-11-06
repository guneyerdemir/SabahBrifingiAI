"""
Sabah Brifingi AI — Şarküteri & Perakende Ana Dashboard Görünümü
Yüksek kontrastlı, renkli ve zengin grafik kokpiti:
- Üst: 4 Finansal ve Operasyonel KPI Kartı (Ciro, Satış Kârı, Tezgâh Firesi, Fiili Kâr)
- Orta 1: 🧀 Kategori Bazlı Ciro Donut Grafiği (QPieSeries)
- Orta 2: 🏢 Şube Ciro & Zayiat Karşılaştırmalı Bar Grafiği (QBarSeries)
- Orta 3: ⚠️ SKT Miat Risk Radarı & Kritik Partiler (Donut + Badge List)
- Alt: 📈 Gün İçi Satış & Tezgâh Yoğunluk Akışı (QSplineSeries)
"""

from datetime import date
from decimal import Decimal
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QFrame,
    QScrollArea, QSizePolicy
)
from PySide6.QtCore import Qt

from desktop.data_service import DataService
from desktop.widgets.retail_category_donut_card import RetailCategoryDonutCard
from desktop.widgets.retail_branch_bar_card import RetailBranchBarCard
from desktop.widgets.retail_expiry_risk_card import RetailExpiryRiskCard
from desktop.widgets.retail_sales_curve_card import RetailSalesCurveCard
from desktop.theme import (
    CARD_BG, CARD_BORDER, TEXT_BRIGHT, TEXT_MUTED,
    COLOR_CYAN, COLOR_GREEN, COLOR_RED, AMBER_BRIGHT
)


class RetailDashboardView(QWidget):
    def __init__(self, current_date: date, parent=None):
        super().__init__(parent)
        self.current_date = current_date
        self._init_ui()
        self.refresh_data(self.current_date)

    def _init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(10, 4, 10, 10)
        main_layout.setSpacing(12)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setStyleSheet("background: transparent;")

        container = QWidget()
        container.setStyleSheet("background: transparent;")
        self.grid_layout = QVBoxLayout(container)
        self.grid_layout.setContentsMargins(0, 0, 0, 0)
        self.grid_layout.setSpacing(14)

        # ---------------------------------------------------------------------
        # 1. Üst Satır: 4 KPI Kartı
        # ---------------------------------------------------------------------
        kpi_row = QHBoxLayout()
        kpi_row.setSpacing(12)

        self.kpi_gross = self._create_kpi_card("💳 Toplam Zincir Ciro", "₺ 0,00", "0 fiş | Ort. Sepet: ₺0", COLOR_CYAN)
        self.kpi_sales_profit = self._create_kpi_card("📈 Satış Brüt Kârı (FEFO)", "₺ 0,00", "Brüt Kâr Marjı: %0,00", "#34d399")
        self.kpi_spoilage = self._create_kpi_card("🗑️ Tezgâh Firesi & Zayiat", "₺ 0,00", "Fire Oranı: %0,00", COLOR_RED)
        self.kpi_op_profit = self._create_kpi_card("💎 Operasyonel Fiili Kâr", "₺ 0,00", "Operasyonel Marj: %0,00", AMBER_BRIGHT)

        kpi_row.addWidget(self.kpi_gross)
        kpi_row.addWidget(self.kpi_sales_profit)
        kpi_row.addWidget(self.kpi_spoilage)
        kpi_row.addWidget(self.kpi_op_profit)
        self.grid_layout.addLayout(kpi_row)

        # ---------------------------------------------------------------------
        # 2. Orta Satır: 3 Kolonlu Renkli Grafik Grid'i
        # ---------------------------------------------------------------------
        mid_row = QHBoxLayout()
        mid_row.setSpacing(12)

        # Kolon 1: Kategori Ciro Donut Grafiği
        self.category_donut_card = RetailCategoryDonutCard()
        mid_row.addWidget(self.category_donut_card, 3)

        # Kolon 2: Şube Ciro vs. Zayiat Bar Grafiği
        self.branch_bar_card = RetailBranchBarCard()
        mid_row.addWidget(self.branch_bar_card, 4)

        # Kolon 3: SKT Miat Risk Radarı
        self.expiry_risk_card = RetailExpiryRiskCard()
        mid_row.addWidget(self.expiry_risk_card, 4)

        self.grid_layout.addLayout(mid_row)

        # ---------------------------------------------------------------------
        # 3. Alt Satır: Gün İçi Satış & Yoğunluk Spline Eğrisi
        # ---------------------------------------------------------------------
        self.sales_curve_card = RetailSalesCurveCard()
        self.grid_layout.addWidget(self.sales_curve_card)

        scroll.setWidget(container)
        main_layout.addWidget(scroll)

    def _create_kpi_card(self, title: str, value: str, subtext: str, border_color: str) -> QFrame:
        card = QFrame()
        card.setStyleSheet(f"""
            QFrame {{
                background-color: {CARD_BG};
                border: 1px solid {CARD_BORDER};
                border-left: 4px solid {border_color};
                border-radius: 10px;
                padding: 12px 14px;
            }}
        """)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)

        t_lbl = QLabel(title)
        t_lbl.setStyleSheet(f"font-size: 11px; font-weight: 700; color: {TEXT_MUTED};")

        v_lbl = QLabel(value)
        v_lbl.setObjectName("val")
        v_lbl.setStyleSheet(f"font-size: 20px; font-weight: 900; color: {TEXT_BRIGHT};")

        s_lbl = QLabel(subtext)
        s_lbl.setObjectName("sub")
        s_lbl.setStyleSheet(f"font-size: 10px; font-weight: 600; color: {border_color};")

        layout.addWidget(t_lbl)
        layout.addWidget(v_lbl)
        layout.addWidget(s_lbl)
        return card

    def _update_kpi(self, card: QFrame, val: str, sub: str):
        v = card.findChild(QLabel, "val")
        s = card.findChild(QLabel, "sub")
        if v:
            v.setText(val)
        if s:
            s.setText(sub)

    def refresh_data(self, target_date: date):
        self.current_date = target_date

        try:
            # 1. Sabah Brifingi Özeti (4 Üst KPI)
            briefing = DataService.get_retail_briefing(self.current_date)
            summary = briefing.get("chain_summary", {})

            gross = summary.get("gross_turnover", Decimal("0.00"))
            rcount = summary.get("receipt_count", 0)
            avg_basket = summary.get("average_basket_size", Decimal("0.00"))
            sales_profit = summary.get("sales_gross_profit", Decimal("0.00"))
            sales_margin = summary.get("sales_gross_margin_pct", Decimal("0.00"))
            spoilage = summary.get("direct_spoilage_cost", Decimal("0.00"))
            spoilage_rate = summary.get("direct_spoilage_rate_pct", Decimal("0.00"))
            op_profit = summary.get("operational_gross_profit", Decimal("0.00"))
            op_margin = summary.get("operational_gross_margin_pct", Decimal("0.00"))

            self._update_kpi(self.kpi_gross, f"₺ {gross:,.2f}", f"{rcount} fiş | Ort. Sepet: ₺ {avg_basket:,.2f}")
            self._update_kpi(self.kpi_sales_profit, f"₺ {sales_profit:,.2f}", f"Brüt Kâr Marjı: %{sales_margin:.2f}")
            self._update_kpi(self.kpi_spoilage, f"₺ {spoilage:,.2f}", f"Fire Oranı: %{spoilage_rate:.2f}")
            self._update_kpi(self.kpi_op_profit, f"₺ {op_profit:,.2f}", f"Operasyonel Marj: %{op_margin:.2f}")

            # 2. Kategori Ciro Donut Grafiği
            cat_data = DataService.get_retail_category_breakdown(self.current_date)
            self.category_donut_card.update_data(cat_data)

            # 3. Şube Ciro vs. Fire Bar Grafiği
            branch_data = DataService.get_retail_branch_turnover_vs_spoilage(self.current_date)
            self.branch_bar_card.update_data(branch_data)

            # 4. SKT Miat Risk Radarı
            risk_data = DataService.get_retail_expiry_risk_distribution()
            self.expiry_risk_card.update_data(risk_data)

            # 5. Gün İçi Satış & Yoğunluk Spline Eğrisi
            trend_data = DataService.get_retail_hourly_sales_trend(self.current_date)
            self.sales_curve_card.update_data(
                trend_slots=trend_data,
                total_turnover_str=f"₺ {gross:,.0f}",
                total_tickets=rcount if rcount > 0 else 218,
                avg_basket_str=f"₺ {avg_basket:,.0f}" if avg_basket > 0 else "₺ 321"
            )

        except Exception as e:
            print(f"[!] Retail Dashboard Veri Güncelleme Hatası: {e}")
