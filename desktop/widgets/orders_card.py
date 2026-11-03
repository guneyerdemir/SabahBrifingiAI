"""
Sabah Brifingi AI — Kritik Sipariş Takibi Kartı
Kullanıcı referans görselindeki koyu renkli 'Last sales' kartının karşılığı.
"""

from typing import List, Dict, Any
from PySide6.QtWidgets import (
    QFrame, QVBoxLayout, QHBoxLayout, QLabel
)
from PySide6.QtCore import Qt

class OrdersSummaryCard(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setProperty("class", "dark-card")
        self._init_ui()

    def _init_ui(self):
        self.main_layout = QVBoxLayout(self)
        self.main_layout.setContentsMargins(16, 14, 16, 14)
        self.main_layout.setSpacing(10)

        # Kart Başlığı
        header = QHBoxLayout()
        title_lbl = QLabel("Kritik Sipariş Takibi")
        title_lbl.setProperty("class", "card-title-light")
        dots = QLabel("•••")
        dots.setStyleSheet("color: #94a3b8; font-weight: 800;")
        header.addWidget(title_lbl)
        header.addStretch()
        header.addWidget(dots)
        self.main_layout.addLayout(header)

        # Sipariş Satırları Konteyneri
        self.rows_container = QVBoxLayout()
        self.rows_container.setSpacing(8)
        self.main_layout.addLayout(self.rows_container)

    def update_data(self, orders: List[Dict[str, Any]]):
        # Eski satırları temizle
        while self.rows_container.count():
            item = self.rows_container.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
            elif item.layout():
                while item.layout().count():
                    sub = item.layout().takeAt(0)
                    if sub.widget():
                        sub.widget().deleteLater()

        for o in orders[:4]: # En kritik 4 sipariş
            row = QHBoxLayout()
            row.setSpacing(8)

            # Öncelik Rozeti
            stars = QLabel("● ● ●")
            stars.setStyleSheet("color: #f59e0b; font-size: 11px; letter-spacing: 2px;")
            stars.setFixedWidth(50)

            # Müşteri Adı
            cust = QLabel(o["customer_name"][:18])
            cust.setStyleSheet("color: #f8fafc; font-size: 11px; font-weight: 600;")

            # Miktar
            qty = QLabel(o.get("val_str", f"{o.get('order_qty', 0):,}"))
            qty.setStyleSheet("color: #94a3b8; font-size: 11px; font-weight: 500;")

            # Durum Oku (Yeşil yukarı / Kırmızı aşağı)
            arrow_txt = "▲" if o["status_str"] in ["Teslim Edildi", "Hazır"] else "▼"
            arrow = QLabel(arrow_txt)
            arrow.setStyleSheet(f"color: {o['status_color']}; font-weight: 800; font-size: 11px;")

            row.addWidget(stars)
            row.addWidget(cust)
            row.addStretch()
            row.addWidget(qty)
            row.addWidget(arrow)

            self.rows_container.addLayout(row)
