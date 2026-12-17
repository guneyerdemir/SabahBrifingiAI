"""
Sabah Brifingi AI — Masaüstü Uygulaması Başlatıcı
PySide6 (Qt6 for Python) ile çalışan %100 yerel yönetici asistanı.
Tıklama anında (<0.5 sn) canlı açılış sayacı ve ilerleme ekranı (StartupSplashWidget)
gösterir; ağır veritabanı, analitik ve grafik modüllerini aşamalı yükler.
"""

import sys
import os
from pathlib import Path

# Proje kök dizinini sys.path'e ekle
ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont


def main():
    # Yüksek DPI ekranlar için ölçeklendirme
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )

    app = QApplication(sys.argv)
    app.setApplicationName("Sabah Brifingi AI")
    app.setOrganizationName("SabahBrifingiAI")

    # 1. ANINDA AÇILIŞ SAYACI & İLERLEME EKRANI (Ağır importlardan ÖNCE gösterilir)
    from desktop.widgets.startup_splash import StartupSplashWidget
    splash = StartupSplashWidget(version_text="v1.0.0")
    splash.show()
    splash.set_progress(10, "Arayüz bileşenleri ve yazı tipleri hazırlanıyor...")

    # Windows sistem fontlarını ve emoji desteğini yükle
    from PySide6.QtGui import QFontDatabase
    for f in ["segoeui.ttf", "segoeuib.ttf", "seguiemj.ttf", "arial.ttf"]:
        p = Path(r"C:\Windows\Fonts") / f
        if p.exists():
            QFontDatabase.addApplicationFont(str(p))

    font = QFont("Segoe UI", 10)
    font.setStyleHint(QFont.SansSerif)
    app.setFont(font)

    # 2. Veritabanı ve Şema Hazırlığı
    splash.set_progress(28, "Yerel veritabanı ve güvenlik katmanı başlatılıyor...")
    try:
        from backend.app.models.base import Base, engine, ensure_branch_metadata_columns
        import backend.app.models  # noqa: F401
        Base.metadata.create_all(bind=engine)
        ensure_branch_metadata_columns(engine)
    except Exception as e:
        print(f"Veritabani ilklendirme uyarisi: {e}")

    # 3. Veri & Analitik Servisi
    splash.set_progress(52, "Veri analitik ve raporlama motoru yükleniyor...")
    import desktop.data_service  # noqa: F401

    # 4. 15 Günlük Deneme / Lisans Kontrolü
    splash.set_progress(68, "Lisans ve 15 günlük deneme durumu kontrol ediliyor...")
    from backend.app.core.licensing import get_effective_access_state
    access_state = get_effective_access_state()
    if access_state.get("mode") == "REGISTRATION_REQUIRED":
        splash.hide()
        from desktop.dialogs.license_dialog import LicenseDialog
        lic_dlg = LicenseDialog(initial_tab="trial")
        if lic_dlg.exec() != LicenseDialog.Accepted:
            splash.finish_and_close()
            sys.exit(0)
        splash.show()

    # 5. Ana Pencere ve Grafik Bileşenleri
    splash.set_progress(82, "Yönetici kokpiti ve grafik modülleri yükleniyor...")
    from desktop.main_window import MainWindow

    window = MainWindow(startup_splash=splash)
    splash.set_progress(100, "Hazır! Uygulama açılıyor...")
    window.show()
    splash.finish_and_close()

    # Deneme süresi dolduysa açılışta net uyarı göster (mevcut veriler salt okunur açık kalır)
    current_state = get_effective_access_state()
    if current_state.get("mode") == "TRIAL_EXPIRED":
        from PySide6.QtWidgets import QMessageBox
        QMessageBox.warning(
            window,
            "15 Günlük Deneme Süresi Doldu",
            current_state.get("warning_message") or "15 günlük deneme süreniz dolmuştur."
        )

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
