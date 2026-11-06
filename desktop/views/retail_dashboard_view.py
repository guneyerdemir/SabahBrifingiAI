"""
Sabah Brifingi AI — Şarküteri & Perakende Ana Dashboard Görünümü
- Üst: Çift Kârlılık ve Ciro KPI Kartları (Ciro, Satış Kârı, Tezgâh Firesi, Operasyonel Kâr)
- Orta Sol: Çok Şubeli Ciro, Hedef Gerçekleşme ve Sepet Analizi
- Orta Sağ: Yaklaşan SKT Risk Radarı (Kritik Partiler)
- Alt: Kritik Emniyet Stoğu & Kesim/Hazırlık Özeti
"""

from datetime import date
from decimal import Decimal
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QFrame,
    QScrollArea, QProgressBar, QSizePolicy
)
from PySide6.QtCore import Qt

from desktop.data_service import DataService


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

        # 1. Üst Satır: 4 KPI Kartı
        kpi_row = QHBoxLayout()
        kpi_row.setSpacing(12)

        self.kpi_gross = self._create_kpi_card("💳 Toplam Zincir Ciro", "₺ 0,00", "0 fiş | Ort. Sepet: ₺0", "#38bdf8")
        self.kpi_sales_profit = self._create_kpi_card("📈 Satış Brüt Kârı (FEFO)", "₺ 0,00", "Brüt Kâr Marjı: %0,00", "#34d399")
        self.kpi_spoilage = self._create_kpi_card("🗑️ Tezgâh Firesi & Zayiat", "₺ 0,00", "Fire Oranı: %0,00", "#f87171")
        self.kpi_op_profit = self._create_kpi_card("💎 Operasyonel Fiili Kâr", "₺ 0,00", "Operasyonel Marj: %0,00", "#fbbf24")

        kpi_row.addWidget(self.kpi_gross)
        kpi_row.addWidget(self.kpi_sales_profit)
        kpi_row.addWidget(self.kpi_spoilage)
        kpi_row.addWidget(self.kpi_op_profit)
        self.grid_layout.addLayout(kpi_row)

        # 2. Orta Satır: Şube Performansları (Sol) ve SKT Radarı (Sağ)
        mid_row = QHBoxLayout()
        mid_row.setSpacing(14)

        # Şube Kartı
        self.branch_card = QFrame()
        self.branch_card.setStyleSheet("background-color: #161b26; border: 1px solid #252d3d; border-radius: 10px; padding: 14px;")
        self.branch_layout = QVBoxLayout(self.branch_card)
        self.branch_layout.setSpacing(10)
        
        b_title = QLabel("🏢 Şube Ciro & Hedef Gerçekleşmeleri")
        b_title.setStyleSheet("font-size: 14px; font-weight: 800; color: #ffffff;")
        self.branch_layout.addWidget(b_title)

        self.branches_container = QVBoxLayout()
        self.branches_container.setSpacing(8)
        self.branch_layout.addLayout(self.branches_container)
        mid_row.addWidget(self.branch_card, 5)

        # SKT Risk Radarı
        self.skt_card = QFrame()
        self.skt_card.setStyleSheet("background-color: #161b26; border: 1px solid #252d3d; border-radius: 10px; padding: 14px;")
        self.skt_layout = QVBoxLayout(self.skt_card)
        self.skt_layout.setSpacing(10)

        skt_title = QLabel("⚠️ SKT Risk Radarı (Raf Ömrü Kritik Partiler)")
        skt_title.setStyleSheet("font-size: 14px; font-weight: 800; color: #f87171;")
        self.skt_layout.addWidget(skt_title)

        self.skt_container = QVBoxLayout()
        self.skt_container.setSpacing(6)
        self.skt_layout.addLayout(self.skt_container)
        mid_row.addWidget(self.skt_card, 5)

        self.grid_layout.addLayout(mid_row)

        # 3. Alt Satır: Kritik Stok & Kesim Hazırlık
        bot_row = QHBoxLayout()
        bot_row.setSpacing(14)

        self.stock_alert_card = QFrame()
        self.stock_alert_card.setStyleSheet("background-color: #161b26; border: 1px solid #252d3d; border-radius: 10px; padding: 14px;")
        self.stock_alert_layout = QVBoxLayout(self.stock_alert_card)
        sa_title = QLabel("📦 Kritik Emniyet Seviyesi Stok Uyarıları")
        sa_title.setStyleSheet("font-size: 13px; font-weight: 700; color: #fbbf24;")
        self.stock_alert_layout.addWidget(sa_title)
        self.stock_alert_container = QVBoxLayout()
        self.stock_alert_layout.addLayout(self.stock_alert_container)
        bot_row.addWidget(self.stock_alert_card, 1)

        self.prep_card = QFrame()
        self.prep_card.setStyleSheet("background-color: #161b26; border: 1px solid #252d3d; border-radius: 10px; padding: 14px;")
        self.prep_layout = QVBoxLayout(self.prep_card)
        prep_title = QLabel("🔪 Kesim & Porsiyonlama Maliyet Kapitalizasyonu")
        prep_title.setStyleSheet("font-size: 13px; font-weight: 700; color: #38bdf8;")
        self.prep_layout.addWidget(prep_title)
        self.prep_container = QVBoxLayout()
        self.prep_layout.addLayout(self.prep_container)
        bot_row.addWidget(self.prep_card, 1)

        self.grid_layout.addLayout(bot_row)

        scroll.setWidget(container)
        main_layout.addWidget(scroll)

    def _create_kpi_card(self, title: str, val: str, sub: str, color: str) -> QFrame:
        card = QFrame()
        card.setStyleSheet(f"""
            QFrame {{
                background-color: #161b26;
                border: 1px solid #252d3d;
                border-radius: 10px;
                padding: 12px;
            }}
            QFrame:hover {{
                border: 1px solid {color};
            }}
        """)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(4)

        t_lbl = QLabel(title)
        t_lbl.setStyleSheet("font-size: 11px; font-weight: 700; color: #94a3b8;")
        layout.addWidget(t_lbl)

        v_lbl = QLabel(val)
        v_lbl.setObjectName("kpi_val")
        v_lbl.setStyleSheet(f"font-size: 18px; font-weight: 800; color: {color};")
        layout.addWidget(v_lbl)

        s_lbl = QLabel(sub)
        s_lbl.setObjectName("kpi_sub")
        s_lbl.setStyleSheet("font-size: 10px; color: #cbd5e1;")
        layout.addWidget(s_lbl)

        return card

    def refresh_data(self, target_date: date):
        self.current_date = target_date
        try:
            briefing = DataService.get_retail_briefing(self.current_date)
            cs = briefing.get("chain_summary", {})
            branches = briefing.get("branches", [])
            skt_alerts = briefing.get("skt_alerts", [])
            stock_alerts = briefing.get("stock_alerts", [])

            # 1. KPI Değerleri
            gross_val = cs.get("gross_turnover", 0)
            receipts = cs.get("receipt_count", 0)
            basket = cs.get("average_basket_size", 0)
            sales_profit = cs.get("sales_gross_profit", 0)
            sales_margin = cs.get("sales_gross_margin_pct", 0)
            spoilage_cost = cs.get("direct_spoilage_cost", 0)
            spoilage_rate = cs.get("direct_spoilage_rate_pct", 0)
            op_profit = cs.get("operational_gross_profit", 0)
            op_margin = cs.get("operational_gross_margin_pct", 0)

            self.kpi_gross.findChild(QLabel, "kpi_val").setText(f"₺ {gross_val:,.2f}".replace(",", "X").replace(".", ",").replace("X", "."))
            self.kpi_gross.findChild(QLabel, "kpi_sub").setText(f"{receipts:,} fiş | Ort. Sepet: ₺{basket:,.2f}")

            self.kpi_sales_profit.findChild(QLabel, "kpi_val").setText(f"₺ {sales_profit:,.2f}".replace(",", "X").replace(".", ",").replace("X", "."))
            self.kpi_sales_profit.findChild(QLabel, "kpi_sub").setText(f"Brüt Kâr Marjı: %{sales_margin:.2f}")

            self.kpi_spoilage.findChild(QLabel, "kpi_val").setText(f"₺ {spoilage_cost:,.2f}".replace(",", "X").replace(".", ",").replace("X", "."))
            self.kpi_spoilage.findChild(QLabel, "kpi_sub").setText(f"Tezgâh Fire Oranı: %{spoilage_rate:.2f}")

            self.kpi_op_profit.findChild(QLabel, "kpi_val").setText(f"₺ {op_profit:,.2f}".replace(",", "X").replace(".", ",").replace("X", "."))
            self.kpi_op_profit.findChild(QLabel, "kpi_sub").setText(f"Operasyonel Net Marj: %{op_margin:.2f}")

            # 2. Şube Performans Listesi
            while self.branches_container.count():
                item = self.branches_container.takeAt(0)
                if item.widget():
                    item.widget().deleteLater()

            for b in branches:
                b_frame = QFrame()
                b_frame.setStyleSheet("background-color: #0d1117; border-radius: 6px; padding: 8px;")
                bf_layout = QVBoxLayout(b_frame)
                bf_layout.setContentsMargins(8, 6, 8, 6)
                bf_layout.setSpacing(4)

                bh = QHBoxLayout()
                name_lbl = QLabel(f"🏬 {b['branch_name']}")
                name_lbl.setStyleSheet("font-size: 12px; font-weight: 700; color: #ffffff;")
                turnover_lbl = QLabel(f"₺ {b['gross_turnover']:,.2f} / Hedef: ₺ {b['target_turnover']:,.0f}")
                turnover_lbl.setStyleSheet("font-size: 11px; color: #38bdf8;")
                bh.addWidget(name_lbl)
                bh.addStretch()
                bh.addWidget(turnover_lbl)
                bf_layout.addLayout(bh)

                pbar = QProgressBar()
                pbar.setFixedHeight(6)
                pbar.setTextVisible(False)
                att_pct = min(100, int(b.get("attainment_pct", 0)))
                pbar.setValue(att_pct)
                pbar.setStyleSheet(f"""
                    QProgressBar {{
                        background-color: #1e293b;
                        border-radius: 3px;
                    }}
                    QProgressBar::chunk {{
                        background-color: {'#34d399' if att_pct >= 80 else '#fbbf24' if att_pct >= 50 else '#f87171'};
                        border-radius: 3px;
                    }}
                """)
                bf_layout.addWidget(pbar)

                info_h = QHBoxLayout()
                fi_lbl = QLabel(f"Gerçekleşme: %{b.get('attainment_pct', 0):.1f} | Fiş: {b.get('receipt_count', 0)} adet | Brüt Marj: %{b.get('sales_gross_margin_pct', 0):.1f}")
                fi_lbl.setStyleSheet("font-size: 10px; color: #94a3b8;")
                info_h.addWidget(fi_lbl)
                bf_layout.addLayout(info_h)

                self.branches_container.addWidget(b_frame)

            if not branches:
                no_b = QLabel("Henüz şube verisi bulunamadı.")
                no_b.setStyleSheet("color: #64748b; font-size: 11px;")
                self.branches_container.addWidget(no_b)

            # 3. SKT Risk Radarı
            while self.skt_container.count():
                item = self.skt_container.takeAt(0)
                if item.widget():
                    item.widget().deleteLater()

            urgent_skt = skt_alerts[:5]
            for s in urgent_skt:
                s_frame = QFrame()
                is_crit = s.get("severity") in ["CRITICAL", "EXPIRED"]
                border_col = "#ef4444" if is_crit else "#f59e0b"
                s_frame.setStyleSheet(f"background-color: #0d1117; border-left: 3px solid {border_col}; border-radius: 4px; padding: 6px;")
                sf_layout = QHBoxLayout(s_frame)
                sf_layout.setContentsMargins(8, 4, 8, 4)

                p_box = QVBoxLayout()
                p_box.setSpacing(2)
                p_name = QLabel(f"{s.get('product_name')} ({s.get('branch_name')})")
                p_name.setStyleSheet("font-size: 11px; font-weight: 700; color: #ffffff;")
                p_lot = QLabel(f"Parti: {s.get('batch_code')} • SKT: {s.get('expiration_date')} ({s.get('days_to_expiry')} gün kaldı)")
                p_lot.setStyleSheet(f"font-size: 10px; color: {'#f87171' if is_crit else '#fbbf24'};")
                p_box.addWidget(p_name)
                p_box.addWidget(p_lot)
                sf_layout.addLayout(p_box)

                sf_layout.addStretch()
                risk_lbl = QLabel(f"₺ {s.get('risk_value_tl', 0):,.2f}")
                risk_lbl.setStyleSheet("font-size: 12px; font-weight: 800; color: #f87171;")
                sf_layout.addWidget(risk_lbl)

                self.skt_container.addWidget(s_frame)

            if not urgent_skt:
                no_skt = QLabel("✨ Harika! Yaklaşan kritik SKT riski bulunmuyor.")
                no_skt.setStyleSheet("color: #34d399; font-size: 11px; font-weight: 700;")
                self.skt_container.addWidget(no_skt)

            # 4. Kritik Emniyet Stoğu
            while self.stock_alert_container.count():
                item = self.stock_alert_container.takeAt(0)
                if item.widget():
                    item.widget().deleteLater()

            if stock_alerts:
                for sa in stock_alerts[:3]:
                    sa_lbl = QLabel(f"⚠️ {sa.get('product_name')}: Mevcut {sa.get('current_stock_kg', 0):.1f} KG (Emniyet: {sa.get('safety_stock_kg', 0):.1f} KG)")
                    sa_lbl.setStyleSheet("font-size: 10px; color: #fbbf24;")
                    self.stock_alert_container.addWidget(sa_lbl)
            else:
                ok_stock = QLabel("Tüm şarküteri reyonları emniyet seviyesi üzerinde.")
                ok_stock.setStyleSheet("color: #94a3b8; font-size: 10px;")
                self.stock_alert_container.addWidget(ok_stock)

            # 5. Kesim Hazırlık
            while self.prep_container.count():
                item = self.prep_container.takeAt(0)
                if item.widget():
                    item.widget().deleteLater()

            prep_loss_val = cs.get("prep_loss_capitalized_cost", 0)
            prep_info = QLabel(
                f"• Toplam Kesim/Hazırlık Kaybı: <b>₺ {prep_loss_val:,.2f}</b><br>"
                f"• Durum: <b>Maliyete Başarıyla Kapitalize Edildi</b><br>"
                f"• Prensip: Kesim kayıpları tezgâh zayiatına çift sayılmamıştır."
            )
            prep_info.setStyleSheet("font-size: 10px; color: #cbd5e1; line-height: 1.4;")
            self.prep_container.addWidget(prep_info)

        except Exception as e:
            print(f"Retail dashboard yenileme uyarısı: {e}")

