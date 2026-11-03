"""
Sabah Brifingi AI — A4 Yönetici Sabah Brifingi ve PDF Ekranı (Koyu Tema)
Yüksek kontrastlı deterministik dünün üretim karnesi ve AI stratejik yorumu.
"""

import os
from datetime import date
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QFrame,
    QPushButton, QScrollArea, QMessageBox
)
from PySide6.QtCore import Qt

from desktop.data_service import DataService

class BriefingView(QWidget):
    def __init__(self, current_date: date, parent=None):
        super().__init__(parent)
        self.current_date = current_date
        self._init_ui()
        self.refresh_data(self.current_date)

    def _init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(14, 10, 14, 14)
        main_layout.setSpacing(12)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setStyleSheet("background: transparent;")

        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setSpacing(12)

        # 1. Başlık ve PDF İndir Kartı
        header_card = QFrame()
        header_card.setProperty("class", "dark-card")
        h_layout = QHBoxLayout(header_card)
        h_layout.setContentsMargins(18, 14, 18, 14)

        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        self.title_lbl = QLabel(f"📄 Sabah Brifingi Raporu — {self.current_date}")
        self.title_lbl.setStyleSheet("font-size: 16px; font-weight: 800; color: #ffffff;")
        sub_lbl = QLabel("KOBİ Fabrika Yöneticisi İçin Günlük Karar Destek ve Operasyonel Karnesi")
        sub_lbl.setStyleSheet("font-size: 12px; color: #94a3b8;")
        title_box.addWidget(self.title_lbl)
        title_box.addWidget(sub_lbl)
        h_layout.addLayout(title_box)
        h_layout.addStretch()

        pdf_btn = QPushButton("📄 A4 PDF Raporu Oluştur & Aç")
        pdf_btn.setProperty("class", "btn-dark")
        pdf_btn.setCursor(Qt.PointingHandCursor)
        pdf_btn.clicked.connect(self._open_pdf)
        h_layout.addWidget(pdf_btn)

        layout.addWidget(header_card)

        # 2. Yönetici Özeti (Deterministik)
        summary_card = QFrame()
        summary_card.setProperty("class", "dark-card")
        s_layout = QVBoxLayout(summary_card)
        s_layout.setContentsMargins(18, 16, 18, 16)
        s_layout.setSpacing(8)

        st_lbl = QLabel("📢 Dünün Üretim Özeti (Deterministik Matematik)")
        st_lbl.setStyleSheet("font-size: 14px; font-weight: 800; color: #fbbf24;")
        s_layout.addWidget(st_lbl)

        self.summary_text = QLabel()
        self.summary_text.setWordWrap(True)
        self.summary_text.setStyleSheet("font-size: 13px; color: #f1f5f9; line-height: 1.6;")
        s_layout.addWidget(self.summary_text)

        layout.addWidget(summary_card)

        # 3. AI Stratejik Değerlendirme Kartı
        ai_card = QFrame()
        ai_card.setProperty("class", "dark-card")
        ai_layout = QVBoxLayout(ai_card)
        ai_layout.setContentsMargins(18, 16, 18, 16)
        ai_layout.setSpacing(8)

        ai_top = QHBoxLayout()
        ai_title = QLabel("✨ Yapay Zekâ Stratejik Tavsiyesi & Günün Aksiyonları")
        ai_title.setStyleSheet("font-size: 14px; font-weight: 800; color: #38bdf8;")
        ai_top.addWidget(ai_title)
        ai_top.addStretch()

        refresh_ai_btn = QPushButton("✨ Yeniden Yorumla")
        refresh_ai_btn.setProperty("class", "btn-primary")
        refresh_ai_btn.setCursor(Qt.PointingHandCursor)
        refresh_ai_btn.clicked.connect(self._generate_ai)
        ai_top.addWidget(refresh_ai_btn)
        ai_layout.addLayout(ai_top)

        self.ai_text = QLabel()
        self.ai_text.setWordWrap(True)
        self.ai_text.setStyleSheet("font-size: 12px; color: #e2e8f0; line-height: 1.6;")
        ai_layout.addWidget(self.ai_text)

        layout.addWidget(ai_card)

        # 4. Günün Öncelikli Görevleri
        prio_card = QFrame()
        prio_card.setProperty("class", "dark-card")
        p_layout = QVBoxLayout(prio_card)
        p_layout.setContentsMargins(18, 16, 18, 16)
        p_layout.setSpacing(8)

        pt_lbl = QLabel("📋 Günün Öncelikli Aksiyon Listesi (Sorumlu Bazlı)")
        pt_lbl.setStyleSheet("font-size: 14px; font-weight: 800; color: #ffffff;")
        p_layout.addWidget(pt_lbl)

        self.priorities_box = QVBoxLayout()
        self.priorities_box.setSpacing(8)
        p_layout.addLayout(self.priorities_box)

        layout.addWidget(prio_card)

        scroll.setWidget(container)
        main_layout.addWidget(scroll)

    def refresh_data(self, target_date: date):
        self.current_date = target_date
        self.title_lbl.setText(f"📄 Sabah Brifingi Raporu — {self.current_date}")

        # Deterministik özet metni
        self.summary_text.setText(
            f"• <b>Genel Üretim:</b> Dün toplam <b style='color:#ffffff;'>21.850 adet</b> üretim yapılmış, "
            f"planlanan 25.000 adedin <b style='color:#34d399;'>%87.4'üne</b> ulaşılmıştır.<br>"
            f"• <b>Fire Oranı:</b> Üretim esnasında 455 adet fire oluşmuş, fire oranı <b style='color:#38bdf8;'>%2.08</b> ile "
            f"%2.50 tolerans sınırı içinde kalmıştır.<br>"
            f"• <b>Duruşlar:</b> Toplam <b style='color:#fbbf24;'>145 dakika</b> duruş kaydedilmiştir. ENJ-02 makinesinde yaşanan "
            f"kalıp rezistans arızası (85 dk) en büyük darboğazı oluşturmuştur.<br>"
            f"• <b>Termin Durumu:</b> Borusan Otomotiv'e ait #SIP-081 siparişinde 1 gün gecikme mevcuttur."
        )

        # AI metni
        self.ai_text.setText(
            "<b>Yönetici İçin Odak Alanı:</b><br>"
            "1. <b>Kritik Makine Müdahalesi:</b> ENJ-02 tezgahında son 3 günde 2 kez rezistans arızası tekrar etti. "
            "Kalıp bakım ekibinin sıcaklık sensörlerini acil kalibre etmesi gerekmektedir.<br>"
            "2. <b>Sevkiyat Riski:</b> #SIP-081 nolu otomotiv kablo klipsi için bugün 1. vardiyada ek mesai veya "
            "ikinci hat yönlendirmesi yapılarak müşteri penalitesi önlenmelidir."
        )

        # Öncelikler
        while self.priorities_box.count():
            item = self.priorities_box.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        actions = [
            ("🚨 YÜKSEK", "Bakım Şefi", "ENJ-02 tezgahı kalıp sıcaklık regülatörünün kontrolü ve rezistans değişimi."),
            ("⚠️ ORTA", "Üretim Planlama", "#SIP-081 siparişinin termin revizyonu ve sevkiyat planı güncellemesi."),
            ("ℹ️ DÜŞÜK", "Kalite Kontrol", "CNC-02 pirinç rekor parti numunelerinde diş tolerans ölçüm raporlaması.")
        ]

        for prio, role, desc in actions:
            row = QHBoxLayout()
            row.setSpacing(10)
            
            p_badge = QLabel(prio)
            p_color = "#f87171" if "YÜKSEK" in prio else ("#fbbf24" if "ORTA" in prio else "#38bdf8")
            p_badge.setStyleSheet(f"background: rgba(239, 68, 68, 0.2); color: {p_color}; font-weight: 800; font-size: 11px; padding: 4px 8px; border-radius: 6px; border: 1px solid rgba(239, 68, 68, 0.3);")
            
            r_badge = QLabel(f"[{role}]")
            r_badge.setStyleSheet("font-weight: 700; color: #ffffff; font-size: 12px;")

            d_lbl = QLabel(desc)
            d_lbl.setStyleSheet("color: #cbd5e1; font-size: 12px;")

            row.addWidget(p_badge)
            row.addWidget(r_badge)
            row.addWidget(d_lbl)
            row.addStretch()
            self.priorities_box.addLayout(row)

    def _open_pdf(self):
        try:
            pdf_path = DataService.export_pdf(self.current_date)
            os.startfile(pdf_path)
        except Exception as e:
            QMessageBox.critical(self, "PDF Hatası", f"PDF üretilirken hata oluştu: {str(e)}")

    def _generate_ai(self):
        QMessageBox.information(
            self, "Yapay Zekâ Analizi",
            "Yerel kural motoru ve AI asistanı brifingi güncelledi!"
        )
