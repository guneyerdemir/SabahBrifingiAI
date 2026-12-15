"""
Sabah Brifingi AI — İlk Kurulum (15 Günlük Ücretsiz Deneme), Firma Kaydı ve Lisans Aktivasyon Penceresi
- İlk kurulumda şifre veya donanım kodu istemeden Firma Adı, Yetkili Adı, Telefon ve E-posta ile
  15 günlük tam özellikli ücretsiz deneme başlatır.
- Kayıt / satın alma talebini guneyerdemir@gmail.com (mailto / pano / HTTPS webhook) üzerinden iletir.
- Gerçek satın alma sonrası Ed25519 imzalı aktivasyon anahtarıyla tam sürümü kalıcı etkinleştirir.
"""

from typing import Optional
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QMessageBox, QFrame, QApplication, QTabWidget,
    QWidget, QCheckBox, QFormLayout
)
from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices

from backend.app.core.licensing import (
    VENDOR_SUPPORT_EMAIL,
    TRIAL_DURATION_DAYS,
    get_formatted_hardware_id,
    verify_license_key,
    save_license,
    start_trial_registration,
    get_trial_status,
    get_effective_access_state,
    build_lead_contact_payload,
    send_lead_notification,
)


class LicenseDialog(QDialog):
    def __init__(self, parent=None, initial_tab: str = "auto"):
        super().__init__(parent)
        self._hw_id = get_formatted_hardware_id()
        self._access_state = get_effective_access_state()
        self.is_licensed_success = False
        self.trial_started_success = False

        self.setWindowTitle("Sabah Brifingi AI — Kurulum, 15 Günlük Deneme ve Lisans Aktivasyonu")
        self.setFixedSize(600, 560)
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowContextHelpButtonHint)
        self.setStyleSheet("""
            QDialog {
                background-color: #0d1117;
                color: #f1f5f9;
            }
            QLabel {
                color: #f1f5f9;
            }
            QTabWidget::pane {
                border: 1px solid #252d3d;
                background-color: #111827;
                border-radius: 8px;
            }
            QTabBar::tab {
                background: #161b26;
                color: #94a3b8;
                padding: 9px 18px;
                border-top-left-radius: 6px;
                border-top-right-radius: 6px;
                margin-right: 4px;
                font-weight: 700;
                font-size: 12px;
            }
            QTabBar::tab:selected {
                background: #1e293b;
                color: #fbbf24;
                border-bottom: 2px solid #f59e0b;
            }
            QLineEdit {
                background: #0d1117;
                color: #ffffff;
                border: 1px solid #334155;
                border-radius: 6px;
                padding: 8px 10px;
                font-size: 12.5px;
            }
            QLineEdit:focus {
                border-color: #f59e0b;
            }
            QCheckBox {
                color: #cbd5e1;
                font-size: 11.5px;
            }
        """)

        self._init_ui()

        # Açılış sekmesini duruma göre belirle
        if initial_tab == "activate":
            self.tabs.setCurrentIndex(1)
        elif initial_tab == "trial":
            self.tabs.setCurrentIndex(0)
        else:
            mode = self._access_state.get("mode")
            if mode == "REGISTRATION_REQUIRED":
                self.tabs.setCurrentIndex(0)
            else:
                self.tabs.setCurrentIndex(1)

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 18, 22, 18)
        layout.setSpacing(12)

        # Üst Başlık
        title = QLabel("🔐 Sabah Brifingi AI — Hoş Geldiniz & Lisans Yönetimi")
        title.setStyleSheet("font-size: 16px; font-weight: 800; color: #fbbf24;")
        subtitle = QLabel(
            f"İlk kurulumda şifre veya kod beklemeden {TRIAL_DURATION_DAYS} gün boyunca tüm özellikleri ücretsiz "
            f"deneyebilirsiniz. Satın alma ve destek: {VENDOR_SUPPORT_EMAIL}"
        )
        subtitle.setWordWrap(True)
        subtitle.setStyleSheet("font-size: 11.5px; color: #94a3b8;")
        layout.addWidget(title)
        layout.addWidget(subtitle)

        # Sekmeler
        self.tabs = QTabWidget()
        layout.addWidget(self.tabs, 1)

        self._build_trial_tab()
        self._build_activate_tab()

        # Alt Kapat / Çıkış Butonu
        bottom_row = QHBoxLayout()
        is_first_launch = (self._access_state.get("mode") == "REGISTRATION_REQUIRED")
        cancel_lbl = "Uygulamadan Çık" if is_first_launch else "Kapat"
        exit_btn = QPushButton(cancel_lbl)
        exit_btn.setStyleSheet("""
            QPushButton {
                background: transparent;
                color: #94a3b8;
                border: 1px solid #334155;
                border-radius: 6px;
                padding: 8px 16px;
                font-weight: 600;
            }
            QPushButton:hover {
                background: #1e293b;
                color: #ef4444;
                border-color: #ef4444;
            }
        """)
        exit_btn.clicked.connect(self.reject)
        bottom_row.addWidget(exit_btn)
        bottom_row.addStretch()
        layout.addLayout(bottom_row)

    # -------------------------------------------------------------------------
    # TAB 1: 15 Günlük Ücretsiz Deneme & Firma Kaydı
    # -------------------------------------------------------------------------
    def _build_trial_tab(self):
        tab = QWidget()
        lay = QVBoxLayout(tab)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(10)

        existing_reg = (self._access_state.get("registration") or {})
        mode = self._access_state.get("mode")

        if mode == "TRIAL_EXPIRED":
            banner = QLabel(
                f"⚠️ {TRIAL_DURATION_DAYS} günlük deneme süreniz dolmuştur. "
                "Tam sürümü etkinleştirmek için sağdaki 'Tam Sürüm Aktivasyonu' sekmesinden lisans anahtarınızı giriniz."
            )
            banner.setWordWrap(True)
            banner.setStyleSheet(
                "background: #451a1a; color: #fecaca; border: 1px solid #ef4444; "
                "border-radius: 6px; padding: 8px 10px; font-size: 11.5px; font-weight: 600;"
            )
            lay.addWidget(banner)
        elif mode == "TRIAL_ACTIVE":
            rem = self._access_state.get("days_remaining", 0)
            banner = QLabel(
                f"🎁 15 Günlük Ücretsiz Deneme Sürümünüz Aktif ({rem} gün kaldı). "
                "İletişim bilgilerinizi güncelleyebilir veya satın alma talebi iletebilirsiniz."
            )
            banner.setWordWrap(True)
            banner.setStyleSheet(
                "background: #172554; color: #bae6fd; border: 1px solid #38bdf8; "
                "border-radius: 6px; padding: 8px 10px; font-size: 11.5px; font-weight: 600;"
            )
            lay.addWidget(banner)

        form = QFormLayout()
        form.setSpacing(8)
        form.setLabelAlignment(Qt.AlignRight)

        self.company_input = QLineEdit(existing_reg.get("company_name", ""))
        self.company_input.setPlaceholderText("Örn: Anadolu Perakende Ticaret A.Ş.")

        self.contact_input = QLineEdit(existing_reg.get("contact_name", ""))
        self.contact_input.setPlaceholderText("Örn: Ahmet Yılmaz")

        self.phone_input = QLineEdit(existing_reg.get("phone", ""))
        self.phone_input.setPlaceholderText("Örn: 0532 555 00 00")

        self.email_input = QLineEdit(existing_reg.get("email", ""))
        self.email_input.setPlaceholderText("Örn: ahmet@firma.com")

        form.addRow("Firma Adı *:", self.company_input)
        form.addRow("Yetkili Adı Soyadı *:", self.contact_input)
        form.addRow("Telefon *:", self.phone_input)
        form.addRow("E-posta *:", self.email_input)
        lay.addLayout(form)

        self.kvkk_chk = QCheckBox(
            f"Firma ve yetkili iletişim bilgilerimin deneme/lisans ve teknik destek amacıyla "
            f"{VENDOR_SUPPORT_EMAIL} ile paylaşılmasını onaylıyorum."
        )
        self.kvkk_chk.setChecked(True)
        lay.addWidget(self.kvkk_chk)

        # Ana Aksiyon: 15 Günlük Denemeyi Başlat
        self.start_trial_btn = QPushButton(f"🚀 {TRIAL_DURATION_DAYS} Günlük Ücretsiz Denemeyi Başlat (Şifresiz)")
        self.start_trial_btn.setCursor(Qt.PointingHandCursor)
        self.start_trial_btn.setStyleSheet("""
            QPushButton {
                background: #10b981;
                color: #ffffff;
                border: none;
                border-radius: 6px;
                padding: 11px 18px;
                font-weight: 800;
                font-size: 13px;
            }
            QPushButton:hover {
                background: #059669;
            }
            QPushButton:disabled {
                background: #334155;
                color: #94a3b8;
            }
        """)
        self.start_trial_btn.clicked.connect(self._start_trial)
        if mode == "TRIAL_EXPIRED":
            self.start_trial_btn.setEnabled(False)
            self.start_trial_btn.setText("Deneme Süresi Doldu — Lütfen Lisans Anahtarı Giriniz")
        lay.addWidget(self.start_trial_btn)

        # Yardımcı İletişim Butonları (Bilgileri Doğrudan guneyerdemir@gmail.com'a İletme)
        comm_row = QHBoxLayout()
        comm_row.setSpacing(8)

        mail_btn = QPushButton(f"📧 {VENDOR_SUPPORT_EMAIL} Adresine Gönder")
        mail_btn.setCursor(Qt.PointingHandCursor)
        mail_btn.setStyleSheet(self._secondary_btn_style())
        mail_btn.clicked.connect(lambda: self._send_email_request("15_GUNLUK_DENEME_BILDIRIMI"))

        copy_req_btn = QPushButton("📋 Bilgileri & Cihaz Kimliğini Kopyala")
        copy_req_btn.setCursor(Qt.PointingHandCursor)
        copy_req_btn.setStyleSheet(self._secondary_btn_style())
        copy_req_btn.clicked.connect(lambda: self._copy_request_text("15_GUNLUK_DENEME_BILDIRIMI"))

        comm_row.addWidget(mail_btn)
        comm_row.addWidget(copy_req_btn)
        lay.addLayout(comm_row)
        lay.addStretch()

        self.tabs.addTab(tab, f"🚀 {TRIAL_DURATION_DAYS} Günlük Ücretsiz Deneme")

    # -------------------------------------------------------------------------
    # TAB 2: Tam Sürüm Satın Alma & Ed25519 Lisans Aktivasyonu
    # -------------------------------------------------------------------------
    def _build_activate_tab(self):
        tab = QWidget()
        lay = QVBoxLayout(tab)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(12)

        info_lbl = QLabel(
            f"Tam sürüm satın alma sonrasında size iletilen Ed25519 imzalı aktivasyon anahtarını "
            f"aşağıya yapıştırarak tüm kısıtlamaları anında kaldırabilirsiniz. "
            f"Lisans kodu talebi için Donanım Kimliğinizi <b>{VENDOR_SUPPORT_EMAIL}</b> adresine iletiniz."
        )
        info_lbl.setWordWrap(True)
        info_lbl.setStyleSheet("font-size: 12px; color: #cbd5e1;")
        lay.addWidget(info_lbl)

        # Donanım Kimliği Kartı
        hw_box = QFrame()
        hw_box.setStyleSheet("""
            QFrame {
                background: #161b26;
                border: 1px solid #252d3d;
                border-radius: 8px;
                padding: 8px;
            }
        """)
        hw_layout = QVBoxLayout(hw_box)
        hw_layout.setSpacing(6)

        hw_label = QLabel("BU BİLGİSAYARIN DONANIM KİMLİĞİ (HARDWARE ID):")
        hw_label.setStyleSheet("font-size: 11px; font-weight: 700; color: #38bdf8;")

        hw_val_row = QHBoxLayout()
        self.hw_val = QLabel(self._hw_id)
        self.hw_val.setStyleSheet(
            "font-size: 14px; font-weight: 800; color: #ffffff; font-family: 'Consolas', monospace; "
            "background: #0d1117; padding: 6px 10px; border-radius: 6px; border: 1px solid #334155;"
        )
        self.hw_val.setTextInteractionFlags(Qt.TextSelectableByMouse)

        copy_hw_btn = QPushButton("📋 Kopyala")
        copy_hw_btn.setCursor(Qt.PointingHandCursor)
        copy_hw_btn.setStyleSheet(self._secondary_btn_style())
        copy_hw_btn.clicked.connect(self._copy_hwid)

        hw_val_row.addWidget(self.hw_val, 1)
        hw_val_row.addWidget(copy_hw_btn)
        hw_layout.addWidget(hw_label)
        hw_layout.addLayout(hw_val_row)
        lay.addWidget(hw_box)

        # Tek Tıkla Satın Alma / Lisans Talep Butonları
        buy_row = QHBoxLayout()
        buy_mail_btn = QPushButton(f"🛒 Lisans Talebi Gönder ({VENDOR_SUPPORT_EMAIL})")
        buy_mail_btn.setCursor(Qt.PointingHandCursor)
        buy_mail_btn.setStyleSheet(self._secondary_btn_style())
        buy_mail_btn.clicked.connect(lambda: self._send_email_request("TAM_SURUM_LISANS_TALEBI"))

        buy_copy_btn = QPushButton("📋 Satın Alma Bilgilerini Kopyala")
        buy_copy_btn.setCursor(Qt.PointingHandCursor)
        buy_copy_btn.setStyleSheet(self._secondary_btn_style())
        buy_copy_btn.clicked.connect(lambda: self._copy_request_text("TAM_SURUM_LISANS_TALEBI"))

        buy_row.addWidget(buy_mail_btn)
        buy_row.addWidget(buy_copy_btn)
        lay.addLayout(buy_row)

        # Aktivasyon Anahtarı Girişi
        key_label = QLabel("Aktivasyon / Lisans Anahtarı (SBAI-LIC-...):")
        key_label.setStyleSheet("font-size: 12px; font-weight: 700; color: #f1f5f9;")
        self.key_input = QLineEdit()
        self.key_input.setPlaceholderText("SBAI-LIC-...")
        self.key_input.setStyleSheet(
            "background: #0d1117; color: #ffffff; border: 1px solid #334155; "
            "border-radius: 6px; padding: 10px 12px; font-size: 12.5px; font-family: 'Consolas', monospace;"
        )
        lay.addWidget(key_label)
        lay.addWidget(self.key_input)

        activate_btn = QPushButton("✅ Doğrula ve Tam Sürümü Etkinleştir")
        activate_btn.setCursor(Qt.PointingHandCursor)
        activate_btn.setStyleSheet("""
            QPushButton {
                background: #f59e0b;
                color: #0b0f17;
                border: none;
                border-radius: 6px;
                padding: 11px 22px;
                font-weight: 800;
                font-size: 13px;
            }
            QPushButton:hover {
                background: #fbbf24;
            }
        """)
        activate_btn.clicked.connect(self._activate)
        lay.addWidget(activate_btn)
        lay.addStretch()

        self.tabs.addTab(tab, "🔐 Tam Sürüm Aktivasyonu")

    @staticmethod
    def _secondary_btn_style() -> str:
        return """
            QPushButton {
                background: #1e293b;
                color: #f1f5f9;
                border: 1px solid #475569;
                border-radius: 6px;
                padding: 7px 12px;
                font-weight: 600;
                font-size: 11.5px;
            }
            QPushButton:hover {
                background: #334155;
                border-color: #38bdf8;
                color: #ffffff;
            }
        """

    def _collect_contact_fields(self):
        return (
            self.company_input.text().strip(),
            self.contact_input.text().strip(),
            self.phone_input.text().strip(),
            self.email_input.text().strip(),
        )

    def _start_trial(self):
        company, contact, phone, email = self._collect_contact_fields()
        try:
            res = start_trial_registration(
                company_name=company,
                contact_name=contact,
                phone=phone,
                email=email,
                kvkk_accepted=self.kvkk_chk.isChecked(),
            )
        except ValueError as ve:
            QMessageBox.warning(self, "Eksik veya Hatalı Bilgi", str(ve))
            return

        # Firma bilgilerini yerel veritabanına da kaydet (best-effort)
        try:
            from backend.app.models.base import SessionLocal
            from backend.app.models.settings import SystemSetting
            db = SessionLocal()
            try:
                reg_val = {
                    "company_name": company,
                    "contact_name": contact,
                    "phone": phone,
                    "email": email,
                    "hardware_id": self._hw_id,
                }
                existing = db.query(SystemSetting).filter(SystemSetting.key == "company_registration").first()
                if existing:
                    existing.value_json = reg_val
                else:
                    db.add(SystemSetting(key="company_registration", value_json=reg_val))
                db.commit()
            finally:
                db.close()
        except Exception:
            pass

        self.trial_started_success = True
        notif = res.get("notification") or {}
        lead = res.get("lead_payload") or {}

        # Webhook ile doğrudan iletilemediyse müşteriye tek tıkla mail gönderme seçeneği sun
        if notif.get("delivered_via") == "WEBHOOK" and notif.get("success"):
            QMessageBox.information(
                self,
                "15 Günlük Deneme Başlatıldı",
                f"Hoş geldiniz {company}!\n\n"
                f"{TRIAL_DURATION_DAYS} günlük tam özellikli ücretsiz denemeniz başlatıldı "
                f"(Kalan süre: {res.get('days_remaining', TRIAL_DURATION_DAYS)} gün).\n"
                f"Kurulum bilgileriniz destek ekibimize ({VENDOR_SUPPORT_EMAIL}) iletildi."
            )
        else:
            reply = QMessageBox.question(
                self,
                "15 Günlük Deneme Başlatıldı",
                f"Hoş geldiniz {company}!\n\n"
                f"{TRIAL_DURATION_DAYS} günlük tam özellikli ücretsiz denemeniz başlatıldı.\n\n"
                f"Destek ve lisans aktivasyonunuzun hızlanması için kayıt bilgilerinizi şimdi "
                f"e-posta uygulamanız üzerinden {VENDOR_SUPPORT_EMAIL} adresine göndermek ister misiniz?",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.Yes
            )
            if reply == QMessageBox.Yes and lead.get("mailto_url"):
                QDesktopServices.openUrl(QUrl(lead["mailto_url"]))
            elif lead.get("formatted_text"):
                QApplication.clipboard().setText(lead["formatted_text"])

        self.accept()

    def _send_email_request(self, request_type: str):
        company, contact, phone, email = self._collect_contact_fields()
        payload = build_lead_contact_payload(
            company_name=company or "Belirtilmedi",
            contact_name=contact or "Belirtilmedi",
            phone=phone or "Belirtilmedi",
            email=email or "Belirtilmedi",
            request_type=request_type,
            hw_id=self._hw_id,
        )
        # Webhook tanımlıysa paralel gönder
        send_lead_notification(payload)
        QDesktopServices.openUrl(QUrl(payload["mailto_url"]))
        QApplication.clipboard().setText(payload["formatted_text"])
        QMessageBox.information(
            self,
            "E-posta Hazırlandı",
            f"E-posta uygulamanız {VENDOR_SUPPORT_EMAIL} alıcısıyla açıldı.\n"
            "E-posta uygulaması açılmazsa talep metni panonuza da kopyalandı; doğrudan yapıştırıp gönderebilirsiniz."
        )

    def _copy_request_text(self, request_type: str):
        company, contact, phone, email = self._collect_contact_fields()
        payload = build_lead_contact_payload(
            company_name=company or "Belirtilmedi",
            contact_name=contact or "Belirtilmedi",
            phone=phone or "Belirtilmedi",
            email=email or "Belirtilmedi",
            request_type=request_type,
            hw_id=self._hw_id,
        )
        QApplication.clipboard().setText(payload["formatted_text"])
        QMessageBox.information(
            self,
            "Kopyalandı",
            f"Firma, yetkili, telefon, e-posta ve Donanım Kimliği panoya kopyalandı.\n"
            f"WhatsApp veya e-posta ile {VENDOR_SUPPORT_EMAIL} adresine iletebilirsiniz."
        )

    def _copy_hwid(self):
        QApplication.clipboard().setText(self._hw_id)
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

        company_name = self.company_input.text().strip() or res.get("client_name", "Lisanslı Müşteri")
        saved = save_license(key, company_name)
        if saved:
            self.is_licensed_success = True
            tier_text = res.get("tier", "STANDART")
            QMessageBox.information(
                self, "Tam Sürüm Etkinleştirildi",
                f"Cihaz yetkilendirmesi başarıyla tamamlandı!\n"
                f"Lisans Türü: {tier_text}\n"
                f"Tüm kısıtlamalar kaldırıldı."
            )
            self.accept()
        else:
            QMessageBox.critical(self, "Hata", "Lisans dosyası kaydedilemedi. Yazma izinlerini kontrol ediniz.")
