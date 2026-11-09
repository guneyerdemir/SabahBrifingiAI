"""
Sabah Brifingi AI — Ayarlar, ERP ve Lisans Diyaloğu (Koyu Tema)
KPI eşik değerleri, Faz 2 Ortak Ağ Klasörü İzleyicisi, ERP simülatör ve Cihaz Lisans durumu.
"""

from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QSpinBox, QDoubleSpinBox, QTabWidget,
    QWidget, QMessageBox, QFrame, QCheckBox, QApplication,
    QFileDialog, QTimeEdit, QComboBox
)
from PySide6.QtCore import Qt, QTime

from backend.app.core.config import settings
from backend.app.core.ai.router import ai_router

from backend.app.core.licensing import (
    get_formatted_hardware_id,
    check_current_license,
    save_license,
    verify_license_key
)
from backend.app.services.folder_watcher_service import FolderWatcherService

class SettingsDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Sistem Ayarları ve Entegrasyonlar")
        self.setFixedSize(660, 580)
        self.setStyleSheet("""
            QDialog {
                background-color: #0d1117;
                color: #ffffff;
            }
        """)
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

        # Tab 2: Klasör Dinleme & Otomatik İçe Aktarma
        t2 = QWidget()
        l2 = QVBoxLayout(t2)
        l2.setSpacing(10)

        watcher_cfg = FolderWatcherService.get_config()

        # Bilgi ve Durum Kartı
        badge_box = QFrame()
        badge_box.setStyleSheet("""
            QFrame {
                background: #0f2338;
                border: 1px solid #38bdf8;
                border-radius: 8px;
                padding: 10px;
            }
        """)
        badge_l = QVBoxLayout(badge_box)
        badge_l.setSpacing(4)

        badge_header = QLabel("⚡ OTOMATİK KLASÖR DİNLEME & MODÜL İZOLASYONU")
        badge_header.setStyleSheet("font-weight: 800; font-size: 12px; color: #38bdf8;")
        badge_desc = QLabel(
            "ERP'den dışa aktarılan veya ortak klasöre bırakılan Excel/CSV dosyaları otomatik taranır. "
            "Sistem dosya başlıklarını inceleyerek Şarküteri ve Üretim kayıtlarını hatasız ayrıştırır, "
            "verilerin birbirine karışmasını engeller ve raporları anında yeniler."
        )
        badge_desc.setWordWrap(True)
        badge_desc.setStyleSheet("font-size: 11px; color: #cbd5e1;")

        badge_l.addWidget(badge_header)
        badge_l.addWidget(badge_desc)
        l2.addWidget(badge_box)

        # Klasör Yolu Seçimi
        l2.addWidget(QLabel("<b>İzlenecek Klasör Yolu (ERP Export / Veri Havuzu):</b>"))
        folder_row = QHBoxLayout()
        self.txt_watch_folder = QLineEdit(watcher_cfg.get("watch_folder", ""))
        self.txt_watch_folder.setPlaceholderText("Örn: C:\\SabahBrifingiAI\\data\\storage\\inbox")

        btn_browse = QPushButton("📁 Gözat...")
        btn_browse.setStyleSheet("""
            QPushButton {
                background: #1e293b;
                color: #ffffff;
                font-weight: 700;
                padding: 6px 12px;
                border: 1px solid #475569;
                border-radius: 6px;
            }
            QPushButton:hover {
                background: #334155;
            }
        """)
        btn_browse.setCursor(Qt.PointingHandCursor)
        btn_browse.clicked.connect(self._browse_watch_folder)

        folder_row.addWidget(self.txt_watch_folder, 1)
        folder_row.addWidget(btn_browse)
        l2.addLayout(folder_row)

        # Saat ve Otomatik Aktarım Ayarları
        time_row = QHBoxLayout()
        self.chk_auto = QCheckBox("Zaman Ayarlı Otomatik İçe Aktarmayı Etkinleştir")
        self.chk_auto.setChecked(watcher_cfg.get("auto_import_enabled", True))

        t_val = watcher_cfg.get("daily_time", "07:30")
        try:
            h, m = [int(x) for x in t_val.split(":")]
            q_time = QTime(h, m)
        except Exception:
            q_time = QTime(7, 30)

        self.time_picker = QTimeEdit(q_time)
        self.time_picker.setDisplayFormat("HH:mm")
        self.time_picker.setStyleSheet("background: #0d1117; color: #ffffff; padding: 4px; border: 1px solid #334155;")

        time_row.addWidget(self.chk_auto)
        time_row.addSpacing(10)
        time_row.addWidget(QLabel("Her Sabah Saat:"))
        time_row.addWidget(self.time_picker)
        time_row.addStretch()
        l2.addLayout(time_row)

        self.chk_archive = QCheckBox("İşlenen dosyaları otomatik olarak 'arsiv' klasörüne taşı (Mükerrerliği önler)")
        self.chk_archive.setChecked(watcher_cfg.get("archive_processed", True))
        l2.addWidget(self.chk_archive)

        # Manuel Tara ve Aktar Butonu
        btn_scan_now = QPushButton("🔄 Bu Klasörü Şimdi Tara ve İçe Aktar")
        btn_scan_now.setStyleSheet("""
            QPushButton {
                background: #10b981;
                color: #ffffff;
                font-weight: 800;
                font-size: 12px;
                padding: 8px 16px;
                border: none;
                border-radius: 6px;
            }
            QPushButton:hover {
                background: #059669;
            }
        """)
        btn_scan_now.setCursor(Qt.PointingHandCursor)
        btn_scan_now.clicked.connect(self._run_scan_now)
        l2.addWidget(btn_scan_now)

        l2.addStretch()
        tabs.addTab(t2, "📂 Klasör Dinleme & Otomasyon")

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

        # Tab 4: Hibrit AI ve Gizlilik
        t4 = QWidget()
        l4 = QVBoxLayout(t4)
        l4.setSpacing(8)

        l4.addWidget(QLabel("<b style='color:#38bdf8; font-size:12px;'>🤖 Hibrit AI ve Karar Destek Modeli:</b>"))

        # Sağlayıcı Seçimi
        p_row = QHBoxLayout()
        p_row.addWidget(QLabel("AI Sağlayıcısı:"))
        self.combo_ai_provider = QComboBox()
        self.combo_ai_provider.setStyleSheet("background: #0d1117; color: #ffffff; padding: 5px; border: 1px solid #334155; border-radius: 6px;")
        self.combo_ai_provider.addItem("Dahili Deterministik Zekâ Motoru (%100 Çevrimdışı)", "INTERNAL")
        self.combo_ai_provider.addItem("Yerel Ollama (Llama 3 / Mistral / Qwen)", "OLLAMA")
        self.combo_ai_provider.addItem("OpenAI (GPT-4o / GPT-4o-mini)", "OPENAI")
        self.combo_ai_provider.addItem("Google Gemini (gemini-1.5-flash)", "GEMINI")
        self.combo_ai_provider.addItem("Anthropic Claude (claude-3-5-haiku)", "ANTHROPIC")

        current_prov = getattr(settings, "AI_PROVIDER", "INTERNAL").upper()
        idx = self.combo_ai_provider.findData(current_prov)
        if idx >= 0:
            self.combo_ai_provider.setCurrentIndex(idx)
        p_row.addWidget(self.combo_ai_provider, 1)
        l4.addLayout(p_row)

        # Model Adı
        m_row = QHBoxLayout()
        m_row.addWidget(QLabel("Model Adı:"))
        self.txt_ai_model = QLineEdit(getattr(settings, "OPENAI_MODEL", "gpt-4o-mini"))
        m_row.addWidget(self.txt_ai_model, 1)
        l4.addLayout(m_row)

        # API Anahtarı (Şifreli Alan)
        k_row = QHBoxLayout()
        k_row.addWidget(QLabel("API Anahtarı:"))
        self.txt_api_key = QLineEdit(getattr(settings, "OPENAI_API_KEY", "") or "")
        self.txt_api_key.setEchoMode(QLineEdit.Password)
        self.txt_api_key.setPlaceholderText("sk-... veya AI Studio Key")
        self.chk_show_key = QCheckBox("Göster")
        self.chk_show_key.toggled.connect(lambda checked: self.txt_api_key.setEchoMode(QLineEdit.Normal if checked else QLineEdit.Password))
        k_row.addWidget(self.txt_api_key, 1)
        k_row.addWidget(self.chk_show_key)
        l4.addLayout(k_row)

        # Yerel URL (Ollama vb.)
        u_row = QHBoxLayout()
        u_row.addWidget(QLabel("Yerel Endpoint (Ollama):"))
        self.txt_ai_url = QLineEdit(getattr(settings, "LOCAL_LLM_URL", "http://localhost:11434") or "http://localhost:11434")
        u_row.addWidget(self.txt_ai_url, 1)
        l4.addLayout(u_row)

        # Gizlilik ve Çevrimdışı Seçenekleri
        self.chk_ai_privacy = QCheckBox("🛡️ AI Veri Gizlilik Filtresini Etkinleştir (Kişisel verileri, parolaları maskele)")
        self.chk_ai_privacy.setChecked(True)
        l4.addWidget(self.chk_ai_privacy)

        self.chk_ai_offline = QCheckBox("🔒 Yalnızca Yerel/Çevrimdışı Çalış (Dış bulut servislerine veri aktarımını engelle)")
        self.chk_ai_offline.setChecked(current_prov == "INTERNAL")
        l4.addWidget(self.chk_ai_offline)

        # Bağlantı Testi ve Durum Çubuğu
        test_row = QHBoxLayout()
        btn_test_ai = QPushButton("🔌 Bağlantıyı Test Et")
        btn_test_ai.setStyleSheet("""
            QPushButton {
                background: #1e293b;
                color: #38bdf8;
                font-weight: 700;
                padding: 6px 14px;
                border: 1px solid #0284c7;
                border-radius: 6px;
            }
            QPushButton:hover {
                background: #0369a1;
                color: #ffffff;
            }
        """)
        btn_test_ai.setCursor(Qt.PointingHandCursor)
        btn_test_ai.clicked.connect(self._test_ai_connection)

        self.lbl_ai_status = QLabel("<span style='color:#94a3b8;'>Durum: Test edilmedi.</span>")
        test_row.addWidget(btn_test_ai)
        test_row.addWidget(self.lbl_ai_status, 1)
        l4.addLayout(test_row)

        l4.addStretch()
        tabs.addTab(t4, "🧠 Hibrit AI ve Gizlilik")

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

    def _browse_watch_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "İzlenecek Klasörü Seçiniz", self.txt_watch_folder.text())
        if folder:
            self.txt_watch_folder.setText(folder)

    def _run_scan_now(self):
        # Önce mevcut yolu kaydet
        folder = self.txt_watch_folder.text().strip()
        if not folder:
            QMessageBox.warning(self, "Uyarı", "Lütfen geçerli bir klasör yolu belirtiniz.")
            return

        cfg = FolderWatcherService.get_config()
        cfg["watch_folder"] = folder
        cfg["auto_import_enabled"] = self.chk_auto.isChecked()
        cfg["daily_time"] = self.time_picker.time().toString("HH:mm")
        cfg["archive_processed"] = self.chk_archive.isChecked()
        FolderWatcherService.save_config(cfg)

        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            res = FolderWatcherService.scan_and_import()
        finally:
            QApplication.restoreOverrideCursor()

        if res.get("imported_count", 0) > 0:
            details = "\n".join([f"• {f['filename']} -> [{f['module']}] ({f.get('records', 0)} kayıt)" for f in res.get("files_processed", [])])
            QMessageBox.information(self, "İçe Aktarma Başarılı", f"{res['message']}\n\nİşlenen Dosyalar:\n{details}")
        else:
            QMessageBox.information(self, "Klasör Taraması", res.get("message", "Yeni dosya bulunamadı."))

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

    def _test_ai_connection(self):
        prov_id = self.combo_ai_provider.currentData() or "INTERNAL"
        api_key = self.txt_api_key.text().strip()
        model_name = self.txt_ai_model.text().strip()
        url = self.txt_ai_url.text().strip()

        QApplication.setOverrideCursor(Qt.WaitCursor)
        self.lbl_ai_status.setText("<span style='color:#38bdf8;'>Bağlantı test ediliyor...</span>")
        QApplication.processEvents()

        try:
            kwargs = {}
            if prov_id in ("OPENAI", "GEMINI", "ANTHROPIC"):
                kwargs["api_key"] = api_key
                kwargs["model"] = model_name
            elif prov_id == "OLLAMA":
                kwargs["endpoint_url"] = url
                kwargs["model"] = model_name

            res = ai_router.test_provider_connection(prov_id, **kwargs)
            if res.get("connected"):
                self.lbl_ai_status.setText(
                    f"<span style='color:#10b981; font-weight:700;'>✓ Başarılı ({res.get('latency_ms', 0)} ms)</span>: {res.get('details', '')}"
                )
            else:
                self.lbl_ai_status.setText(
                    f"<span style='color:#ef4444; font-weight:700;'>✗ Başarısız</span>: {res.get('details', 'Bağlantı kurulamadı.')}"
                )
        except Exception as e:
            self.lbl_ai_status.setText(f"<span style='color:#ef4444;'>Hata: {str(e)}</span>")
        finally:
            QApplication.restoreOverrideCursor()

    def _save(self):
        folder = self.txt_watch_folder.text().strip()
        if folder:
            cfg = FolderWatcherService.get_config()
            cfg["watch_folder"] = folder
            cfg["auto_import_enabled"] = self.chk_auto.isChecked()
            cfg["daily_time"] = self.time_picker.time().toString("HH:mm")
            cfg["archive_processed"] = self.chk_archive.isChecked()
            FolderWatcherService.save_config(cfg)

        # AI Ayarlarını Kaydet
        prov_id = self.combo_ai_provider.currentData() or "INTERNAL"
        settings.AI_PROVIDER = prov_id
        if self.txt_api_key.text().strip():
            settings.OPENAI_API_KEY = self.txt_api_key.text().strip()
        if self.txt_ai_model.text().strip():
            settings.OPENAI_MODEL = self.txt_ai_model.text().strip()
        if self.txt_ai_url.text().strip():
            settings.LOCAL_LLM_URL = self.txt_ai_url.text().strip()

        QMessageBox.information(self, "Bilgi", "Ayarlar, klasör dinleme ve AI yapılandırması başarıyla kaydedildi.")
        self.accept()
