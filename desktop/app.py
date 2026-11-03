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
        from backend.app.models.base import Base, engine
        import backend.app.models
        Base.metadata.create_all(bind=engine)
    except Exception as e:
        print(f"Veritabani ilklendirme uyarisi: {e}")

    # Donanım bazlı cihaz yetkilendirme kontrolü
    from backend.app.core.licensing import check_current_license
    lic_status = check_current_license()
    if not lic_status.get("is_licensed"):
        from desktop.dialogs.license_dialog import LicenseDialog
        lic_dlg = LicenseDialog()
        if lic_dlg.exec() != LicenseDialog.Accepted:
            # Kullanıcı yetkilendirmeyi tamamlamadı, çıkış yap
            sys.exit(0)

    window = MainWindow()
    window.show()

    sys.exit(app.exec())

if __name__ == "__main__":
    main()
