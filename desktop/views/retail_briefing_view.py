"""
Sabah Brifingi AI — Perakende & Şarküteri Yönetici Sabah Brifingi Ekranı (A4 & PDF)
Çok şubeli şarküteri zinciri yöneticileri için günlük çift kârlılık karnesi,
FEFO SMM, tezgâh zayiatı, şube performansları ve operasyonel aksiyonlar.
"""

import os
from datetime import date
from typing import Dict, Any
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QFrame,
    QPushButton, QScrollArea, QMessageBox
)
from PySide6.QtCore import Qt

from desktop.data_service import DataService
from desktop.theme import (
    CARD_BG, CARD_BORDER, TEXT_BRIGHT, TEXT_MUTED,
    COLOR_CYAN, COLOR_GREEN, COLOR_RED, AMBER_BRIGHT
)


class RetailBriefingView(QWidget):
    def __init__(self, current_date: date, parent=None):
        super().__init__(parent)
        self.current_date = current_date
        self._init_ui()
        self.refresh_data(self.current_date)

    def _init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(14, 10, 14, 14)
        main_layout.setSpacing(12)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setStyleSheet("background: transparent;")

        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setSpacing(12)

        # ---------------------------------------------------------------------
        # 1. Başlık ve PDF Butonu
        # ---------------------------------------------------------------------
        header_card = QFrame()
        header_card.setStyleSheet(f"""
            QFrame {{
                background-color: {CARD_BG};
                border: 1px solid {CARD_BORDER};
                border-left: 4px solid {COLOR_GREEN};
                border-radius: 8px;
                padding: 14px 18px;
            }}
        """)
        h_layout = QHBoxLayout(header_card)
        h_layout.setContentsMargins(0, 0, 0, 0)

        t_box = QVBoxLayout()
        t_box.setSpacing(2)
        self.title_lbl = QLabel(f"📄 Perakende Sabah Yönetici Brifingi — {self.current_date}")
        self.title_lbl.setStyleSheet(f"font-size: 16px; font-weight: 800; color: {TEXT_BRIGHT};")

        sub_lbl = QLabel("Çok Şubeli Perakende İşletmeleri İçin Günlük Karar Destek ve Çift Kârlılık Karnesi")
        sub_lbl.setStyleSheet(f"font-size: 12px; color: {TEXT_MUTED};")
        t_box.addWidget(self.title_lbl)
        t_box.addWidget(sub_lbl)
        h_layout.addLayout(t_box)

        h_layout.addStretch()

        pdf_btn = QPushButton("📄 A4 Perakende PDF Raporu Oluştur & Aç")
        pdf_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: #10b981;
                color: #ffffff;
                font-weight: 700;
                font-size: 12px;
                border: none;
                border-radius: 6px;
                padding: 8px 16px;
            }}
            QPushButton:hover {{
                background-color: #059669;
            }}
        """)
        pdf_btn.setCursor(Qt.PointingHandCursor)
        pdf_btn.clicked.connect(self._open_pdf)
        h_layout.addWidget(pdf_btn)

        layout.addWidget(header_card)

        # ---------------------------------------------------------------------
        # 2. Üst 4 KPI Kartı (Çift Kârlılık)
        # ---------------------------------------------------------------------
        kpi_row = QHBoxLayout()
        kpi_row.setSpacing(12)

        self.kpi_gross = self._create_kpi_card("💳 Toplam Zincir Ciro", "0,00 TL", "0 İşlem | Ort. İşlem: 0,00 TL", COLOR_CYAN)
        self.kpi_sales_profit = self._create_kpi_card("📈 Satış Brüt Kârı (FEFO)", "0,00 TL", "Brüt Marj: %0,0", "#34d399")
        self.kpi_spoilage = self._create_kpi_card("🗑️ Tezgâh Firesi & Zayiat", "0,00 TL", "Fire Oranı: %0,00", COLOR_RED)
        self.kpi_op_profit = self._create_kpi_card("💎 Operasyonel Fiili Kâr", "0,00 TL", "Operasyonel Marj: %0,0", AMBER_BRIGHT)

        kpi_row.addWidget(self.kpi_gross)
        kpi_row.addWidget(self.kpi_sales_profit)
        kpi_row.addWidget(self.kpi_spoilage)
        kpi_row.addWidget(self.kpi_op_profit)
        layout.addLayout(kpi_row)

        # ---------------------------------------------------------------------
        # 3. Şube Karşılaştırma Karnesi
        # ---------------------------------------------------------------------
        self.branch_card = QFrame()
        self.branch_card.setStyleSheet(f"""
            QFrame {{
                background-color: {CARD_BG};
                border: 1px solid {CARD_BORDER};
                border-radius: 8px;
                padding: 14px;
            }}
        """)
        b_layout = QVBoxLayout(self.branch_card)
        b_layout.setSpacing(8)

        b_title = QLabel("🏢 Şube Gerçekleşme ve Zayiat Özeti")
        b_title.setStyleSheet(f"font-size: 13px; font-weight: 700; color: {COLOR_CYAN};")
        b_layout.addWidget(b_title)

        self.branch_container = QVBoxLayout()
        b_layout.addLayout(self.branch_container)
        layout.addWidget(self.branch_card)

        # ---------------------------------------------------------------------
        # 4. Öncelikli Yönetim Aksiyonları ve AI Tavsiyeleri
        # ---------------------------------------------------------------------
        actions_card = QFrame()
        actions_card.setStyleSheet(f"""
            QFrame {{
                background-color: {CARD_BG};
                border: 1px solid {CARD_BORDER};
                border-left: 4px solid {AMBER_BRIGHT};
                border-radius: 8px;
                padding: 14px;
            }}
        """)
        act_layout = QVBoxLayout(actions_card)
        act_layout.setSpacing(8)

        act_title = QLabel("⚡ Öncelikli Yönetici Aksiyonları & FEFO / Fire Uyarıları")
        act_title.setStyleSheet(f"font-size: 13px; font-weight: 700; color: {AMBER_BRIGHT};")
        act_layout.addWidget(act_title)

        self.actions_container = QVBoxLayout()
        act_layout.addLayout(self.actions_container)
        layout.addWidget(actions_card)

        scroll.setWidget(container)
        main_layout.addWidget(scroll)

    def _create_kpi_card(self, title: str, val: str, sub: str, color: str) -> QFrame:
        card = QFrame()
        card.setStyleSheet(f"""
            QFrame {{
                background-color: {CARD_BG};
                border: 1px solid {CARD_BORDER};
                border-left: 4px solid {color};
                border-radius: 8px;
                padding: 10px 14px;
            }}
        """)
        c_layout = QVBoxLayout(card)
        c_layout.setContentsMargins(0, 0, 0, 0)
        c_layout.setSpacing(3)

        t_lbl = QLabel(title)
        t_lbl.setStyleSheet(f"font-size: 11px; font-weight: 700; color: {TEXT_MUTED};")

        v_lbl = QLabel(val)
        v_lbl.setObjectName("val")
        v_lbl.setStyleSheet(f"font-size: 19px; font-weight: 900; color: {TEXT_BRIGHT};")

        s_lbl = QLabel(sub)
        s_lbl.setObjectName("sub")
        s_lbl.setStyleSheet(f"font-size: 10px; font-weight: 600; color: {color};")

        c_layout.addWidget(t_lbl)
        c_layout.addWidget(v_lbl)
        c_layout.addWidget(s_lbl)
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
        self.title_lbl.setText(f"📄 Perakende Sabah Yönetici Brifingi — {self.current_date}")

        try:
            briefing = DataService.get_retail_briefing(self.current_date)
            summary = briefing.get("chain_summary", {})

            gross = float(summary.get("gross_turnover", 0.0))
            rcount = summary.get("receipt_count", 0)
            basket = float(summary.get("average_basket_size", 0.0))
            sales_profit = float(summary.get("sales_gross_profit", 0.0))
            sales_margin = float(summary.get("sales_gross_margin_pct", 0.0))
            spoilage = float(summary.get("direct_spoilage_cost", 0.0))
            spoilage_rate = float(summary.get("direct_spoilage_rate_pct", 0.0))
            op_profit = float(summary.get("operational_gross_profit", 0.0))
            op_margin = float(summary.get("operational_gross_margin_pct", 0.0))

            self._update_kpi(self.kpi_gross, f"{gross:,.2f} TL".replace(",", "X").replace(".", ",").replace("X", "."), f"{rcount} Satış Belgesi | Ort. İşlem: {basket:,.2f} TL".replace(",", "X").replace(".", ",").replace("X", "."))
            self._update_kpi(self.kpi_sales_profit, f"{sales_profit:,.2f} TL".replace(",", "X").replace(".", ",").replace("X", "."), f"Brüt Kâr Marjı: %{sales_margin:.2f}".replace(".", ","))
            self._update_kpi(self.kpi_spoilage, f"{spoilage:,.2f} TL".replace(",", "X").replace(".", ",").replace("X", "."), f"Tezgâh Zayiat Oranı: %{spoilage_rate:.2f}".replace(".", ","))
            self._update_kpi(self.kpi_op_profit, f"{op_profit:,.2f} TL".replace(",", "X").replace(".", ",").replace("X", "."), f"Fiili Kâr Marjı: %{op_margin:.2f}".replace(".", ","))

            # Şube Listesini Güncelle
            while self.branch_container.count():
                item = self.branch_container.takeAt(0)
                if item.widget():
                    item.widget().deleteLater()

            for b in briefing.get("branches", []):
                row = QFrame()
                row.setStyleSheet("background: #1e293b; border-radius: 6px; padding: 6px 10px;")
                r_l = QHBoxLayout(row)
                r_l.setContentsMargins(0, 0, 0, 0)

                b_name = QLabel(b.get("branch_name", "Şube"))
                b_name.setStyleSheet(f"font-weight: 700; color: {TEXT_BRIGHT}; font-size: 11px;")

                b_c = float(b.get("gross_turnover", 0.0))
                b_t = float(b.get("target_turnover", 0.0))
                b_pct = float(b.get("attainment_pct", 0.0))

                b_stat = QLabel(f"Ciro: {b_c:,.0f} TL / Hedef: {b_t:,.0f} TL  |  <b>%{b_pct:.0f}</b>".replace(",", "."))
                b_stat.setStyleSheet(f"color: {COLOR_GREEN if b_pct >= 100 else AMBER_BRIGHT}; font-size: 11px;")

                b_sp = float(b.get("direct_spoilage_cost", 0.0))
                b_sp_lbl = QLabel(f"Fire: {b_sp:,.2f} TL".replace(",", "X").replace(".", ",").replace("X", "."))
                b_sp_lbl.setStyleSheet(f"color: {COLOR_RED if b_sp > 0 else TEXT_MUTED}; font-size: 11px;")

                r_l.addWidget(b_name)
                r_l.addStretch()
                r_l.addWidget(b_stat)
                r_l.addSpacing(20)
                r_l.addWidget(b_sp_lbl)

                self.branch_container.addWidget(row)

            # Aksiyonları Güncelle
            while self.actions_container.count():
                item = self.actions_container.takeAt(0)
                if item.widget():
                    item.widget().deleteLater()

            actions = briefing.get("prioritized_actions", [])
            if not actions:
                actions = [
                    {"priority": "NORMAL", "action": "Tüm şubelerin günlük satış ve tezgâh fire mutabakatları eksiksiz tamamlandı."}
                ]

            for a in actions:
                p = a.get("priority", "NORMAL")
                act_text = a.get("action", "")
                lbl = QLabel(f"• [{p}] {act_text}")
                color = COLOR_RED if p == "HIGH" else (AMBER_BRIGHT if p == "MEDIUM" else TEXT_BRIGHT)
                lbl.setStyleSheet(f"color: {color}; font-size: 11px; padding: 2px 0;")
                self.actions_container.addWidget(lbl)

        except Exception as e:
            import logging
            logging.error(f"RetailBriefingView refresh error: {e}", exc_info=True)

    def _open_pdf(self):
        win = self.window()
        if win is not None and hasattr(win, "_check_feature_access"):
            if not win._check_feature_access("pdf_export", "Perakende PDF Raporu"):
                return
        else:
            from backend.app.core.licensing import is_feature_allowed, get_effective_access_state
            state = get_effective_access_state()
            if not is_feature_allowed("pdf_export", state):
                QMessageBox.warning(
                    self,
                    "Deneme Süresi Sona Erdi",
                    state.get("warning_message") or "PDF raporu oluşturma özelliği deneme süresi dolduğu için devre dışı bırakılmıştır."
                )
                return
        try:
            pdf_path = DataService.export_retail_pdf(self.current_date)
            os.startfile(pdf_path)
        except Exception as e:
            QMessageBox.critical(self, "PDF Hatası", f"PDF üretilirken hata oluştu: {str(e)}")

