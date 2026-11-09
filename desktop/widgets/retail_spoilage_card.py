"""
Sabah Brifingi AI — Fire & Şube Fire Yüzdeleri Kartı
Sağ alt panel:
- Toplam Fire Tutarı (TL) ve Zincir Fire Oranı (%)
- Şube bazlı fire tutarları ve fire yüzdeleri (oran çubukları)
"""

from typing import Dict, Any
from PySide6.QtWidgets import (
    QFrame, QVBoxLayout, QHBoxLayout, QLabel, QProgressBar, QWidget
)
from PySide6.QtCore import Qt

from desktop.theme import (
    CARD_BG, CARD_BORDER, TEXT_BRIGHT, TEXT_MUTED,
    COLOR_RED, AMBER_BRIGHT
)


class RetailSpoilageCard(QFrame):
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
        # 1. Başlık ve Toplam Fire Göstergeleri
        # ---------------------------------------------------------------------
        header_row = QHBoxLayout()
        header_row.setContentsMargins(0, 0, 0, 0)

        t_lbl = QLabel("🗑️ FİRE & ZAYİAT ANALİZİ")
        t_lbl.setStyleSheet(f"font-size: 11px; font-weight: 800; color: {COLOR_RED}; letter-spacing: 0.5px;")

        self.lbl_rate = QLabel("Fire Oranı: %0,00")
        self.lbl_rate.setStyleSheet(f"font-size: 11px; font-weight: 800; color: {AMBER_BRIGHT};")

        header_row.addWidget(t_lbl)
        header_row.addStretch()
        header_row.addWidget(self.lbl_rate)
        main_layout.addLayout(header_row)

        # Toplam Tutar KPI Satırı
        total_row = QHBoxLayout()
        total_row.setContentsMargins(0, 0, 0, 0)

        self.val_total = QLabel("0,00 TL")
        self.val_total.setStyleSheet(f"font-size: 18px; font-weight: 900; color: {TEXT_BRIGHT};")

        desc_lbl = QLabel("Toplam Tezgâh & Bozulma Kaybı")
        desc_lbl.setStyleSheet(f"font-size: 10px; color: {TEXT_MUTED};")

        total_row.addWidget(self.val_total)
        total_row.addStretch()
        total_row.addWidget(desc_lbl)
        main_layout.addLayout(total_row)

        # ---------------------------------------------------------------------
        # 2. Şube Bazlı Fire Yüzdeleri ve Tutarları
        # ---------------------------------------------------------------------
        self.branches_container = QWidget()
        self.branches_layout = QVBoxLayout(self.branches_container)
        self.branches_layout.setContentsMargins(0, 4, 0, 0)
        self.branches_layout.setSpacing(6)

        main_layout.addWidget(self.branches_container, 1)

    def update_data(self, spoilage_data: Dict[str, Any]):
        total_tl = spoilage_data.get("total_spoilage_tl", 0.0)
        overall_pct = spoilage_data.get("overall_spoilage_rate", 0.0)
        branches = spoilage_data.get("branches", [])

        self.val_total.setText(f"{total_tl:,.2f} TL".replace(",", "X").replace(".", ",").replace("X", "."))
        self.lbl_rate.setText(f"Fire Oranı: %{overall_pct:.2f}".replace(".", ","))

        # Şube listesini temizle
        while self.branches_layout.count():
            item = self.branches_layout.takeAt(0)
            widget = item.widget()
            if widget:
                widget.deleteLater()

        for b in branches:
            b_name = b.get("branch_name", "Şube")
            b_tl = b.get("spoilage_tl", 0.0)
            b_rate = b.get("spoilage_rate_pct", 0.0)

            row = QFrame()
            row.setStyleSheet("background: transparent; border: none;")
            r_layout = QVBoxLayout(row)
            r_layout.setContentsMargins(0, 0, 0, 0)
            r_layout.setSpacing(2)

            info_row = QHBoxLayout()
            info_row.setContentsMargins(0, 0, 0, 0)

            name_lbl = QLabel(b_name)
            name_lbl.setStyleSheet(f"font-size: 11px; font-weight: 700; color: {TEXT_BRIGHT};")

            stats_lbl = QLabel(f"{b_tl:,.2f} TL  |  <b>%{b_rate:.2f}</b>".replace(",", "X").replace(".", ",").replace("X", "."))
            stats_lbl.setStyleSheet(f"font-size: 11px; color: {COLOR_RED};")

            info_row.addWidget(name_lbl)
            info_row.addStretch()
            info_row.addWidget(stats_lbl)

            # Mini Progress Bar
            pbar = QProgressBar()
            pbar.setFixedHeight(6)
            pbar.setTextVisible(False)
            pbar.setRange(0, 100)
            # Max 5% fire varsayılarak bar doluluğu normalize edilir (2.5% = 50% bar)
            bar_pct = min(100, int((b_rate / 5.0) * 100)) if b_rate > 0 else 0
            pbar.setValue(bar_pct)

            bar_color = COLOR_RED if b_rate >= 3.0 else AMBER_BRIGHT
            pbar.setStyleSheet(f"""
                QProgressBar {{
                    background-color: #1e293b;
                    border-radius: 3px;
                }}
                QProgressBar::chunk {{
                    background-color: {bar_color};
                    border-radius: 3px;
                }}
            """)

            r_layout.addLayout(info_row)
            r_layout.addWidget(pbar)

            self.branches_layout.addWidget(row)

