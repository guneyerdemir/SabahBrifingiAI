"""
Sabah Brifingi AI — Ana Masaüstü Penceresi (PySide6)
Sektörel modül desteği (Üretim vs Şarküteri), dinamik şirket kimliği,
modüle tam izole dashboard ve alt ekranlar, otomatik klasör dinleme ve rapor senkronizasyonu.
"""

import os
from datetime import date, datetime
from typing import Optional
from PySide6.QtWidgets import (
    QMainWindow, QWidget, QHBoxLayout, QVBoxLayout,
    QStackedWidget, QMessageBox, QFrame, QLabel, QPushButton
)
from PySide6.QtCore import Qt, QTimer

from desktop.theme import MAIN_STYLESHEET
from desktop.data_service import DataService
from desktop.widgets.sidebar import SidebarWidget
from desktop.widgets.header import HeaderWidget

# Üretim Modülü Görünümleri
from desktop.views.dashboard_view import DashboardView
from desktop.views.daily_trend_view import DailyTrendView
from desktop.views.stock_curve_view import StockCurveView
from desktop.views.orders_view import OrdersView
from desktop.views.briefing_view import BriefingView

# Şarküteri / Perakende Modülü Görünümleri
from desktop.views.retail_dashboard_view import RetailDashboardView
from desktop.views.retail_branch_performance_view import RetailBranchPerformanceView
from desktop.views.retail_expiry_radar_view import RetailExpiryRadarView
from desktop.views.retail_briefing_view import RetailBriefingView

# Diyaloglar ve Servisler
from desktop.dialogs.upload_dialog import UploadDialog
from desktop.dialogs.settings_dialog import SettingsDialog
from desktop.dialogs.module_select_dialog import ModuleSelectDialog
from backend.app.services.folder_watcher_service import FolderWatcherService


