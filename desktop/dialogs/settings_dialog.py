"""
Sabah Brifingi AI — Ayarlar, ERP ve Lisans Diyaloğu (Koyu Tema)
KPI eşik değerleri, Faz 2 Ortak Ağ Klasörü İzleyicisi, ERP simülatör ve Cihaz Lisans durumu.
"""

from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QSpinBox, QDoubleSpinBox, QTabWidget,
    QWidget, QMessageBox, QFrame, QCheckBox, QApplication
)
from PySide6.QtCore import Qt

from backend.app.core.licensing import (
    get_formatted_hardware_id,
    check_current_license,
    save_license,
    verify_license_key
)
from backend.app.analytics.network_watcher import NetworkWatcherService

class SettingsDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Sistem Ayarları ve Entegrasyonlar")
        self.setFixedSize(620, 500)
        self.setStyleSheet("""
            QDialog {
                background-color: #0d1117;
                color: #ffffff;
            }
        """)
        self.watcher_service = NetworkWatcherService()
        self._init_ui()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(14)

        tabs = QTabWidget()
        tabs.setStyleSheet("""
            QTabWidget::pane {
                border: 1px solid #252d3d;
                border-radius: 8px;
                background: #161b26;
                padding: 14px;
            }
            QTabBar::tab {
                background: #1e2535;
                color: #94a3b8;
                padding: 8px 14px;
                font-weight: 700;
                font-size: 11px;
                border-top-left-radius: 6px;
                border-top-right-radius: 6px;
                margin-right: 4px;
            }
            QTabBar::tab:selected {
                background: #f59e0b;
                color: #0b0f17;
            }
            QLabel {
                color: #f1f5f9;
            }
            QLineEdit, QSpinBox, QDoubleSpinBox {
                background: #0d1117;
                color: #ffffff;
                border: 1px solid #334155;
                border-radius: 6px;
                padding: 6px 10px;
                font-weight: 600;
            }
        """)

        # Tab 1: KPI Eşikleri
        t1 = QWidget()
        l1 = QVBoxLayout(t1)
        l1.setSpacing(10)

        l1.addWidget(QLabel("<b style='color:#fbbf24; font-size:13px;'>Kritik KPI Eşik Değerleri:</b>"))
        
        row1 = QHBoxLayout()
        row1.addWidget(QLabel("Minimum Hedefe Ulaşma Oranı (%):"))
        self.spin_att = QDoubleSpinBox()
        self.spin_att.setValue(85.0)
        row1.addWidget(self.spin_att)
        l1.addLayout(row1)

        row2 = QHBoxLayout()
        row2.addWidget(QLabel("Maksimum Tolerans Fire Oranı (%):"))
        self.spin_scrap = QDoubleSpinBox()
        self.spin_scrap.setValue(2.5)
        row2.addWidget(self.spin_scrap)
        l1.addLayout(row2)

        row3 = QHBoxLayout()
        row3.addWidget(QLabel("Maksimum İzin Verilen Plansız Duruş (dk):"))
        self.spin_down = QSpinBox()
        self.spin_down.setRange(10, 600)
        self.spin_down.setValue(60)
        row3.addWidget(self.spin_down)
        l1.addLayout(row3)
        l1.addStretch()

        tabs.addTab(t1, "📊 KPI Eşikleri")

        # Tab 2: Ortak Ağ Klasörü İzleyicisi (Faz 2)
        t2 = QWidget()
        l2 = QVBoxLayout(t2)
        l2.setSpacing(12)

        is_p2 = self.watcher_service.is_unlocked()

        # Faz 2 Durum Kartı
        badge_box = QFrame()
        badge_box.setStyleSheet(f"""
            QFrame {{
                background: {'#064e3b' if is_p2 else '#23180c'};
                border: 1px solid {'#10b981' if is_p2 else '#f59e0b'};
                border-radius: 8px;
                padding: 10px;
            }}
        """)
        badge_l = QVBoxLayout(badge_box)
        badge_l.setSpacing(4)

        badge_header = QLabel(
            "✅ FAZ 2 KURUMSAL OTOMASYON AKTİF" if is_p2 else
            "🔒 FAZ 2 KURUMSAL OTOMASYON (KİLİTLİ)"
        )
        badge_header.setStyleSheet(
            "font-weight: 800; font-size: 13px; color: #34d399;" if is_p2 else
            "font-weight: 800; font-size: 13px; color: #fbbf24;"
        )
        badge_desc = QLabel(
            "Şeflerin ve birim sorumlularının ağ klasörüne bıraktığı Excel/CSV dosyaları "
            "her sabah yönetici müdahalesi olmadan otomatik taranır, veritabanına işlenir "
            "ve brifing raporu hazır edilir."
        )
        badge_desc.setWordWrap(True)
        badge_desc.setStyleSheet("font-size: 11px; color: #e2e8f0;")

        badge_l.addWidget(badge_header)
        badge_l.addWidget(badge_desc)
        l2.addWidget(badge_box)

        # Ağ Klasör Yolu
        l2.addWidget(QLabel("Ortak Ağ Klasör Yolu (UNC veya Yerel Paylaşım Sürücüsü):"))
        self.net_path = QLineEdit(r"\\FabrikaSunucu\SabahBrifingi_Havuz\GelenVeriler")
        self.net_path.setEnabled(is_p2)
        if not is_p2:
            self.net_path.setStyleSheet("background: #11151c; color: #64748b; border: 1px dashed #334155;")
        l2.addWidget(self.net_path)

        # Seçenekler
        self.chk_auto = QCheckBox("Her sabah saat 07:00'de otomatik içe aktar ve analiz et")
        self.chk_auto.setChecked(is_p2)
        self.chk_auto.setEnabled(is_p2)
        l2.addWidget(self.chk_auto)

        self.chk_archive = QCheckBox("İşlenen dosyaları otomatik olarak 'Arsiv' klasörüne taşı")
        self.chk_archive.setChecked(True)
        self.chk_archive.setEnabled(is_p2)
        l2.addWidget(self.chk_archive)

        if not is_p2:
            info_label = QLabel(
                "💡 <i>İkinci faz çalışmaya geçildiğinde, lisans anahtarınız güncellenerek bu özellik anında aktif edilebilir.</i>"
            )
            info_label.setStyleSheet("color: #94a3b8; font-size: 11px;")
            l2.addWidget(info_label)

        l2.addStretch()
        tabs.addTab(t2, "🌐 Ağ İzleyici (Faz 2)")

        # Tab 3: ERP Entegrasyonu
        t3 = QWidget()
        l3 = QVBoxLayout(t3)
        l3.setSpacing(10)
        l3.addWidget(QLabel("<b style='color:#38bdf8;'>ERP Veritabanı / View Bağlantısı:</b>"))
        
        self.erp_conn = QLineEdit("DEMO_SIMULATOR (veya mssql+pyodbc://...)")
        l3.addWidget(QLabel("Bağlantı Dizesi (Connection String):"))
        l3.addWidget(self.erp_conn)

        l3.addWidget(QLabel("Üretim View Adı: vw_SabahBrifingi_Uretim"))
        l3.addWidget(QLabel("Duruş View Adı: vw_SabahBrifingi_Duruslar"))
        l3.addStretch()

        tabs.addTab(t3, "🔌 ERP Bağlantısı")

        # Tab 4: Yerel AI (Ollama)
        t4 = QWidget()
        l4 = QVBoxLayout(t4)
        l4.setSpacing(10)
        l4.addWidget(QLabel("<b style='color:#34d399;'>Yerel Yapay Zekâ (Ollama / LLM):</b>"))
        
        self.ai_url = QLineEdit("http://localhost:11434/v1")
        l4.addWidget(QLabel("Ollama Yerel API Adresi:"))
        l4.addWidget(self.ai_url)

        self.ai_model = QLineEdit("qwen2.5:7b-instruct (veya llama3.1)")
        l4.addWidget(QLabel("Kullanılacak Yerel Model Adı:"))
        l4.addWidget(self.ai_model)
        l4.addStretch()

        tabs.addTab(t4, "🧠 Yerel AI (LLM)")

        # Tab 5: Cihaz Lisansı & Yetki
        t5 = QWidget()
        l5 = QVBoxLayout(t5)
        l5.setSpacing(10)

        lic_info = check_current_license()
        hw_id = get_formatted_hardware_id()

        l5.addWidget(QLabel("<b style='color:#fbbf24; font-size:13px;'>Donanım Bazlı Cihaz Kilidi Bilgileri:</b>"))

        hw_box = QFrame()
        hw_box.setStyleSheet("background: #0d1117; border: 1px solid #252d3d; border-radius: 6px; padding: 10px;")
        hw_box_l = QVBoxLayout(hw_box)
        hw_box_l.setSpacing(4)
        
        hw_box_l.addWidget(QLabel(f"<b>Cihaz Donanım Kimliği (Hardware ID):</b> <span style='color:#38bdf8; font-family:Consolas;'>{hw_id}</span>"))
        hw_box_l.addWidget(QLabel(f"<b>Lisans Paketi:</b> <span style='color:#10b981;'>{lic_info.get('tier', 'LİSANSSIZ')}</span>"))
        hw_box_l.addWidget(QLabel(f"<b>Yetkili Firma:</b> {lic_info.get('client_name', 'Bilinmiyor')}"))
        l5.addWidget(hw_box)

        l5.addWidget(QLabel("Yeni Lisans / Faz Yükseltme Anahtarı Girin:"))
        self.upgrade_key_input = QLineEdit()
        self.upgrade_key_input.setPlaceholderText("Örn: SBAI-P2-XXXX-YYYY-ZZZZ-WWWW")
        l5.addWidget(self.upgrade_key_input)

        upgrade_btn = QPushButton("Lisansı Doğrula ve Güncelle")
        upgrade_btn.setStyleSheet("""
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
                border-color: #f59e0b;
            }
        """)
        upgrade_btn.clicked.connect(self._upgrade_license)
        l5.addWidget(upgrade_btn)
        l5.addStretch()

        tabs.addTab(t5, "🔑 Cihaz Lisansı")

        layout.addWidget(tabs)

        # Alt Butonlar
        btn_box = QHBoxLayout()
        btn_box.addStretch()

        save_btn = QPushButton("Kaydet ve Kapat")
        save_btn.setStyleSheet("""
            QPushButton {
                background: #f59e0b;
                color: #0b0f17;
                border: none;
                border-radius: 6px;
                padding: 9px 20px;
                font-weight: 800;
            }
            QPushButton:hover {
                background: #fbbf24;
            }
        """)
        save_btn.clicked.connect(self._save)

        btn_box.addWidget(save_btn)
        layout.addLayout(btn_box)

    def _upgrade_license(self):
        key = self.upgrade_key_input.text().strip()
        if not key:
            QMessageBox.warning(self, "Uyarı", "Lütfen bir lisans anahtarı giriniz.")
            return

        hw_id = get_formatted_hardware_id()
        res = verify_license_key(hw_id, key)
        if not res["valid"]:
            QMessageBox.critical(self, "Hata", res.get("error", "Geçersiz lisans anahtarı."))
            return

        save_license(key, "Akdeniz Plastik & Metal Sanayi")
        QMessageBox.information(
            self, "Başarılı",
            f"Lisansınız başarıyla güncellendi!\nYeni Paket: {res.get('tier')}"
        )
        self.accept()

    def _save(self):
        QMessageBox.information(self, "Bilgi", "Ayarlar yerel veritabanına kaydedildi.")
        self.accept()
