"""
Sabah Brifingi AI — SKT Yaklaşan Ürünler Listesi Kartı
Sağ üst panel:
- SKT'si yaklaşan (kalan gün sayısı kritik) partileri gösteren kompakt liste
- Kalan gün renkli rozetleri (Kırmızı < 3 gün, Turuncu 3-7 gün)
- Şube ve stok risk tutarı
"""

from typing import List, Dict, Any
from PySide6.QtWidgets import (
    QFrame, QVBoxLayout, QHBoxLayout, QLabel, QWidget
)
from PySide6.QtCore import Qt

from desktop.theme import (
    CARD_BG, CARD_BORDER, TEXT_BRIGHT, TEXT_MUTED,
    COLOR_RED, AMBER_BRIGHT, COLOR_CYAN
)


class RetailApproachingExpiryCard(QFrame):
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

        # Başlık ve toplam risk özeti
        header_row = QHBoxLayout()
        header_row.setContentsMargins(0, 0, 0, 0)

        title = QLabel("⏳ SKT YAKLAŞAN ÜRÜNLER")
        title.setStyleSheet(f"font-size: 11px; font-weight: 800; color: {AMBER_BRIGHT}; letter-spacing: 0.5px;")

        self.lbl_risk_summary = QLabel("0 Parti Risk Altında")
        self.lbl_risk_summary.setStyleSheet(f"font-size: 11px; font-weight: 700; color: {COLOR_RED};")

        header_row.addWidget(title)
        header_row.addStretch()
        header_row.addWidget(self.lbl_risk_summary)
        main_layout.addLayout(header_row)

        # Liste Konteyneri
        self.list_container = QWidget()
        self.list_layout = QVBoxLayout(self.list_container)
        self.list_layout.setContentsMargins(0, 4, 0, 0)
        self.list_layout.setSpacing(5)

        main_layout.addWidget(self.list_container, 1)

    def update_data(self, expiring_items: List[Dict[str, Any]]):
        # Önceki satırları temizle
        while self.list_layout.count():
            item = self.list_layout.takeAt(0)
            widget = item.widget()
            if widget:
                widget.deleteLater()

        if not expiring_items:
            empty_lbl = QLabel("✅ Yakın tarihte SKT riski taşıyan ürün bulunmamaktadır.")
            empty_lbl.setAlignment(Qt.AlignCenter)
            empty_lbl.setStyleSheet(f"color: {TEXT_MUTED}; font-size: 11px; padding: 20px;")
            self.list_layout.addWidget(empty_lbl)
            self.lbl_risk_summary.setText("Miat Riski Yok")
            self.lbl_risk_summary.setStyleSheet("color: #10b981; font-weight: 700;")
            return

        total_risk_val = sum((item.get("risk_tl", 0.0) for item in expiring_items), 0.0)
        risk_str = f"{total_risk_val:,.2f} TL".replace(",", "X").replace(".", ",").replace("X", ".")
        self.lbl_risk_summary.setText(f"{len(expiring_items)} Parti Riskte ({risk_str})")
        self.lbl_risk_summary.setStyleSheet(f"color: {COLOR_RED}; font-weight: 700;")

        # Maksimum 3-4 tanesini ekrana sığacak şekilde göster (kaydırma gerektirmemesi için)
        for item in expiring_items[:4]:
            row = QFrame()
            row.setFixedHeight(34)
            row.setStyleSheet(f"""
                QFrame {{
                    background-color: #1a2234;
                    border: 1px solid #2d3748;
                    border-radius: 5px;
                }}
            """)
            r_layout = QHBoxLayout(row)
            r_layout.setContentsMargins(8, 2, 8, 2)
            r_layout.setSpacing(8)

            days = item.get("days_left", 0)
            if days <= 2:
                badge_bg = "rgba(239, 68, 68, 0.2)"
                badge_border = "#ef4444"
                badge_text = f"🚨 {days} GÜN"
            elif days <= 5:
                badge_bg = "rgba(245, 158, 11, 0.2)"
                badge_border = "#f59e0b"
                badge_text = f"⚠️ {days} GÜN"
            else:
                badge_bg = "rgba(56, 189, 248, 0.2)"
                badge_border = "#38bdf8"
                badge_text = f"ℹ️ {days} GÜN"

            badge = QLabel(badge_text)
            badge.setFixedWidth(64)
            badge.setAlignment(Qt.AlignCenter)
            badge.setStyleSheet(f"""
                background-color: {badge_bg};
                color: {badge_border};
                border: 1px solid {badge_border};
                border-radius: 4px;
                font-size: 9px;
                font-weight: 800;
                padding: 2px;
            """)

            prod_name = item.get("product_name", "Ürün")
            batch_code = item.get("batch_code", "")
            name_lbl = QLabel(f"{prod_name} <span style='color: {TEXT_MUTED}; font-size: 9px;'>({batch_code})</span>")
            name_lbl.setStyleSheet(f"font-size: 11px; font-weight: 600; color: {TEXT_BRIGHT};")

            branch_name = item.get("branch_name", "Şube")
            br_lbl = QLabel(branch_name)
            br_lbl.setStyleSheet(f"font-size: 10px; color: {COLOR_CYAN};")

            qty = item.get("quantity", 0.0)
            unit = item.get("unit", "KG")
            risk_tl = item.get("risk_tl", 0.0)
            risk_lbl = QLabel(f"{qty:.1f} {unit} | <b>₺{risk_tl:,.0f}</b>".replace(",", "."))
            risk_lbl.setStyleSheet(f"font-size: 10px; color: {AMBER_BRIGHT};")

            r_layout.addWidget(badge)
            r_layout.addWidget(name_lbl, 1)
            r_layout.addWidget(br_lbl)
            r_layout.addWidget(risk_lbl)

            self.list_layout.addWidget(row)

