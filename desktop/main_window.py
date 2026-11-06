"""
Sabah Brifingi AI — Ana Masaüstü Penceresi (PySide6)
Sektörel modül desteği (Üretim vs Şarküteri), dinamik şirket kimliği,
modüle özel dashboard ve sabah brifingi yönetimi.
"""

import os
from datetime import date
from typing import Optional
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
from desktop.views.retail_dashboard_view import RetailDashboardView
from desktop.views.daily_trend_view import DailyTrendView
from desktop.views.stock_curve_view import StockCurveView
from desktop.views.orders_view import OrdersView
from desktop.views.briefing_view import BriefingView
from desktop.dialogs.upload_dialog import UploadDialog
from desktop.dialogs.settings_dialog import SettingsDialog
from desktop.dialogs.module_select_dialog import ModuleSelectDialog
from desktop.dialogs.retail_spoilage_dialog import RetailSpoilageDialog
from desktop.dialogs.retail_prep_dialog import RetailPrepDialog


class MainWindow(QMainWindow):
    def __init__(self, initial_module: Optional[str] = None):
        super().__init__()
        self.resize(1340, 840)
        self.setMinimumSize(1100, 700)
        self.setStyleSheet(MAIN_STYLESHEET)

        # 1. Başlangıçta Modül Belirleme (Kullanıcıya sor veya verilen modu kullan)
        if initial_module:
            self.active_module = initial_module
        else:
            dlg = ModuleSelectDialog(current_module=DataService.get_active_module(), parent=None)
            if dlg.exec() == ModuleSelectDialog.Accepted:
                self.active_module = dlg.selected_module
            else:
                self.active_module = DataService.get_active_module()

        DataService.set_active_module(self.active_module)

        # 2. Tarihi Tespit Et
        if self.active_module == "RETAIL":
            self.current_date = DataService.get_retail_latest_date()
        else:
            self.current_date = DataService.get_latest_date()

        self._init_ui()
        self._apply_active_module(self.active_module)

    def _init_ui(self):
        central_widget = QWidget()
        self.setCentralWidget(central_widget)

        root_layout = QHBoxLayout(central_widget)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # 1. Sol Sidebar
        self.sidebar = SidebarWidget(initial_module=self.active_module)
        self.sidebar.page_changed.connect(self._on_page_changed)
        root_layout.addWidget(self.sidebar)

        # 2. Sağ İçerik Alanı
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
        self.header.module_switch_clicked.connect(self._open_module_selector)
        content_layout.addWidget(self.header)

        # Sayfa Yığını (QStackedWidget)
        self.stack = QStackedWidget()

        # Sayfa 0: Dashboard Slotu (Modüle göre Manufacturing veya Retail)
        self.mfg_dashboard_view = DashboardView(self.current_date)
        self.retail_dashboard_view = RetailDashboardView(self.current_date)

        self.dashboard_stack = QStackedWidget()
        self.dashboard_stack.addWidget(self.mfg_dashboard_view)     # 0: MFG
        self.dashboard_stack.addWidget(self.retail_dashboard_view)  # 1: RETAIL
        self.stack.addWidget(self.dashboard_stack)                 # Index 0

        # Sayfa 1: Gün Gün Gerçekleşen Hedef Grafiği
        self.trend_view = DailyTrendView(self.current_date)
        self.stack.addWidget(self.trend_view)                      # Index 1

        # Sayfa 2: Ürün - Hammadde Stok Durum Eğrisi
        self.stock_view = StockCurveView(self.current_date)
        self.stack.addWidget(self.stock_view)                      # Index 2

        # Sayfa 3: Sipariş Takip Ekranı
        self.orders_view = OrdersView()
        self.stack.addWidget(self.orders_view)                     # Index 3

        # Sayfa 4: Sabah Brifingi (A4 & PDF)
        self.briefing_view = BriefingView(self.current_date)
        self.stack.addWidget(self.briefing_view)                   # Index 4

        content_layout.addWidget(self.stack)
        root_layout.addWidget(content_area)

    def _apply_active_module(self, module_name: str):
        """Aktif modülü ayarlar, tüm başlıkları, dashboard'u ve verileri senkronize eder."""
        self.active_module = module_name
        DataService.set_active_module(module_name)

        info = DataService.get_company_info()

        # Tarihi modüle göre ayarla
        if module_name == "RETAIL":
            self.current_date = DataService.get_retail_latest_date()
            self.dashboard_stack.setCurrentIndex(1) # Retail Dashboard
        else:
            self.current_date = DataService.get_latest_date()
            self.dashboard_stack.setCurrentIndex(0) # Manufacturing Dashboard

        # Başlık ve Header güncellemesi
        self.setWindowTitle(f"Sabah Brifingi AI — {info.get('module_title', '')}")
        self.header.update_header_info(info, self.current_date)
        self.sidebar.rebuild_menu(module_name)

        # Aktif görünümleri tazele
        self._refresh_all_views()

    def _open_module_selector(self):
        """Header'daki butona basıldığında modül değiştirme penceresini açar."""
        dlg = ModuleSelectDialog(current_module=self.active_module, parent=self)
        if dlg.exec() == ModuleSelectDialog.Accepted:
            if dlg.selected_module != self.active_module:
                self._apply_active_module(dlg.selected_module)

    def _refresh_all_views(self):
        """Tüm sayfalara güncel tarihi ve veri setini iletir."""
        if self.active_module == "RETAIL":
            self.retail_dashboard_view.refresh_data(self.current_date)
        else:
            self.mfg_dashboard_view.refresh_data(self.current_date)
            self.trend_view.refresh_data(self.current_date)
            self.stock_view.refresh_data(self.current_date)

        self.briefing_view.refresh_data(self.current_date)

    def _on_page_changed(self, index: int):
        if index == 5: # Ayarlar butonu
            dlg = SettingsDialog(self)
            dlg.exec()
            self.sidebar._set_active_by_page_index(self.stack.currentIndex())
        elif index == 9: # ERP / Excel İçe Aktar
            self._open_upload_dialog()
            self.sidebar._set_active_by_page_index(self.stack.currentIndex())
        elif index == 7: # Fire & Zayiat
            dlg = RetailSpoilageDialog(self)
            dlg.spoilage_saved.connect(lambda: self.briefing_view.refresh_data(self.current_date))
            dlg.exec()
            self.sidebar._set_active_by_page_index(self.stack.currentIndex())
        elif index == 8: # Kesim & Reçete Dönüşümü
            dlg = RetailPrepDialog(self)
            dlg.prep_saved.connect(lambda: self.briefing_view.refresh_data(self.current_date))
            dlg.exec()
            self.sidebar._set_active_by_page_index(self.stack.currentIndex())
        else:
            self.stack.setCurrentIndex(index)

    def _on_date_changed(self, new_date: date):
        self.current_date = new_date
        self._refresh_all_views()

    def _open_upload_dialog(self):
        dlg = UploadDialog(self)
        dlg.upload_success.connect(self._on_upload_success)
        dlg.exec()

    def _on_upload_success(self):
        if self.active_module == "RETAIL":
            self.current_date = DataService.get_retail_latest_date()
        else:
            self.current_date = DataService.get_latest_date()
        self.header.update_header_info(DataService.get_company_info(), self.current_date)
        self._refresh_all_views()
        self.orders_view.load_orders()

    def _open_pdf(self):
        try:
            if self.active_module == "RETAIL":
                pdf_path = DataService.export_retail_pdf(self.current_date)
            else:
                pdf_path = DataService.export_pdf(self.current_date)
            os.startfile(pdf_path)
        except Exception as e:
            QMessageBox.critical(self, "PDF Hatası", f"PDF üretilirken hata oluştu: {str(e)}")

    def _run_ai_analysis(self):
        self.stack.setCurrentIndex(4) # Sabah brifingi sekmesine geç
        self.sidebar._set_active_by_page_index(4)
        mod_name = "şarküteri" if self.active_module == "RETAIL" else "üretim"
        QMessageBox.information(
            self, "Yapay Zekâ Analizi",
            f"{self.current_date} tarihli {mod_name} verileri için yapay zekâ değerlendirmesi güncellendi!"
        )

    def _on_search(self, query: str):
        if query.strip():
            self.stack.setCurrentIndex(3)
            self.sidebar._set_active_by_page_index(3)
            self.orders_view._on_search(query)
