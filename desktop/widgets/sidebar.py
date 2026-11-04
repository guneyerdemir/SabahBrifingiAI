"""
Sabah Brifingi AI — Sol Sidebar Navigasyon Menüsü
Görseldeki koyu mor/lacivert tasarım, ikonlar ve sarı/turuncu vurgu göstergesi.
"""

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QSpacerItem, QSizePolicy
)
from PySide6.QtCore import Qt, Signal
from desktop.theme import DARK_SIDEBAR_BG, AMBER_LIGHT, TEXT_LIGHT_MUTED

class SidebarWidget(QWidget):
    page_changed = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("SidebarContainer")
        self.setFixedWidth(230)
        self.buttons = []
        self._init_ui()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 24, 12, 24)
        layout.setSpacing(6)

        # 1. Logo ve Başlık
        logo_box = QVBoxLayout()
        logo_box.setContentsMargins(8, 0, 8, 18)
        logo_box.setSpacing(4)

        title_lbl = QLabel("🏭 Sabah Brifingi AI")
        title_lbl.setObjectName("SidebarLogoTitle")
        
        sub_lbl = QLabel("Üretim Yönetici Asistanı")
        sub_lbl.setObjectName("SidebarSubtitle")

        logo_box.addWidget(title_lbl)
        logo_box.addWidget(sub_lbl)
        layout.addLayout(logo_box)

        # 2. Menü Butonları
        menu_items = [
            ("🏠", "Dashboard (Genel)", 0),
            ("📊", "Hedef & Gerçekleşen", 1),
            ("📦", "Ürün - Stok Eğrisi", 2),
            ("📋", "Sipariş Takip Ekranı", 3),
            ("📄", "Sabah Brifingi (A4)", 4),
            ("🛒", "Kasa / Satış Girişi", 6),
            ("🗑️", "Fire / Zayiat Girişi", 7),
            ("🔪", "Kesim & Reçete", 8),
            ("⚙️", "Ayarlar & ERP", 5),
        ]

        for icon, text, idx in menu_items:
            btn = QPushButton(f"  {icon}   {text}")
            btn.setProperty("class", "sidebar-btn")
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(lambda checked=False, i=idx: self._on_btn_clicked(i))
            self.buttons.append(btn)
            layout.addWidget(btn)

        layout.addSpacerItem(QSpacerItem(20, 40, QSizePolicy.Minimum, QSizePolicy.Expanding))

        # Alt Bilgi / Sürüm Rozeti
        ver_lbl = QLabel("v1.2.0 • %100 Local-First\nSıfır Bulut Bağımlılığı")
        ver_lbl.setStyleSheet("color: #64748b; font-size: 10px; font-weight: 500; padding: 8px;")
        ver_lbl.setAlignment(Qt.AlignCenter)
        layout.addWidget(ver_lbl)

        # Varsayılan ilk sayfa seçili
        self._set_active(0)

    def _on_btn_clicked(self, index: int):
        self._set_active(index)
        self.page_changed.emit(index)

    def _set_active(self, index: int):
        for i, btn in enumerate(self.buttons):
            if i == index:
                btn.setProperty("class", "sidebar-btn active")
            else:
                btn.setProperty("class", "sidebar-btn")
            btn.style().unpolish(btn)
            btn.style().polish(btn)
