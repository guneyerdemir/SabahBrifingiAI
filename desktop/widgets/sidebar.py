"""
Sabah Brifingi AI — Sol Sidebar Navigasyon Menüsü
Aktif modüle (Üretim vs Şarküteri) göre menü başlığı, ikonları ve ekran rotalarını dinamik günceller.
"""

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QLabel, QPushButton, QSpacerItem, QSizePolicy
)
from PySide6.QtCore import Qt, Signal


class SidebarWidget(QWidget):
    page_changed = Signal(int)

    def __init__(self, initial_module: str = "MANUFACTURING", parent=None):
        super().__init__(parent)
        self.setObjectName("SidebarContainer")
        self.setFixedWidth(230)
        self.active_module = initial_module
        self.buttons = []
        self._button_indices = []
        self._init_ui()

    def _init_ui(self):
        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(12, 24, 12, 24)
        self.layout.setSpacing(6)

        # 1. Logo ve Başlık
        logo_box = QVBoxLayout()
        logo_box.setContentsMargins(8, 0, 8, 18)
        logo_box.setSpacing(4)

        self.title_lbl = QLabel("🏭 Sabah Brifingi AI")
        self.title_lbl.setObjectName("SidebarLogoTitle")

        self.sub_lbl = QLabel("Üretim Yönetici Asistanı")
        self.sub_lbl.setObjectName("SidebarSubtitle")

        logo_box.addWidget(self.title_lbl)
        logo_box.addWidget(self.sub_lbl)
        self.layout.addLayout(logo_box)

        # 2. Menü Butonları Alanı
        self.buttons_container = QVBoxLayout()
        self.buttons_container.setSpacing(6)
        self.layout.addLayout(self.buttons_container)

        self.layout.addSpacerItem(QSpacerItem(20, 40, QSizePolicy.Minimum, QSizePolicy.Expanding))

        # 3. Alt Bilgi / Sürüm Rozeti
        ver_lbl = QLabel("v1.2.0 • %100 Local-First\nSıfır Bulut Bağımlılığı")
        ver_lbl.setStyleSheet("color: #64748b; font-size: 10px; font-weight: 500; padding: 8px;")
        ver_lbl.setAlignment(Qt.AlignCenter)
        self.layout.addWidget(ver_lbl)

        self.rebuild_menu(self.active_module)

    def rebuild_menu(self, module_name: str):
        self.active_module = module_name
        self.buttons.clear()
        self._button_indices.clear()

        # Eski butonları temizle
        while self.buttons_container.count():
            item = self.buttons_container.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        if module_name == "RETAIL":
            self.title_lbl.setText("🧀 Sabah Brifingi AI")
            self.sub_lbl.setText("Şarküteri Yönetici Asistanı")
            menu_items = [
                ("🏠", "Dashboard (Zincir)", 0),
                ("🏢", "Şube Performansları", 1),
                ("⚠️", "SKT Risk Radarı", 2),
                ("📄", "Sabah Brifingi (A4)", 4),
                ("📂", "ERP / Excel İçe Aktar", 9),
                ("⚙️", "Ayarlar & ERP", 5),
            ]
        else:
            self.title_lbl.setText("🏭 Sabah Brifingi AI")
            self.sub_lbl.setText("Üretim Yönetici Asistanı")
            menu_items = [
                ("🏠", "Dashboard (Genel)", 0),
                ("📊", "Hedef & Gerçekleşen", 1),
                ("📦", "Ürün - Stok Eğrisi", 2),
                ("📋", "Sipariş Takip Ekranı", 3),
                ("📄", "Sabah Brifingi (A4)", 4),
                ("📂", "ERP / Excel İçe Aktar", 9),
                ("⚙️", "Ayarlar & ERP", 5),
            ]

        for icon, text, idx in menu_items:
            btn = QPushButton(f"  {icon}   {text}")
            btn.setProperty("class", "sidebar-btn")
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(lambda checked=False, i=idx: self._on_btn_clicked(i))
            self.buttons.append(btn)
            self._button_indices.append(idx)
            self.buttons_container.addWidget(btn)

        self._set_active_by_page_index(0)

    def _on_btn_clicked(self, index: int):
        self._set_active_by_page_index(index)
        self.page_changed.emit(index)

    def _set_active_by_page_index(self, page_index: int):
        for btn, idx in zip(self.buttons, self._button_indices):
            if idx == page_index:
                btn.setProperty("class", "sidebar-btn active")
            else:
                btn.setProperty("class", "sidebar-btn")
            btn.style().unpolish(btn)
            btn.style().polish(btn)
