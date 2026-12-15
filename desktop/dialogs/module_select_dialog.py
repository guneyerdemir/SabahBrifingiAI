"""
Sabah Brifingi AI — Sektörel İşletme Modülü Seçim Penceresi
Kullanıcının Üretim (İmalat) veya Şarküteri (Perakende) modülünü seçmesini sağlar.
Seçilen modüle göre tüm şirket bilgileri, dashboard kartları ve sabah brifingi şekillenir.
"""

from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QFrame, QApplication
)
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont, QCursor


class ModuleSelectDialog(QDialog):
    module_selected = Signal(str) # "MANUFACTURING" or "RETAIL"

    def __init__(self, current_module: str = "MANUFACTURING", parent=None):
        super().__init__(parent)
        self.setWindowTitle("Sabah Brifingi AI — İşletme Modülü Seçimi")
        self.setFixedSize(680, 480)
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowContextHelpButtonHint)
        self.setStyleSheet("""
            QDialog {
                background-color: #0d1117;
                color: #ffffff;
            }
        """)
        self.selected_module = current_module
        self._init_ui()

    def _init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(32, 28, 32, 28)
        main_layout.setSpacing(20)

        # 1. Başlık
        head_box = QVBoxLayout()
        head_box.setSpacing(4)
        title = QLabel("💼 İşletme Yönetim Modülünü Seçiniz")
        title.setStyleSheet("font-size: 20px; font-weight: 800; color: #fbbf24;")

        sub_desc = QLabel(
            "SabahBrifingiAI iki ayrı sektörel karar destek altyapısı sunar. "
            "Görmek istediğiniz işletme paneline tıklayınız:"
        )
        sub_desc.setStyleSheet("font-size: 13px; color: #94a3b8;")
        head_box.addWidget(title)
        head_box.addWidget(sub_desc)
        main_layout.addLayout(head_box)

        # 2. Modül Kartları (Yanyana 2 Kart)
        cards_layout = QHBoxLayout()
        cards_layout.setSpacing(18)

        # Kart 1: Üretim Modülü
        mfg_card = self._create_card(
            icon="🏭",
            title="Üretim Modülü",
            subtitle="KOBİ Fabrika & İmalat Sanayi",
            badge="Akdeniz Plastik & Metal Sanayi",
            items=[
                "• Hat ve vardiya gerçekleşme oranları",
                "• Duruş süreleri ve pareto analizleri",
                "• Hurda/fire oranları ve kalite kayıpları",
                "• Müşteri sipariş termin riskleri"
            ],
            accent_color="#38bdf8",
            btn_text="🏭 Üretim Modülüne Gir",
            module_key="MANUFACTURING"
        )
        cards_layout.addWidget(mfg_card)

        # Kart 2: Perakende Modülü
        retail_card = self._create_card(
            icon="🏪",
            title="Perakende Modülü",
            subtitle="Çok Şubeli Perakende & Mağazacılık",
            badge="Tüm Perakende İşletmeleri İçin",
            items=[
                "• Çok şubeli ciro, işlem hacmi ve ortalama işlem tutarı",
                "• Satış brüt kârı ve doğrudan fire / zayiat analizi",
                "• Yaklaşan SKT / stok risk radarı & FEFO maliyet",
                "• Şube bazlı yetkili izleme, hedef ve kârlılık karnesi"
            ],
            accent_color="#34d399",
            btn_text="🏪 Perakende Modülüne Gir",
            module_key="RETAIL"
        )
        cards_layout.addWidget(retail_card)

        main_layout.addLayout(cards_layout)

        # 3. Alt Açıklama
        footer_lbl = QLabel("💡 Not: Ekranın üst çubuğundaki modül düğmesinden dilediğiniz an geçiş yapabilirsiniz.")
        footer_lbl.setStyleSheet("font-size: 11px; color: #64748b; font-style: italic;")
        main_layout.addWidget(footer_lbl, alignment=Qt.AlignCenter)

    def _create_card(
        self,
        icon: str,
        title: str,
        subtitle: str,
        badge: str,
        items: list,
        accent_color: str,
        btn_text: str,
        module_key: str
    ) -> QFrame:
        card = QFrame()
        card.setStyleSheet(f"""
            QFrame {{
                background-color: #161b26;
                border: 1px solid #252d3d;
                border-radius: 12px;
            }}
            QFrame:hover {{
                border: 1px solid {accent_color};
                background-color: #1a2234;
            }}
        """)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(10)

        # Başlık ve İkon
        h_layout = QHBoxLayout()
        icon_lbl = QLabel(icon)
        icon_lbl.setStyleSheet("font-size: 28px;")
        
        t_box = QVBoxLayout()
        t_lbl = QLabel(title)
        t_lbl.setStyleSheet(f"font-size: 16px; font-weight: 800; color: #ffffff;")
        s_lbl = QLabel(subtitle)
        s_lbl.setStyleSheet(f"font-size: 11px; color: #94a3b8;")
        t_box.addWidget(t_lbl)
        t_box.addWidget(s_lbl)

        h_layout.addWidget(icon_lbl)
        h_layout.addLayout(t_box)
        h_layout.addStretch()
        layout.addLayout(h_layout)

        # Şirket Rozeti
        badge_lbl = QLabel(f"🏢 {badge}")
        badge_lbl.setStyleSheet(f"""
            background: rgba(255, 255, 255, 0.05);
            color: {accent_color};
            border-radius: 4px;
            padding: 4px 8px;
            font-size: 11px;
            font-weight: 700;
        """)
        layout.addWidget(badge_lbl)

        # Madde Listesi
        items_box = QVBoxLayout()
        items_box.setSpacing(4)
        for it in items:
            lbl = QLabel(it)
            lbl.setStyleSheet("font-size: 11px; color: #cbd5e1;")
            items_box.addWidget(lbl)
        layout.addLayout(items_box)

        layout.addStretch()

        # Giriş Butonu
        btn = QPushButton(btn_text)
        btn.setCursor(Qt.PointingHandCursor)
        btn.setStyleSheet(f"""
            QPushButton {{
                background-color: #1e293b;
                color: #ffffff;
                border: 1px solid {accent_color};
                border-radius: 8px;
                padding: 10px;
                font-weight: 700;
                font-size: 12px;
            }}
            QPushButton:hover {{
                background-color: {accent_color};
                color: #0d1117;
            }}
        """)
        btn.clicked.connect(lambda: self._choose(module_key))
        layout.addWidget(btn)

        return card

    def _choose(self, key: str):
        self.selected_module = key
        self.module_selected.emit(key)
        self.accept()

