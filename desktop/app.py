"""
Sabah Brifingi AI — Masaüstü Uygulaması Başlatıcı
PySide6 (Qt6 for Python) ile çalışan %100 yerel yönetici asistanı.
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

from desktop.main_window import MainWindow

def main():
    # Yüksek DPI ekranlar için ölçeklendirme
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )

    app = QApplication(sys.argv)
    app.setApplicationName("Sabah Brifingi AI")
    app.setOrganizationName("SabahBrifingiAI")

    # Windows sistem fontlarını ve emoji desteğini yükle
    from PySide6.QtGui import QFontDatabase
    for f in ["segoeui.ttf", "segoeuib.ttf", "seguiemj.ttf", "arial.ttf"]:
        p = Path(r"C:\Windows\Fonts") / f
        if p.exists():
            QFontDatabase.addApplicationFont(str(p))

    # Varsayılan modern sistem yazı tipi
    font = QFont("Segoe UI", 10)
    font.setStyleHint(QFont.SansSerif)
    app.setFont(font)

    # Veritabanı tablolarının mevcut olduğundan emin ol
    try:
        from backend.app.models.base import Base, engine, ensure_branch_metadata_columns
        import backend.app.models
        Base.metadata.create_all(bind=engine)
        ensure_branch_metadata_columns(engine)
    except Exception as e:
        print(f"Veritabani ilklendirme uyarisi: {e}")

    # 15 günlük deneme / donanım bazlı lisans erişim kontrolü
    from backend.app.core.licensing import get_effective_access_state
    access_state = get_effective_access_state()
    if access_state.get("mode") == "REGISTRATION_REQUIRED":
        from desktop.dialogs.license_dialog import LicenseDialog
        lic_dlg = LicenseDialog(initial_tab="trial")
        if lic_dlg.exec() != LicenseDialog.Accepted:
            # Kullanıcı deneme kaydını veya lisans aktivasyonunu tamamlamadı
            sys.exit(0)

    window = MainWindow()
    window.show()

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
