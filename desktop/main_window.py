"""
Sabah Brifingi AI — Ana Masaüstü Penceresi (PySide6)
Sol menü, üst kontrol çubuğu ve çoklu sekme/sayfa yapısı.
"""

import os
from datetime import date
from PySide6.QtWidgets import (
    QMainWindow, QWidget, QHBoxLayout, QVBoxLayout,
    QStackedWidget, QMessageBox
)
from PySide6.QtCore import Qt

from desktop.theme import MAIN_STYLESHEET
from desktop.data_service import DataService
from desktop.widgets.sidebar import SidebarWidget
from desktop.widgets.header import HeaderWidget
from desktop.views.dashboard_view import DashboardView
from desktop.views.daily_trend_view import DailyTrendView
from desktop.views.stock_curve_view import StockCurveView
from desktop.views.orders_view import OrdersView
from desktop.views.briefing_view import BriefingView
from desktop.dialogs.upload_dialog import UploadDialog
from desktop.dialogs.settings_dialog import SettingsDialog
from desktop.dialogs.retail_manual_sales_dialog import RetailManualSalesDialog
from desktop.dialogs.retail_spoilage_dialog import RetailSpoilageDialog
from desktop.dialogs.retail_prep_dialog import RetailPrepDialog

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Sabah Brifingi AI — Üretim Yönetici Asistanı")
        self.resize(1340, 840)
        self.setMinimumSize(1100, 700)

        # Temayı uygula
        self.setStyleSheet(MAIN_STYLESHEET)

        # En son tarihi tespit et
        if DataService.get_retail_tenant_id():
            self.current_date = DataService.get_retail_latest_date()
            self.setWindowTitle("Sabah Brifingi AI — Retail Edition (Çok Şubeli Şarküteri Yönetimi)")
        else:
            self.current_date = DataService.get_latest_date()

        self._init_ui()

    def _init_ui(self):
        central_widget = QWidget()
        self.setCentralWidget(central_widget)

        root_layout = QHBoxLayout(central_widget)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # 1. Sol Sidebar
        self.sidebar = SidebarWidget()
        self.sidebar.page_changed.connect(self._on_page_changed)
        root_layout.addWidget(self.sidebar)

        # 2. Sağ İçerik Alanı (Header + QStackedWidget)
        content_area = QWidget()
        content_layout = QVBoxLayout(content_area)
        content_layout.setContentsMargins(14, 10, 14, 14)
        content_layout.setSpacing(8)

        # Üst Header
        self.header = HeaderWidget(self.current_date)
        self.header.date_changed.connect(self._on_date_changed)
        self.header.upload_clicked.connect(self._open_upload_dialog)
        self.header.pdf_clicked.connect(self._open_pdf)
        self.header.ai_clicked.connect(self._run_ai_analysis)
        self.header.search_changed.connect(self._on_search)
        content_layout.addWidget(self.header)

        # Sayfa Yığını (QStackedWidget)
        self.stack = QStackedWidget()

        # Sayfa 0: Dashboard (Kullanıcı referans görselindeki tüm kartlar)
        self.dashboard_view = DashboardView(self.current_date)
        self.stack.addWidget(self.dashboard_view)

        # Sayfa 1: Gün Gün Gerçekleşen Hedef Grafiği
        self.trend_view = DailyTrendView(self.current_date)
        self.stack.addWidget(self.trend_view)

        # Sayfa 2: Ürün - Hammadde Stok Durum Eğrisi
        self.stock_view = StockCurveView(self.current_date)
        self.stack.addWidget(self.stock_view)

        # Sayfa 3: Sipariş Takip Ekranı
        self.orders_view = OrdersView()
        self.stack.addWidget(self.orders_view)

        # Sayfa 4: Sabah Brifingi (A4 & PDF)
        self.briefing_view = BriefingView(self.current_date)
        self.stack.addWidget(self.briefing_view)

        content_layout.addWidget(self.stack)
        root_layout.addWidget(content_area)

    def _on_page_changed(self, index: int):
        if index == 5: # Ayarlar butonu
            dlg = SettingsDialog(self)
            dlg.exec()
            self.sidebar._set_active(self.stack.currentIndex())
        elif index == 6: # Manuel Kasa / Satış
            dlg = RetailManualSalesDialog(self)
            dlg.sales_saved.connect(lambda: self.briefing_view.refresh_data(self.current_date))
            dlg.exec()
            self.sidebar._set_active(self.stack.currentIndex())
        elif index == 7: # Fire & Zayiat
            dlg = RetailSpoilageDialog(self)
            dlg.spoilage_saved.connect(lambda: self.briefing_view.refresh_data(self.current_date))
            dlg.exec()
            self.sidebar._set_active(self.stack.currentIndex())
        elif index == 8: # Kesim & Reçete Dönüşümü
            dlg = RetailPrepDialog(self)
            dlg.prep_saved.connect(lambda: self.briefing_view.refresh_data(self.current_date))
            dlg.exec()
            self.sidebar._set_active(self.stack.currentIndex())
        else:
            self.stack.setCurrentIndex(index)

    def _on_date_changed(self, new_date: date):
        self.current_date = new_date
        self.dashboard_view.refresh_data(new_date)
        self.trend_view.refresh_data(new_date)
        self.stock_view.refresh_data(new_date)
        self.briefing_view.refresh_data(new_date)

    def _open_upload_dialog(self):
        dlg = UploadDialog(self)
        dlg.upload_success.connect(self._on_upload_success)
        dlg.exec()

    def _on_upload_success(self):
        self.current_date = DataService.get_latest_date()
        self._on_date_changed(self.current_date)
        self.orders_view.load_orders()

    def _open_pdf(self):
        try:
            pdf_path = DataService.export_pdf(self.current_date)
            os.startfile(pdf_path)
        except Exception as e:
            QMessageBox.critical(self, "PDF Hatası", f"PDF üretilirken hata oluştu: {str(e)}")

    def _run_ai_analysis(self):
        self.stack.setCurrentIndex(4) # Sabah brifingi sekmesine geç
        self.sidebar._set_active(4)
        QMessageBox.information(
            self, "Yapay Zekâ Analizi",
            f"{self.current_date} tarihli üretim için yapay zekâ değerlendirmesi güncellendi!"
        )

    def _on_search(self, query: str):
        # Arama yapıldığında sipariş ekranına geç ve filtrele
        if query.strip():
            self.stack.setCurrentIndex(3)
            self.sidebar._set_active(3)
            self.orders_view._on_search(query)
