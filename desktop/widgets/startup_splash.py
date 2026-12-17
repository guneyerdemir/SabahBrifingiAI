"""
Sabah Brifingi AI — Anında Açılan Başlangıç Sayacı & Yükleme Ekranı (Splash Screen)
Masaüstü kısayoluna tıklandığı anda (< 0.5 sn içinde) ekrana gelir; ağır Python/Qt/DB
modülleri yüklenirken canlı ilerleme çubuğu (%0-%100), aşama açıklaması ve geçen süre
sayacını (sn) gösterir.
"""

import time
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QProgressBar, QFrame, QApplication
)
from PySide6.QtCore import Qt, QTimer


class StartupSplashWidget(QWidget):
    def __init__(self, version_text: str = "v1.0.0"):
        super().__init__(None, Qt.SplashScreen | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setFixedSize(460, 235)
        self._start_time = time.perf_counter()
        self._version_text = version_text
        self._init_ui()
        self._center_on_screen()

        # Canlı geçen süre sayacı (her 100 ms güncellenir)
        self._timer = QTimer(self)
        self._timer.setInterval(100)
        self._timer.timeout.connect(self._update_elapsed)
        self._timer.start()

    def _init_ui(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(10, 10, 10, 10)

        card = QFrame()
        card.setObjectName("SplashCard")
        card.setStyleSheet("""
            QFrame#SplashCard {
                background-color: #0d1117;
                border: 2px solid #f59e0b;
                border-radius: 14px;
            }
        """)
        lay = QVBoxLayout(card)
        lay.setContentsMargins(24, 22, 24, 20)
        lay.setSpacing(10)

        # Üst Başlık & Sürüm Rozeti
        top_row = QHBoxLayout()
        title_box = QVBoxLayout()
        title_box.setSpacing(2)

        title_lbl = QLabel("⚡ Sabah Brifingi AI")
        title_lbl.setStyleSheet("font-size: 20px; font-weight: 900; color: #ffffff;")

        sub_lbl = QLabel("Yerel & Güvenli Yönetici Karar Destek Sistemi")
        sub_lbl.setStyleSheet("font-size: 11.5px; color: #94a3b8; font-weight: 600;")

        title_box.addWidget(title_lbl)
        title_box.addWidget(sub_lbl)

        ver_badge = QLabel(self._version_text)
        ver_badge.setStyleSheet(
            "background-color: #1e293b; color: #38bdf8; border: 1px solid #334155; "
            "border-radius: 6px; padding: 3px 9px; font-size: 10.5px; font-weight: 800;"
        )

        top_row.addLayout(title_box)
        top_row.addStretch()
        top_row.addWidget(ver_badge, alignment=Qt.AlignTop)
        lay.addLayout(top_row)

        lay.addSpacing(6)

        # Aşama Metni + Yüzde + Canlı Süre Sayacı
        status_row = QHBoxLayout()
        self.status_lbl = QLabel("Uygulama başlatılıyor...")
        self.status_lbl.setStyleSheet("font-size: 12px; color: #e2e8f0; font-weight: 600;")

        self.pct_lbl = QLabel("%5")
        self.pct_lbl.setStyleSheet("font-size: 13px; color: #fbbf24; font-weight: 900;")

        status_row.addWidget(self.status_lbl, 1)
        status_row.addWidget(self.pct_lbl)
        lay.addLayout(status_row)

        # İlerleme Çubuğu
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(5)
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(10)
        self.progress.setStyleSheet("""
            QProgressBar {
                background-color: #1e293b;
                border: none;
                border-radius: 5px;
            }
            QProgressBar::chunk {
                background: qlineargradient(
                    x1:0, y1:0, x2:1, y2:0,
                    stop:0 #f59e0b, stop:1 #38bdf8
                );
                border-radius: 5px;
            }
        """)
        lay.addWidget(self.progress)

        # Alt Bilgi + Canlı Sayaç (Geçen Süre)
        footer_row = QHBoxLayout()
        sec_lbl = QLabel("🔒 %100 Yerel Çalışma • Verileriniz Cihazınızda")
        sec_lbl.setStyleSheet("font-size: 10.5px; color: #64748b;")

        self.elapsed_lbl = QLabel("⏱️ 0,0 sn")
        self.elapsed_lbl.setStyleSheet(
            "font-size: 11px; color: #38bdf8; font-weight: 700; font-family: 'Consolas', monospace;"
        )

        footer_row.addWidget(sec_lbl)
        footer_row.addStretch()
        footer_row.addWidget(self.elapsed_lbl)
        lay.addLayout(footer_row)

        outer.addWidget(card)

    def _center_on_screen(self):
        screen = QApplication.primaryScreen()
        if screen is not None:
            geo = screen.availableGeometry()
            x = geo.x() + (geo.width() - self.width()) // 2
            y = geo.y() + (geo.height() - self.height()) // 2
            self.move(x, y)

    def _update_elapsed(self):
        elapsed = time.perf_counter() - self._start_time
        self.elapsed_lbl.setText(f"⏱️ {elapsed:.1f} sn".replace(".", ","))

    def set_progress(self, value: int, message: str):
        """İlerleme yüzdesini, aşama açıklamasını ve canlı sayacı anında ekrana yansıtır."""
        clamped = max(0, min(100, int(value)))
        self.progress.setValue(clamped)
        self.pct_lbl.setText(f"%{clamped}")
        self.status_lbl.setText(message)
        self._update_elapsed()
        app = QApplication.instance()
        if app is not None:
            app.processEvents()

    def finish_and_close(self):
        """Sayacı durdurur ve açılış penceresini temizce kapatır."""
        if self._timer.isActive():
            self._timer.stop()
        self.hide()
        self.close()
        app = QApplication.instance()
        if app is not None:
            app.processEvents()