class MainWindow(QMainWindow):
    def __init__(self, initial_module: Optional[str] = None, skip_branch_onboarding: bool = False, startup_splash=None):
        super().__init__()
        self._skip_branch_onboarding = skip_branch_onboarding
        self._startup_splash = startup_splash
        self.resize(1340, 840)
        self.setMinimumSize(1100, 700)
        self.setStyleSheet(MAIN_STYLESHEET)

        # 1. Başlangıçta Modül Belirleme (Kullanıcıya sor veya verilen modu kullan)
        if initial_module:
            self.active_module = initial_module
        else:
            if self._startup_splash is not None:
                self._startup_splash.hide()
            dlg = ModuleSelectDialog(current_module=DataService.get_active_module(), parent=None)
            if dlg.exec() == ModuleSelectDialog.Accepted:
                self.active_module = dlg.selected_module
            else:
                self.active_module = DataService.get_active_module()

        DataService.set_active_module(self.active_module)

        # 2. Tarihi Tespit Et
        if self.active_module == "RETAIL":
            if not self._skip_branch_onboarding and not DataService.is_retail_branch_onboarding_done():
                if self._startup_splash is not None:
                    self._startup_splash.hide()
                from desktop.dialogs.branch_setup_dialog import BranchSetupDialog
                b_dlg = BranchSetupDialog(parent=None, is_onboarding=True)
                b_dlg.exec()
            self.current_date = DataService.get_retail_latest_date()
        else:
            self.current_date = DataService.get_latest_date()

        if self._startup_splash is not None:
            self._startup_splash.show()
            self._startup_splash.set_progress(92, "Yönetici kokpiti ve grafikler hazırlanıyor...")

        self._init_ui()
        self._refresh_access_state()
        self._apply_active_module(self.active_module)
        self._init_folder_watcher_timer()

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

        # Deneme / Lisans Durum Bandı (Tam lisanslı modda gizlidir)
        self.trial_banner = QFrame()
        tb_layout = QHBoxLayout(self.trial_banner)
        tb_layout.setContentsMargins(12, 6, 12, 6)
        tb_layout.setSpacing(10)
        self.trial_banner_lbl = QLabel("")
        self.trial_banner_lbl.setWordWrap(True)
        self.trial_activate_btn = QPushButton("🔓 Tam Sürümü Etkinleştir")
        self.trial_activate_btn.setCursor(Qt.PointingHandCursor)
        self.trial_activate_btn.clicked.connect(self._open_license_activation_dialog)
        tb_layout.addWidget(self.trial_banner_lbl, 1)
        tb_layout.addWidget(self.trial_activate_btn)
        self.trial_banner.setVisible(False)
        content_layout.addWidget(self.trial_banner)

        # Sayfa Yığını (QStackedWidget)
        self.stack = QStackedWidget()

        # ---------------------------------------------------------------------
        # Sayfa 0: Dashboard Slotu (Modüle göre Manufacturing veya Retail)
        # ---------------------------------------------------------------------
        self.mfg_dashboard_view = DashboardView(self.current_date)
        self.retail_dashboard_view = RetailDashboardView(self.current_date)

        self.dashboard_stack = QStackedWidget()
        self.dashboard_stack.addWidget(self.mfg_dashboard_view)     # 0: MFG
        self.dashboard_stack.addWidget(self.retail_dashboard_view)  # 1: RETAIL
        self.stack.addWidget(self.dashboard_stack)                 # Index 0

        # ---------------------------------------------------------------------
        # Sayfa 1: Üretim Hedef Grafiği VS Şarküteri Şube Performansları
        # ---------------------------------------------------------------------
        self.trend_view = DailyTrendView(self.current_date)
        self.retail_branch_view = RetailBranchPerformanceView(self.current_date)

        self.page1_stack = QStackedWidget()
        self.page1_stack.addWidget(self.trend_view)                 # 0: MFG
        self.page1_stack.addWidget(self.retail_branch_view)         # 1: RETAIL
        self.stack.addWidget(self.page1_stack)                     # Index 1

        # ---------------------------------------------------------------------
        # Sayfa 2: Üretim Stok Eğrisi VS Şarküteri SKT Risk Radarı
        # ---------------------------------------------------------------------
        self.stock_view = StockCurveView(self.current_date)
        self.retail_expiry_view = RetailExpiryRadarView(self.current_date)

        self.page2_stack = QStackedWidget()
        self.page2_stack.addWidget(self.stock_view)                 # 0: MFG
        self.page2_stack.addWidget(self.retail_expiry_view)         # 1: RETAIL
        self.stack.addWidget(self.page2_stack)                     # Index 2

        # ---------------------------------------------------------------------
        # Sayfa 3: Sipariş Takip Ekranı (Üretim)
        # ---------------------------------------------------------------------
        self.orders_view = OrdersView()
        self.stack.addWidget(self.orders_view)                     # Index 3

        # ---------------------------------------------------------------------
        # Sayfa 4: Sabah Brifingi (Üretim A4 VS Şarküteri A4)
        # ---------------------------------------------------------------------
        self.briefing_view = BriefingView(self.current_date)
        self.retail_briefing_view = RetailBriefingView(self.current_date)

        self.page4_stack = QStackedWidget()
        self.page4_stack.addWidget(self.briefing_view)              # 0: MFG
        self.page4_stack.addWidget(self.retail_briefing_view)       # 1: RETAIL
        self.stack.addWidget(self.page4_stack)                     # Index 4

        content_layout.addWidget(self.stack)
        root_layout.addWidget(content_area)

    def _init_folder_watcher_timer(self):
        """Otomatik klasör dinleme arka plan zamanlayıcısı (Her 60 saniyede bir kontrol)."""
        self.watcher_timer = QTimer(self)
        self.watcher_timer.timeout.connect(self._check_folder_schedule)
        self.watcher_timer.start(60000) # 60 saniye
        self.last_auto_import_date = None

    def _refresh_access_state(self):
        """Aktif lisans / 15 günlük deneme durumunu günceller ve durum bandını yönetir."""
        from backend.app.core.licensing import get_effective_access_state
        self.access_state = get_effective_access_state()
        mode = self.access_state.get("mode")

        if mode == "TRIAL_ACTIVE":
            days_rem = self.access_state.get("days_remaining", 0)
            self.trial_banner.setStyleSheet(
                "QFrame { background-color: #172554; border: 1px solid #38bdf8; border-radius: 6px; }"
            )
            self.trial_banner_lbl.setText(
                f"🎁 15 Günlük Ücretsiz Deneme Sürümü — {days_rem} gün kaldı. "
                f"Tüm özellikler aktif. Satın alma: {self.access_state.get('support_email')}"
            )
            self.trial_banner_lbl.setStyleSheet("color: #bae6fd; font-size: 12px; font-weight: 600;")
            self.trial_activate_btn.setText("🔐 Lisans Anahtarı Gir / Satın Al")
            self.trial_activate_btn.setStyleSheet(
                "QPushButton { background: #38bdf8; color: #0b0f17; border: none; border-radius: 5px; "
                "padding: 5px 12px; font-weight: 800; font-size: 11.5px; }"
            )
            self.trial_banner.setVisible(True)
        elif mode == "TRIAL_EXPIRED":
            self.trial_banner.setStyleSheet(
                "QFrame { background-color: #450a0a; border: 1px solid #ef4444; border-radius: 6px; }"
            )
            self.trial_banner_lbl.setText(
                "⚠️ 15 Günlük Deneme Süresi Doldu (Kısıtlı Mod) — Yeni Excel/CSV yükleme, PDF raporu, "
                "AI değerlendirme ve otomatik klasör izleme devre dışı bırakıldı."
            )
            self.trial_banner_lbl.setStyleSheet("color: #fecaca; font-size: 12px; font-weight: 700;")
            self.trial_activate_btn.setText("🔓 Tam Sürümü Etkinleştir")
            self.trial_activate_btn.setStyleSheet(
                "QPushButton { background: #f59e0b; color: #0b0f17; border: none; border-radius: 5px; "
                "padding: 5px 14px; font-weight: 800; font-size: 11.5px; }"
            )
            self.trial_banner.setVisible(True)
        else:
            self.trial_banner.setVisible(False)

    def _open_license_activation_dialog(self):
        from desktop.dialogs.license_dialog import LicenseDialog
        dlg = LicenseDialog(self, initial_tab="activate")
        if dlg.exec() == LicenseDialog.Accepted:
            self._refresh_access_state()
            self._refresh_all_views()

    def _check_feature_access(self, feature_key: str, feature_label: str) -> bool:
        """Deneme süresi dolduğunda kısıtlanan özellikler için uyarı ve lisans aktivasyon akışı açar."""
        from backend.app.core.licensing import is_feature_allowed, get_effective_access_state
        self.access_state = get_effective_access_state()
        if is_feature_allowed(feature_key, self.access_state):
            return True

        reply = QMessageBox.warning(
            self,
            "Deneme Süresi Doldu — Özellik Kısıtlandı",
            f"15 günlük ücretsiz deneme süreniz dolduğu için '{feature_label}' özelliği devre dışı bırakılmıştır.\n\n"
            f"Satın alma ve lisans anahtarı için: {self.access_state.get('support_email')}\n\n"
            "Şimdi lisans anahtarınızı girmek ister misiniz?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.Yes
        )
        if reply == QMessageBox.Yes:
            self._open_license_activation_dialog()
            return is_feature_allowed(feature_key, self.access_state)
        return False

    def _check_folder_schedule(self):
        """Ayarlanan saat geldiğinde klasörü otomatik tara ve içe aktar."""
        from backend.app.core.licensing import is_feature_allowed
        if not is_feature_allowed("folder_watcher"):
            return
        try:
            cfg = FolderWatcherService.get_config()
            if not cfg.get("auto_import_enabled", True):
                return

            now = datetime.now()
            today_str = now.strftime("%Y-%m-%d")
            sched_time = cfg.get("daily_time", "07:30")

            current_hm = now.strftime("%H:%M")

            # Eğer ayarlanan saatteyiz ve bugün henüz çalışmadıysa
            if current_hm == sched_time and self.last_auto_import_date != today_str:
                self.last_auto_import_date = today_str
                res = FolderWatcherService.scan_and_import()
                if res.get("imported_count", 0) > 0:
                    # Yeni veri geldi, dashboard ve raporları yenile
                    self._on_upload_success()
        except Exception as e:
            import logging
            logging.error(f"Folder watcher schedule error: {e}")

    def _apply_active_module(self, module_name: str):
        """Aktif modülü ayarlar, tüm alt ekranları ve verileri tam izole şekilde senkronize eder."""
        self.active_module = module_name
        DataService.set_active_module(module_name)

        if module_name == "RETAIL" and not self._skip_branch_onboarding and not DataService.is_retail_branch_onboarding_done():
            from desktop.dialogs.branch_setup_dialog import BranchSetupDialog
            b_dlg = BranchSetupDialog(parent=self, is_onboarding=True)
            b_dlg.exec()

        info = DataService.get_company_info()
        mod_idx = 1 if module_name == "RETAIL" else 0

        # Tüm alt ekran stack'lerini doğru sektörel görünüme geçir
        self.dashboard_stack.setCurrentIndex(mod_idx)
        self.page1_stack.setCurrentIndex(mod_idx)
        self.page2_stack.setCurrentIndex(mod_idx)
        self.page4_stack.setCurrentIndex(mod_idx)

        # Tarihi modüle göre ayarla
        if module_name == "RETAIL":
            self.current_date = DataService.get_retail_latest_date()
        else:
            self.current_date = DataService.get_latest_date()

        # Başlık ve Header güncellemesi
        self.setWindowTitle(f"Sabah Brifingi AI — {info.get('module_title', '')}")
        self.header.update_header_info(info, self.current_date)
        self.sidebar.rebuild_menu(module_name)

        # Sadece ilgili modülün sayfalarını tazele (Veri karışmasını engeller)
        self._refresh_all_views()

    def _open_module_selector(self):
        """Header'daki butona basıldığında modül değiştirme penceresini açar."""
        dlg = ModuleSelectDialog(current_module=self.active_module, parent=self)
        if dlg.exec() == ModuleSelectDialog.Accepted:
            if dlg.selected_module != self.active_module:
                self._apply_active_module(dlg.selected_module)

    def _refresh_all_views(self):
        """Yalnızca aktif sektörel modüle ait sayfaları yeniler, veri karışmasını önler."""
        if self.active_module == "RETAIL":
            self.retail_dashboard_view.refresh_data(self.current_date)
            self.retail_branch_view.refresh_data(self.current_date)
            self.retail_expiry_view.refresh_data(self.current_date)
            self.retail_briefing_view.refresh_data(self.current_date)
        else:
            self.mfg_dashboard_view.refresh_data(self.current_date)
            self.trend_view.refresh_data(self.current_date)
            self.stock_view.refresh_data(self.current_date)
            self.orders_view.load_orders()
            self.briefing_view.refresh_data(self.current_date)

    def _on_page_changed(self, index: int):
        if index == 5: # Ayarlar butonu
            dlg = SettingsDialog(self)
            if dlg.exec() == SettingsDialog.Accepted:
                self._refresh_all_views()
            self.sidebar._set_active_by_page_index(self.stack.currentIndex())
        elif index == 9: # ERP / Excel İçe Aktar
            self._open_upload_dialog()
            self.sidebar._set_active_by_page_index(self.stack.currentIndex())
        elif index in (7, 8):
            # Manuel fire / kesim stok hareketi ekranları varsayılan salt okunur ürün kapsamı dışındadır
            QMessageBox.information(
                self,
                "Salt Okunur Karar Destek Modu",
                "Sabah Brifingi AI salt okunur bir yönetici karar destek sistemidir.\n"
                "Fire ve hazırlık verileri mevcut ERP veya Excel/CSV içe aktarımından analiz amacıyla alınır."
            )
            self.sidebar._set_active_by_page_index(self.stack.currentIndex())
        else:
            self.stack.setCurrentIndex(index)

    def _on_date_changed(self, new_date: date):
        self.current_date = new_date
        self._refresh_all_views()

    def _open_upload_dialog(self):
        if not self._check_feature_access("excel_upload", "Excel / CSV Veri İçe Aktarma"):
            return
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

    def _open_pdf(self):
        if not self._check_feature_access("pdf_export", "A4 PDF Raporu Oluşturma"):
            return
        try:
            if self.active_module == "RETAIL":
                pdf_path = DataService.export_retail_pdf(self.current_date)
            else:
                pdf_path = DataService.export_pdf(self.current_date)
            os.startfile(pdf_path)
        except Exception as e:
            QMessageBox.critical(self, "PDF Hatası", f"PDF üretilirken hata oluştu: {str(e)}")

    def _run_ai_analysis(self):
        if not self._check_feature_access("ai_analysis", "AI Yönetici Değerlendirmesi"):
            return
        self.stack.setCurrentIndex(4) # Sabah brifingi sekmesine geç
        self.sidebar._set_active_by_page_index(4)
        mod_name = "perakende" if self.active_module == "RETAIL" else "üretim"
        QMessageBox.information(
            self, "Yapay Zekâ Analizi",
            f"{self.current_date} tarihli {mod_name} verileri için yapay zekâ değerlendirmesi güncellendi!"
        )

    def _on_search(self, query: str):
        if query.strip():
            if self.active_module == "RETAIL":
                self.stack.setCurrentIndex(2) # SKT Risk radarına git
                self.sidebar._set_active_by_page_index(2)
            else:
                self.stack.setCurrentIndex(3) # Sipariş takibe git
                self.sidebar._set_active_by_page_index(3)
                self.orders_view._on_search(query)
