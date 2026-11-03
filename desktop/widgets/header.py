"""
Sabah Brifingi AI — Üst Header Kontrol Çubuğu (Koyu Tema)
Tarih seçici, arama kutusu ve yüksek kontrastlı hızlı butonlar.
"""

from datetime import date
from PySide6.QtWidgets import (
    QWidget, QHBoxLayout, QVBoxLayout, QLabel, QLineEdit,
    QPushButton, QDateEdit
)
from PySide6.QtCore import Qt, Signal, QDate

class HeaderWidget(QWidget):
    date_changed = Signal(date)
    upload_clicked = Signal()
    pdf_clicked = Signal()
    ai_clicked = Signal()
    search_changed = Signal(str)

    def __init__(self, initial_date: date, parent=None):
        super().__init__(parent)
        self.setObjectName("HeaderContainer")
        self.current_date = initial_date
        self._init_ui()

    def _init_ui(self):
        main_layout = QHBoxLayout(self)
        main_layout.setContentsMargins(10, 8, 10, 8)
        main_layout.setSpacing(16)

        # 1. Sol: Fabrika Başlığı
        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        
        main_title = QLabel("Yönetici Operasyon Paneli")
        main_title.setObjectName("HeaderTitle")
        
        sub_title = QLabel("Akdeniz Plastik & Metal Sanayi A.Ş. • Günlük Üretim & Stok")
        sub_title.setObjectName("HeaderSubtitle")
        
        title_box.addWidget(main_title)
        title_box.addWidget(sub_title)
        main_layout.addLayout(title_box)

        main_layout.addStretch()

        # 2. Orta: Arama Kutusu
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("🔍 Sipariş, makine veya ürün ara...")
        self.search_input.setProperty("class", "search-box")
        self.search_input.setFixedWidth(240)
        self.search_input.textChanged.connect(self.search_changed.emit)
        main_layout.addWidget(self.search_input)

        # 3. Tarih Seçici
        date_box = QHBoxLayout()
        date_box.setSpacing(6)

        self.date_picker = QDateEdit()
        self.date_picker.setCalendarPopup(True)
        self.date_picker.setDisplayFormat("yyyy-MM-dd")
        self.date_picker.setDate(QDate(self.current_date.year, self.current_date.month, self.current_date.day))
        self.date_picker.setStyleSheet("""
            QDateEdit {
                background-color: #161b26;
                color: #ffffff;
                border: 1px solid #252d3d;
                border-radius: 8px;
                padding: 6px 12px;
                font-weight: 700;
                font-size: 12px;
            }
            QDateEdit:focus {
                border: 1px solid #f59e0b;
            }
            QDateEdit::drop-down {
                subcontrol-origin: padding;
                subcontrol-position: top right;
                width: 20px;
                border: none;
            }
            QCalendarWidget QWidget {
                background-color: #161b26;
                color: #ffffff;
            }
        """)
        self.date_picker.dateChanged.connect(self._on_date_changed)
        date_box.addWidget(self.date_picker)

        today_btn = QPushButton("Bugün")
        today_btn.setProperty("class", "btn-secondary")
        today_btn.setCursor(Qt.PointingHandCursor)
        today_btn.clicked.connect(self._set_today)
        date_box.addWidget(today_btn)

        main_layout.addLayout(date_box)

        # 4. Hızlı Aksiyon Butonları
        upload_btn = QPushButton("📥 Excel Yükle")
        upload_btn.setProperty("class", "btn-secondary")
        upload_btn.setCursor(Qt.PointingHandCursor)
        upload_btn.clicked.connect(self.upload_clicked.emit)
        main_layout.addWidget(upload_btn)

        pdf_btn = QPushButton("📄 PDF Raporu")
        pdf_btn.setProperty("class", "btn-dark")
        pdf_btn.setCursor(Qt.PointingHandCursor)
        pdf_btn.clicked.connect(self.pdf_clicked.emit)
        main_layout.addWidget(pdf_btn)

        ai_btn = QPushButton("✨ AI Değerlendir")
        ai_btn.setProperty("class", "btn-primary")
        ai_btn.setCursor(Qt.PointingHandCursor)
        ai_btn.clicked.connect(self.ai_clicked.emit)
        main_layout.addWidget(ai_btn)

    def _on_date_changed(self, qdate: QDate):
        self.current_date = date(qdate.year(), qdate.month(), qdate.day())
        self.date_changed.emit(self.current_date)

    def _set_today(self):
        today = date.today()
        self.date_picker.setDate(QDate(today.year, today.month, today.day))
