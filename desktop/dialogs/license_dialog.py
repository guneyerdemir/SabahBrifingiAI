"""
Sabah Brifingi AI — Cihaz Yetkilendirme ve Lisans Doğrulama Penceresi (Koyu Tema)
Donanım bazlı kilit denetimi başarısız olduğunda açılarak cihaz kimliğini gösterir
ve geçerli aktivasyon anahtarı talep eder.
"""

import sys
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QMessageBox, QFrame, QApplication
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont

from backend.app.core.licensing import (
    get_formatted_hardware_id,
    verify_license_key,
    save_license
)

class LicenseDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("🔐 Sabah Brifingi AI — Cihaz Yetkilendirme")
        self.setFixedSize(540, 420)
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowContextHelpButtonHint)
        self.setStyleSheet("""
            QDialog {
                background-color: #0d1117;
                color: #ffffff;
            }
            QLabel {
                color: #f1f5f9;
            }
        """)
        self._hw_id = get_formatted_hardware_id()
        self.is_licensed_success = False
        self._init_ui()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(16)

        # Üst Başlık ve İkon
        head_layout = QVBoxLayout()
        title = QLabel("🔐 Cihaz Yetkilendirme Gerekli")
        title.setStyleSheet("font-size: 18px; font-weight: 800; color: #fbbf24;")
        
        desc = QLabel(
            "Bu yazılım tek bilgisayara kilitli donanım lisansı ile korunmaktadır. "
            "Uygulamayı bu bilgisayarda kullanabilmek için aşağıdaki Donanım Kimliğini "
            "yazılım sağlayıcınıza iletiniz."
        )
        desc.setWordWrap(True)
        desc.setStyleSheet("font-size: 12px; color: #94a3b8; line-height: 1.4;")
        head_layout.addWidget(title)
        head_layout.addWidget(desc)
        layout.addLayout(head_layout)

        # Donanım Kimliği Kartı
        hw_box = QFrame()
        hw_box.setStyleSheet("""
            QFrame {
                background: #161b26;
                border: 1px solid #252d3d;
                border-radius: 8px;
                padding: 10px;
            }
        """)
        hw_layout = QVBoxLayout(hw_box)
        hw_layout.setSpacing(6)

        hw_label = QLabel("BU BİLGİSAYARIN DONANIM KİMLİĞİ (HARDWARE ID):")
        hw_label.setStyleSheet("font-size: 11px; font-weight: 700; color: #38bdf8; letter-spacing: 0.5px;")
        
        hw_val_layout = QHBoxLayout()
        self.hw_val = QLabel(self._hw_id)
        self.hw_val.setStyleSheet("""
            font-size: 15px;
            font-weight: 800;
            color: #ffffff;
            font-family: 'Consolas', 'Courier New', monospace;
            background: #0d1117;
            padding: 6px 10px;
            border-radius: 6px;
            border: 1px solid #334155;
        """)
        self.hw_val.setTextInteractionFlags(Qt.TextSelectableByMouse)

        copy_btn = QPushButton("📋 Kopyala")
        copy_btn.setStyleSheet("""
            QPushButton {
                background: #1e293b;
                color: #f1f5f9;
                border: 1px solid #475569;
                border-radius: 6px;
                padding: 6px 14px;
                font-weight: 700;
            }
            QPushButton:hover {
                background: #334155;
                color: #ffffff;
                border-color: #38bdf8;
            }
        """)
        copy_btn.clicked.connect(self._copy_hwid)

        hw_val_layout.addWidget(self.hw_val, stretch=1)
        hw_val_layout.addWidget(copy_btn)

        hw_layout.addWidget(hw_label)
        hw_layout.addLayout(hw_val_layout)
        layout.addWidget(hw_box)

        # Aktivasyon Anahtarı Girişi
        input_box = QVBoxLayout()
        input_box.setSpacing(6)
        key_label = QLabel("Aktivasyon / Lisans Anahtarı:")
        key_label.setStyleSheet("font-size: 12px; font-weight: 700; color: #f1f5f9;")
        
        self.key_input = QLineEdit()
        self.key_input.setPlaceholderText("Örn: SBAI-XXXX-YYYY-ZZZZ-WWWW")
        self.key_input.setStyleSheet("""
            QLineEdit {
                background: #0d1117;
                color: #ffffff;
                border: 1px solid #334155;
                border-radius: 6px;
                padding: 10px 12px;
                font-size: 13px;
                font-weight: 700;
                font-family: 'Consolas', monospace;
            }
            QLineEdit:focus {
                border-color: #f59e0b;
            }
        """)
        input_box.addWidget(key_label)
        input_box.addWidget(self.key_input)
        layout.addLayout(input_box)

        layout.addStretch()

        # Butonlar
        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(10)

        exit_btn = QPushButton("Uygulamadan Çık")
        exit_btn.setStyleSheet("""
            QPushButton {
                background: transparent;
                color: #94a3b8;
                border: 1px solid #334155;
                border-radius: 6px;
                padding: 9px 18px;
                font-weight: 600;
            }
            QPushButton:hover {
                background: #1e293b;
                color: #ef4444;
                border-color: #ef4444;
            }
        """)
        exit_btn.clicked.connect(self.reject)

        activate_btn = QPushButton("Doğrula ve Etkinleştir")
        activate_btn.setStyleSheet("""
            QPushButton {
                background: #f59e0b;
                color: #0b0f17;
                border: none;
                border-radius: 6px;
                padding: 9px 22px;
                font-weight: 800;
                font-size: 13px;
            }
            QPushButton:hover {
                background: #fbbf24;
            }
        """)
        activate_btn.clicked.connect(self._activate)

        btn_layout.addWidget(exit_btn)
        btn_layout.addStretch()
        btn_layout.addWidget(activate_btn)
        layout.addLayout(btn_layout)

    def _copy_hwid(self):
        clipboard = QApplication.clipboard()
        clipboard.setText(self._hw_id)
        QMessageBox.information(self, "Kopyalandı", "Donanım kimliği panoya kopyalandı!")

    def _activate(self):
        key = self.key_input.text().strip()
        if not key:
            QMessageBox.warning(self, "Eksik Bilgi", "Lütfen bir aktivasyon anahtarı giriniz.")
            return

        res = verify_license_key(self._hw_id, key)
        if not res["valid"]:
            QMessageBox.critical(self, "Doğrulama Başarısız", res.get("error", "Geçersiz anahtar."))
            return

        saved = save_license(key, "Akdeniz Plastik & Metal Sanayi")
        if saved:
            self.is_licensed_success = True
            tier_text = res.get("tier", "STANDART")
            QMessageBox.information(
                self, "Lisans Başarılı",
                f"Cihaz yetkilendirmesi başarıyla tamamlandı!\nLisans Türü: {tier_text}"
            )
            self.accept()
        else:
            QMessageBox.critical(self, "Hata", "Lisans dosyası kaydedilemedi. Yazma izinlerini kontrol ediniz.")
