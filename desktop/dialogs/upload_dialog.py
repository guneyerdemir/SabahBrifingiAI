"""
Sabah Brifingi AI — Toplu Excel / CSV İçe Aktarma, İnteraktif Sütun Eşleştirme ve Geçmiş Diyaloğu
- Çoklu dosya seçimi ve klasörden toplu yükleme
- SHA-256 tabanlı mükerrer / daha önce yüklenen dosya tespiti ve geçmiş listesi
- Farklı ERP/firma başlıkları için interaktif sütun eşleştirme + kalıcı profil hafızası (MappingProfile)
- Şarküteri (FEFO + mutabakat uyarısı + şube eşleştirme) ve Üretim (Üretim + Duruş + Sipariş) tam desteği
"""

from pathlib import Path
from datetime import date, datetime
from decimal import Decimal
from typing import Dict, List, Any, Optional, Tuple

from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QFileDialog, QMessageBox, QFrame, QTableWidget, QTableWidgetItem,
    QHeaderView, QComboBox, QCheckBox, QTabWidget, QWidget, QAbstractItemView
)
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor

from desktop.data_service import DataService
from backend.app.adapters.data_recognition_engine import DataRecognitionEngine, normalize_clean_key
from backend.app.adapters.excel_adapter import ExcelAdapter
from backend.app.adapters.retail_excel_adapter import RetailExcelAdapter
from backend.app.models.base import SessionLocal
from backend.app.models.production import Tenant, UploadBatch, ProductionRecord, DowntimeRecord, OrderRecord
from backend.app.models.retail import RetailTenant, Branch, AuditLog


# Kullanıcı dostu standart hedef alan seçenekleri
RETAIL_FIELD_OPTIONS: List[Tuple[str, str]] = [
    ("", "— Kullanma (Atla) —"),
    ("receipt_no", "Fiş / Belge / Fatura No  [ZORUNLU]"),
    ("quantity", "Miktar (KG / Adet)  [ZORUNLU]"),
    ("unit_price", "Birim Fiyat (TL)  [ZORUNLU]"),
    ("record_date", "İşlem Tarihi"),
    ("barcode", "Barkod"),
    ("sku_code", "Stok / Ürün Kodu (SKU)"),
    ("product_name", "Ürün Adı"),
    ("unit", "Ölçü Birimi (KG/GR/ADET)"),
    ("discount_amount", "İndirim / İskonto"),
    ("line_total", "Satır Tutarı"),
    ("vat_rate", "KDV Oranı"),
    ("payment_method", "Ödeme Yöntemi"),
    ("cashier", "Kasiyer / Kullanıcı"),
]

MFG_FIELD_OPTIONS: List[Tuple[str, str]] = [
    ("", "— Kullanma (Atla) —"),
    ("machine_code", "Makine / Hat Kodu  [ZORUNLU]"),
    ("actual_qty", "Gerçekleşen Üretim  [ZORUNLU]"),
    ("planned_qty", "Planlanan Üretim"),
    ("good_qty", "Sağlam Ürün Adedi"),
    ("scrap_qty", "Fire Adedi"),
    ("record_date", "Üretim Tarihi"),
    ("shift", "Vardiya"),
    ("work_center", "İş Merkezi / Bölüm"),
    ("product_code", "Ürün Kodu"),
    ("product_name", "Ürün Adı"),
    ("planned_runtime_min", "Planlanan Süre (dk)"),
    ("actual_runtime_min", "Gerçekleşen Süre (dk)"),
    ("duration_min", "Duruş Süresi (dk)"),
    ("reason", "Duruş Nedeni"),
    ("category", "Duruş Kategorisi"),
    ("order_no", "Sipariş No"),
    ("customer_name", "Müşteri Adı"),
    ("order_qty", "Sipariş Adedi"),
    ("delivered_qty", "Teslim Edilen Adet"),
    ("planned_delivery_date", "Planlanan Termin Tarihi"),
]

REQUIRED_FIELDS = {
    "RETAIL": ["receipt_no", "quantity", "unit_price"],
    "MANUFACTURING": ["machine_code", "actual_qty"],
}


def _match_branch_from_filename(filename: str, branches: List[Dict[str, Any]]) -> Optional[str]:
    """Dosya adında şube adı veya kodu geçiyorsa (örn: kadikoy, besiktas) otomatik eşleştirir."""
    if not branches:
        return None
    norm_fname = normalize_clean_key(Path(filename).stem)
    for br in branches:
        b_name = normalize_clean_key(br.get("name", "").replace("Şubesi", "").replace("(Merkez)", ""))
        b_code = normalize_clean_key(br.get("code", ""))
        if b_name and len(b_name) >= 3 and b_name in norm_fname:
            return br["id"]
        if b_code and len(b_code) >= 2 and b_code in norm_fname:
            return br["id"]
    return branches[0]["id"]


class UploadDialog(QDialog):
    upload_success = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.active_module = DataService.get_active_module()
        self.setWindowTitle("Toplu Excel / CSV İçe Aktarma & Akıllı Sütun Eşleştirme")
        self.resize(960, 680)
        self.setMinimumSize(820, 580)
        self.setStyleSheet("""
            QDialog {
                background-color: #0d1117;
                color: #e2e8f0;
            }
            QTabWidget::pane {
                border: 1px solid #1e293b;
                background-color: #111827;
                border-radius: 6px;
            }
            QTabBar::tab {
                background: #161b26;
                color: #94a3b8;
                padding: 8px 16px;
                border-top-left-radius: 6px;
                border-top-right-radius: 6px;
                margin-right: 4px;
                font-weight: 600;
            }
            QTabBar::tab:selected {
                background: #1e293b;
                color: #f8fafc;
                border-bottom: 2px solid #f59e0b;
            }
            QTableWidget {
                background-color: #0f172a;
                alternate-background-color: #131c31;
                color: #e2e8f0;
                gridline-color: #1e293b;
                border: 1px solid #1e293b;
                border-radius: 6px;
                selection-background-color: #1e3a5f;
            }
            QHeaderView::section {
                background-color: #161b26;
                color: #94a3b8;
                padding: 6px;
                border: none;
                border-bottom: 1px solid #1e293b;
                font-weight: 700;
                font-size: 11px;
            }
            QComboBox {
                background-color: #161b26;
                color: #f8fafc;
                border: 1px solid #334155;
                border-radius: 4px;
                padding: 3px 6px;
            }
            QCheckBox {
                color: #cbd5e1;
                font-size: 12px;
            }
        """)

        # Kuyrukta tutulan her dosya kaydı: dict
        self.queued_files: List[Dict[str, Any]] = []
        self.selected_queue_index: int = -1
        self.retail_branches: List[Dict[str, Any]] = DataService.get_retail_branches()
        self._updating_mapping_table = False

        self._init_ui()
        self._load_upload_history()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(10)

        # Başlık
        hdr_row = QHBoxLayout()
        title_box = QVBoxLayout()
        mod_label = "🏪 Perakende" if self.active_module == "RETAIL" else "🏭 Üretim"
        t = QLabel(f"📥 Toplu Veri İçe Aktarma ve Akıllı Sütun Eşleştirme ({mod_label})")
        t.setStyleSheet("font-size: 15px; font-weight: 800; color: #ffffff;")
        s = QLabel(
            "Birden fazla Excel/CSV dosyasını veya tüm klasörü aynı anda ekleyin. "
            "Daha önce yüklenen dosyalar otomatik işaretlenir; özel firma başlıklarını bir kez eşleştirip profil olarak kaydedebilirsiniz."
        )
        s.setStyleSheet("font-size: 11.5px; color: #94a3b8;")
        s.setWordWrap(True)
        title_box.addWidget(t)
        title_box.addWidget(s)
        hdr_row.addLayout(title_box)
        layout.addLayout(hdr_row)

        # Sekmeler
        self.tabs = QTabWidget()
        layout.addWidget(self.tabs, 1)

        # --- TAB 1: Toplu Yükleme & Sütun Eşleştirme ---
        tab_import = QWidget()
        imp_layout = QVBoxLayout(tab_import)
        imp_layout.setContentsMargins(10, 10, 10, 10)
        imp_layout.setSpacing(8)

        # Üst Kontrol Çubuğu
        ctrl_bar = QHBoxLayout()
        ctrl_bar.setSpacing(8)

        btn_files = QPushButton("📄 Çoklu Dosya Seç (.xlsx, .csv)")
        btn_files.setProperty("class", "btn-secondary")
        btn_files.setCursor(Qt.PointingHandCursor)
        btn_files.clicked.connect(self._choose_files)

        btn_folder = QPushButton("📂 Klasörden Tümünü Ekle")
        btn_folder.setProperty("class", "btn-secondary")
        btn_folder.setCursor(Qt.PointingHandCursor)
        btn_folder.clicked.connect(self._choose_folder)

        btn_clear = QPushButton("🗑️ Listeyi Temizle")
        btn_clear.setProperty("class", "btn-secondary")
        btn_clear.setCursor(Qt.PointingHandCursor)
        btn_clear.clicked.connect(self._clear_queue)

        ctrl_bar.addWidget(btn_files)
        ctrl_bar.addWidget(btn_folder)
        ctrl_bar.addWidget(btn_clear)
        ctrl_bar.addStretch()

        # Varsayılan hedef şube seçici (Perakende modunda)
        if self.active_module == "RETAIL":
            br_lbl = QLabel("Varsayılan Şube:")
            br_lbl.setStyleSheet("color: #94a3b8; font-size: 12px;")
            self.default_branch_combo = QComboBox()
            if self.retail_branches:
                for br in self.retail_branches:
                    self.default_branch_combo.addItem(f"{br['name']} ({br['code']})", br["id"])
            else:
                self.default_branch_combo.addItem("Merkez Şube (Otomatik Oluşturulur)", "")
            ctrl_bar.addWidget(br_lbl)
            ctrl_bar.addWidget(self.default_branch_combo)
        else:
            self.default_branch_combo = None

        imp_layout.addLayout(ctrl_bar)

        # Dosya Kuyruğu Tablosu
        q_lbl = QLabel("1. Dosya Kuyruğu (Sütunlarını düzenlemek için bir dosyaya tıklayın)")
        q_lbl.setStyleSheet("font-size: 12px; font-weight: 700; color: #38bdf8;")
        imp_layout.addWidget(q_lbl)

        self.queue_table = QTableWidget(0, 6)
        self.queue_table.setHorizontalHeaderLabels([
            "Aktar", "Dosya Adı", "Modül", "Hedef Şube", "Sütun Eşleştirme", "Geçmiş Durumu"
        ])
        self.queue_table.setAlternatingRowColors(True)
        self.queue_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.queue_table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.queue_table.verticalHeader().setVisible(False)
        q_hdr = self.queue_table.horizontalHeader()
        q_hdr.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        q_hdr.setSectionResizeMode(1, QHeaderView.Stretch)
        q_hdr.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        q_hdr.setSectionResizeMode(3, QHeaderView.ResizeToContents)
        q_hdr.setSectionResizeMode(4, QHeaderView.ResizeToContents)
        q_hdr.setSectionResizeMode(5, QHeaderView.ResizeToContents)
        self.queue_table.currentCellChanged.connect(self._on_queue_row_selected)
        self.queue_table.itemChanged.connect(self._on_queue_item_changed)
        self.queue_table.setMaximumHeight(190)
        imp_layout.addWidget(self.queue_table)

        # İnteraktif Sütun Eşleştirme Paneli
        map_hdr_row = QHBoxLayout()
        self.mapping_title_lbl = QLabel("2. Sütun Eşleştirme ve Onay — Dosya seçilmedi")
        self.mapping_title_lbl.setStyleSheet("font-size: 12px; font-weight: 700; color: #f59e0b;")
        map_hdr_row.addWidget(self.mapping_title_lbl)
        map_hdr_row.addStretch()

        self.save_profile_chk = QCheckBox("Onaylanan şablonları işletme profili olarak kaydet (otomatik tanıma)")
        self.save_profile_chk.setChecked(True)
        map_hdr_row.addWidget(self.save_profile_chk)
        imp_layout.addLayout(map_hdr_row)

        self.mapping_table = QTableWidget(0, 4)
        self.mapping_table.setHorizontalHeaderLabels([
            "Dosyadaki Sütun Başlığı", "Örnek Değerler", "Güven / Tip", "Hedef Standart Alan"
        ])
        self.mapping_table.setAlternatingRowColors(True)
        self.mapping_table.verticalHeader().setVisible(False)
        m_hdr = self.mapping_table.horizontalHeader()
        m_hdr.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        m_hdr.setSectionResizeMode(1, QHeaderView.Stretch)
        m_hdr.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        m_hdr.setSectionResizeMode(3, QHeaderView.Stretch)
        imp_layout.addWidget(self.mapping_table, 1)

        self.tabs.addTab(tab_import, "📥 Toplu İçe Aktar & Sütun Eşleştirme")

        # --- TAB 2: Yüklenen Dosyalar Geçmişi ---
        tab_hist = QWidget()
        hist_layout = QVBoxLayout(tab_hist)
        hist_layout.setContentsMargins(10, 10, 10, 10)
        hist_layout.setSpacing(8)

        h_bar = QHBoxLayout()
        h_info = QLabel("Sisteme daha önce aktarılan dosyalar (SHA-256 ile mükerrer yüklemeler engellenir):")
        h_info.setStyleSheet("color: #94a3b8; font-size: 12px;")
        btn_refresh_hist = QPushButton("🔄 Geçmişi Yenile")
        btn_refresh_hist.setProperty("class", "btn-secondary")
        btn_refresh_hist.clicked.connect(self._load_upload_history)
        h_bar.addWidget(h_info)
        h_bar.addStretch()
        h_bar.addWidget(btn_refresh_hist)
        hist_layout.addLayout(h_bar)

        self.history_table = QTableWidget(0, 4)
        self.history_table.setHorizontalHeaderLabels(["Yükleme Zamanı", "Modül", "Dosya / Açıklama", "Durum"])
        self.history_table.setAlternatingRowColors(True)
        self.history_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.history_table.verticalHeader().setVisible(False)
        hh = self.history_table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(2, QHeaderView.Stretch)
        hh.setSectionResizeMode(3, QHeaderView.ResizeToContents)
        hist_layout.addWidget(self.history_table, 1)

        self.tabs.addTab(tab_hist, "📋 Yüklenen Dosyalar Geçmişi")

        # Alt Durum ve İşlem Çubuğu
        footer = QHBoxLayout()
        self.summary_lbl = QLabel("Henüz dosya eklenmedi. Çoklu dosya veya klasör seçebilirsiniz.")
        self.summary_lbl.setStyleSheet("font-size: 12px; color: #94a3b8;")
        footer.addWidget(self.summary_lbl)
        footer.addStretch()

        cancel_btn = QPushButton("Kapat")
        cancel_btn.setProperty("class", "btn-secondary")
        cancel_btn.clicked.connect(self.reject)

        self.import_btn = QPushButton("🚀 Seçili Dosyaları İçe Aktar")
        self.import_btn.setProperty("class", "btn-primary")
        self.import_btn.setEnabled(False)
        self.import_btn.setCursor(Qt.PointingHandCursor)
        self.import_btn.clicked.connect(self._do_batch_import)

        footer.addWidget(cancel_btn)
        footer.addWidget(self.import_btn)
        layout.addLayout(footer)

    # -------------------------------------------------------------------------
    # Dosya Ekleme ve Analiz (DataRecognitionEngine + Geçmiş Kontrolü)
    # -------------------------------------------------------------------------
    def _choose_files(self):
        file_paths, _ = QFileDialog.getOpenFileNames(
            self,
            "Excel / CSV Dosyalarını Seçin (Birden Fazla Seçebilirsiniz)",
            "",
            "Excel & CSV Dosyaları (*.xlsx *.xls *.csv);;Tüm Dosyalar (*.*)"
        )
        if file_paths:
            self.add_files([Path(p) for p in file_paths])

    def _choose_folder(self):
        folder = QFileDialog.getExistingDirectory(
            self,
            "İçe Aktarılacak Excel / CSV Dosyalarının Bulunduğu Klasörü Seçin"
        )
        if not folder:
            return
        folder_path = Path(folder)
        found = sorted([
            p for p in folder_path.iterdir()
            if p.is_file() and p.suffix.lower() in (".xlsx", ".xls", ".csv")
            and not p.name.startswith("~$")
        ])
        if not found:
            QMessageBox.information(self, "Dosya Bulunamadı", f"Seçilen klasörde desteklenen Excel/CSV dosyası bulunamadı:\n{folder}")
            return
        self.add_files(found)

    def _clear_queue(self):
        self.queued_files.clear()
        self.selected_queue_index = -1
        self.queue_table.setRowCount(0)
        self.mapping_table.setRowCount(0)
        self.mapping_title_lbl.setText("2. Sütun Eşleştirme ve Onay — Dosya seçilmedi")
        self._update_summary_bar()

    def add_files(self, paths: List[Path]):
        """Seçilen tüm dosyaları analiz eder, profil/geçmiş kontrolü yapar ve kuyruğa ekler."""
        existing_paths = {str(item["path"].resolve()) for item in self.queued_files}
        db = SessionLocal()
        try:
            retail_tid = DataService.get_retail_tenant_id() or "T-RET"
            mfg_tenant = db.query(Tenant).first()
            mfg_tid = mfg_tenant.id if mfg_tenant else None

            for p in paths:
                if not p.exists() or not p.is_file():
                    continue
                if str(p.resolve()) in existing_paths:
                    continue

                lookup_tid = retail_tid if self.active_module == "RETAIL" else (mfg_tid or "T-MFG")
                try:
                    insp = DataRecognitionEngine.inspect_file(p, db=db, tenant_id=lookup_tid)
                except Exception as exc:
                    QMessageBox.warning(self, "Dosya Okunamadı", f"{p.name} incelenemedi:\n{exc}")
                    continue

                # Aktif modülü öncelikle kullan; ama dosya diğer modüle aitse bunu da göster
                detected_mod = self.active_module
                if self.active_module == "RETAIL" and insp.get("detected_module") == "MANUFACTURING":
                    # Yine de kullanıcı RETAIL modundaysa RETAIL alanlarını sun ama uyar
                    detected_mod = "RETAIL"
                elif self.active_module == "MANUFACTURING" and insp.get("detected_module") == "RETAIL":
                    detected_mod = "MANUFACTURING"

                file_hash = insp["file_hash"]
                already_uploaded_at: Optional[datetime] = None

                if detected_mod == "RETAIL":
                    already_uploaded_at = RetailExcelAdapter.is_file_already_imported(db, retail_tid, file_hash)
                else:
                    if mfg_tid:
                        prev_batch = db.query(UploadBatch).filter(
                            UploadBatch.tenant_id == mfg_tid,
                            UploadBatch.file_hash == file_hash
                        ).order_by(UploadBatch.uploaded_at.desc()).first()
                        if prev_batch:
                            already_uploaded_at = prev_batch.uploaded_at

                # İlk sütun eşleştirmesi (kayıtlı profil veya otomatik öneri)
                retail_doc_type = (
                    RetailExcelAdapter.detect_retail_file_type(p)
                    if detected_mod == "RETAIL"
                    else "MANUFACTURING"
                )
                mappings = dict(insp.get("column_mappings") or {})
                if detected_mod == "RETAIL" and retail_doc_type in ("RETAIL_GOODS_RECEIPT", "RETAIL_SPOILAGE"):
                    missing_req = []
                else:
                    missing_req = self._compute_missing_required(detected_mod, mappings)

                # Hedef şube (Retail)
                branch_id = ""
                if detected_mod == "RETAIL":
                    matched_br = _match_branch_from_filename(p.name, self.retail_branches)
                    if matched_br:
                        branch_id = matched_br
                    elif self.default_branch_combo is not None:
                        branch_id = self.default_branch_combo.currentData() or ""

                entry = {
                    "path": p,
                    "file_name": p.name,
                    "file_hash": file_hash,
                    "schema_fingerprint": insp["schema_fingerprint"],
                    "module": detected_mod,
                    "retail_doc_type": retail_doc_type,
                    "branch_id": branch_id,
                    "is_known_profile": bool(insp.get("is_known_profile")),
                    "profile_name": insp.get("profile_name"),
                    "columns_analysis": insp.get("columns_analysis", []),
                    "column_mappings": mappings,
                    "missing_required": missing_req,
                    "already_uploaded_at": already_uploaded_at,
                    "checked": (already_uploaded_at is None),  # Zaten yüklüyse varsayılan işaretsiz
                    "user_modified_mapping": False,
                }
                self.queued_files.append(entry)
                existing_paths.add(str(p.resolve()))
        finally:
            db.close()

        self._rebuild_queue_table()
        if self.queued_files and self.selected_queue_index < 0:
            self.queue_table.selectRow(0)
            self._show_mapping_for_index(0)
        self._update_summary_bar()

    @staticmethod
    def _compute_missing_required(module: str, mappings: Dict[str, str]) -> List[str]:
        mapped_targets = {v for v in mappings.values() if v}
        return [req for req in REQUIRED_FIELDS.get(module, []) if req not in mapped_targets]

    def _rebuild_queue_table(self):
        self.queue_table.blockSignals(True)
        self.queue_table.setRowCount(len(self.queued_files))

        for row_idx, item in enumerate(self.queued_files):
            # Col 0: Checkbox
            chk_item = QTableWidgetItem()
            chk_item.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            chk_item.setCheckState(Qt.Checked if item["checked"] else Qt.Unchecked)
            self.queue_table.setItem(row_idx, 0, chk_item)

            # Col 1: Dosya Adı
            name_item = QTableWidgetItem(item["file_name"])
            name_item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            self.queue_table.setItem(row_idx, 1, name_item)

            # Col 2: Modül / Belge Türü
            if item["module"] == "RETAIL":
                rdt = item.get("retail_doc_type", "RETAIL_SALES")
                if rdt == "RETAIL_GOODS_RECEIPT":
                    mod_txt = "📦 Mal Kabul / Stok"
                elif rdt == "RETAIL_SPOILAGE":
                    mod_txt = "🗑️ Fire / Zayiat"
                else:
                    mod_txt = "🧾 Perakende Satış"
            else:
                mod_txt = "🏭 Üretim"
            mod_item = QTableWidgetItem(mod_txt)
            mod_item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            self.queue_table.setItem(row_idx, 2, mod_item)

            # Col 3: Hedef Şube (Retail için seçilebilir)
            if item["module"] == "RETAIL":
                br_combo = QComboBox()
                if self.retail_branches:
                    selected_idx = 0
                    for b_i, br in enumerate(self.retail_branches):
                        br_combo.addItem(br["name"], br["id"])
                        if br["id"] == item["branch_id"]:
                            selected_idx = b_i
                    br_combo.setCurrentIndex(selected_idx)
                    item["branch_id"] = br_combo.currentData()
                else:
                    br_combo.addItem("Merkez Şube (Oto)", "")
                br_combo.currentIndexChanged.connect(
                    lambda _idx, r=row_idx, c=br_combo: self._on_branch_changed(r, c.currentData())
                )
                self.queue_table.setCellWidget(row_idx, 3, br_combo)
            else:
                br_item = QTableWidgetItem("Fabrika Geneli")
                br_item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
                self.queue_table.setItem(row_idx, 3, br_item)

            # Col 4: Eşleştirme Durumu
            self._set_mapping_status_cell(row_idx, item)

            # Col 5: Yükleme Geçmişi Durumu
            if item["already_uploaded_at"]:
                dt_str = item["already_uploaded_at"].strftime("%d.%m.%Y %H:%M")
                hist_item = QTableWidgetItem(f"⏭️ Yüklendi ({dt_str})")
                hist_item.setForeground(QColor("#94a3b8"))
            else:
                hist_item = QTableWidgetItem("🆕 Yeni Dosya")
                hist_item.setForeground(QColor("#34d399"))
            hist_item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            self.queue_table.setItem(row_idx, 5, hist_item)

        self.queue_table.blockSignals(False)

    def _set_mapping_status_cell(self, row_idx: int, item: Dict[str, Any]):
        missing = item["missing_required"]
        if missing:
            txt = f"🛠️ Eksik: {', '.join(missing)}"
            color = QColor("#f59e0b")
        elif item["is_known_profile"]:
            txt = f"✅ Profil Tanındı ({item['profile_name'] or '%100'})"
            color = QColor("#10b981")
        elif item["user_modified_mapping"]:
            txt = "✅ Hazır (Kullanıcı Onaylı)"
            color = QColor("#38bdf8")
        else:
            txt = "✅ Otomatik Eşleşti"
            color = QColor("#10b981")

        st_item = QTableWidgetItem(txt)
        st_item.setForeground(color)
        st_item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
        self.queue_table.setItem(row_idx, 4, st_item)

    def _on_branch_changed(self, row_idx: int, branch_id: str):
        if 0 <= row_idx < len(self.queued_files):
            self.queued_files[row_idx]["branch_id"] = branch_id or ""

    def _on_queue_item_changed(self, q_item: QTableWidgetItem):
        if q_item.column() == 0:
            r = q_item.row()
            if 0 <= r < len(self.queued_files):
                self.queued_files[r]["checked"] = (q_item.checkState() == Qt.Checked)
                self._update_summary_bar()

    def _on_queue_row_selected(self, current_row: int, _cur_col: int, _prev_row: int, _prev_col: int):
        if 0 <= current_row < len(self.queued_files):
            self._show_mapping_for_index(current_row)

    def _show_mapping_for_index(self, idx: int):
        """Seçili dosyanın sütun analizini ve interaktif hedef alan dropdown'larını gösterir."""
        self.selected_queue_index = idx
        item = self.queued_files[idx]
        cols_analysis = item["columns_analysis"]
        current_mappings = item["column_mappings"]
        options = RETAIL_FIELD_OPTIONS if item["module"] == "RETAIL" else MFG_FIELD_OPTIONS

        self.mapping_title_lbl.setText(
            f"2. Sütun Eşleştirme ve Onay — {item['file_name']} "
            f"({'Eksik alanları seçiniz' if item['missing_required'] else 'Hazır'})"
        )

        self._updating_mapping_table = True
        self.mapping_table.setRowCount(len(cols_analysis))

        for r, col_info in enumerate(cols_analysis):
            orig_col = col_info["original_column"]
            samples_str = ", ".join(col_info.get("sample_values", [])) or "—"
            conf = col_info.get("confidence_score", 0.0)
            inf_type = col_info.get("inferred_type", "TEXT")

            c0 = QTableWidgetItem(orig_col)
            c0.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            self.mapping_table.setItem(r, 0, c0)

            c1 = QTableWidgetItem(samples_str)
            c1.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            c1.setForeground(QColor("#94a3b8"))
            self.mapping_table.setItem(r, 1, c1)

            c2 = QTableWidgetItem(f"%{conf:.0f} • {inf_type}")
            c2.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            c2.setForeground(QColor("#10b981") if conf >= 95 else (QColor("#f59e0b") if conf >= 75 else QColor("#f43f5e")))
            self.mapping_table.setItem(r, 2, c2)

            combo = QComboBox()
            mapped_target = current_mappings.get(orig_col, "")
            sel_i = 0
            for opt_idx, (field_key, field_label) in enumerate(options):
                combo.addItem(field_label, field_key)
                if field_key == mapped_target:
                    sel_i = opt_idx
            combo.setCurrentIndex(sel_i)
            combo.currentIndexChanged.connect(
                lambda _i, orig=orig_col, cb=combo: self._on_mapping_combo_changed(orig, cb.currentData())
            )
            self.mapping_table.setCellWidget(r, 3, combo)

        self._updating_mapping_table = False

    def _on_mapping_combo_changed(self, orig_col: str, target_field: str):
        if self._updating_mapping_table:
            return
        idx = self.selected_queue_index
        if not (0 <= idx < len(self.queued_files)):
            return

        item = self.queued_files[idx]
        if target_field:
            item["column_mappings"][orig_col] = target_field
        else:
            item["column_mappings"].pop(orig_col, None)

        item["user_modified_mapping"] = True
        item["missing_required"] = self._compute_missing_required(item["module"], item["column_mappings"])

        self.queue_table.blockSignals(True)
        self._set_mapping_status_cell(idx, item)
        self.queue_table.blockSignals(False)

        self.mapping_title_lbl.setText(
            f"2. Sütun Eşleştirme ve Onay — {item['file_name']} "
            f"({'Eksik: ' + ', '.join(item['missing_required']) if item['missing_required'] else '✅ Tüm zorunlu alanlar eşlendi'})"
        )
        self._update_summary_bar()

    def _update_summary_bar(self):
        total = len(self.queued_files)
        checked = [f for f in self.queued_files if f["checked"]]
        ready = [f for f in checked if not f["missing_required"]]
        needs_map = [f for f in checked if f["missing_required"]]
        already_loaded = [f for f in self.queued_files if f["already_uploaded_at"] is not None]

        self.summary_lbl.setText(
            f"Toplam: {total} dosya | Seçili: {len(checked)} | Hazır: {len(ready)} | "
            f"Eşleştirme Gerekli: {len(needs_map)} | Daha Önce Yüklü: {len(already_loaded)}"
        )
        self.import_btn.setEnabled(len(ready) > 0)

    # -------------------------------------------------------------------------
    # Toplu İçe Aktarma (Batch Commit + Profil Kaydı)
    # -------------------------------------------------------------------------
    def _do_batch_import(self):
        selected = [f for f in self.queued_files if f["checked"]]
        if not selected:
            return

        blocked = [f for f in selected if f["missing_required"]]
        if blocked:
            names = "\n".join([f"- {b['file_name']} (Eksik: {', '.join(b['missing_required'])})" for b in blocked])
            QMessageBox.warning(
                self, "Eksik Sütun Eşleştirmesi",
                f"Aşağıdaki seçili dosyalarda zorunlu alanlar henüz eşleştirilmedi:\n\n{names}\n\n"
                f"Lütfen listeden ilgili dosyaya tıklayıp alttaki tablodan zorunlu sütunları seçin veya dosyanın işaretini kaldırın."
            )
            return

        save_profiles = self.save_profile_chk.isChecked()
        success_lines: List[str] = []
        skipped_lines: List[str] = []
        error_lines: List[str] = []
        any_imported = False

        # Öncelik sırası: Mal Kabul (Stok) ÖNCE -> Satış İKİNCİ -> Fire ÜÇÜNCÜ
        # (Böylece tüm klasör birlikte seçildiğinde stok önce yüklenir ve satışlar anında FEFO ile eşleşir)
        def _import_priority(it: Dict[str, Any]) -> int:
            if it["module"] != "RETAIL":
                return 1
            rdt = it.get("retail_doc_type", "RETAIL_SALES")
            if rdt == "RETAIL_GOODS_RECEIPT":
                return 0
            if rdt == "RETAIL_SALES":
                return 1
            return 2

        selected_ordered = sorted(selected, key=_import_priority)

        db = SessionLocal()
        try:
            for item in selected_ordered:
                try:
                    if item["module"] == "RETAIL":
                        line, imported = self._import_single_retail_file(db, item, save_profiles)
                    else:
                        line, imported = self._import_single_mfg_file(db, item, save_profiles)

                    if imported:
                        any_imported = True
                        success_lines.append(line)
                    else:
                        skipped_lines.append(line)
                except Exception as exc:
                    db.rollback()
                    error_lines.append(f"❌ {item['file_name']}: {str(exc)}")
        finally:
            db.close()

        # Özet Raporu Göster
        summary_parts = []
        if success_lines:
            summary_parts.append("✅ BAŞARIYLA AKTARILANLAR:\n" + "\n".join(success_lines))
        if skipped_lines:
            summary_parts.append("⏭️ ATLANANLAR (MÜKERRER):\n" + "\n".join(skipped_lines))
        if error_lines:
            summary_parts.append("❌ HATALI DOSYALAR:\n" + "\n".join(error_lines))

        QMessageBox.information(
            self,
            "Toplu İçe Aktarma Özeti",
            "\n\n".join(summary_parts) or "İşlenecek dosya bulunamadı."
        )

        self._load_upload_history()
        if any_imported:
            self.upload_success.emit()
            self.accept()

    def _import_single_retail_file(
        self,
        db,
        item: Dict[str, Any],
        save_profile: bool
    ) -> Tuple[str, bool]:
        tenant = db.query(RetailTenant).filter_by(id="T-RET").first() or db.query(RetailTenant).first()
        if not tenant:
            tenant = RetailTenant(id="T-RET", code="PERAKENDE_MERKEZ", name="Perakende İşletmesi")
            db.add(tenant)
            db.flush()

        # Mükerrer dosya kontrolü
        prev_ts = RetailExcelAdapter.is_file_already_imported(db, tenant.id, item["file_hash"])
        if prev_ts:
            return f"• {item['file_name']} — Daha önce yüklendi ({prev_ts.strftime('%d.%m.%Y %H:%M')})", False

        branch = None
        if item.get("branch_id"):
            branch = db.query(Branch).filter(Branch.id == item["branch_id"], Branch.tenant_id == tenant.id).first()
        if not branch:
            branch = db.query(Branch).filter(Branch.tenant_id == tenant.id, Branch.is_active == True).first()
        if not branch:
            branch = Branch(
                tenant_id=tenant.id, code="MRK-01", name="Merkez Şube",
                city="İstanbul", target_daily_turnover=Decimal("40000.00"), is_active=True
            )
            db.add(branch)
            db.flush()

        retail_doc_type = item.get("retail_doc_type") or RetailExcelAdapter.detect_retail_file_type(item["path"])

        # A. Mal Kabul / Stok İrsaliyesi
        if retail_doc_type == "RETAIL_GOODS_RECEIPT":
            gr = RetailExcelAdapter.parse_and_commit_goods_receipt(
                db, item["path"], tenant.id, default_branch_id=branch.id, imported_by="DesktopUser"
            )
            rec_cnt = gr.get("reconciled_sales_count", 0)
            rec_txt = f", ✅ {rec_cnt} bekleyen satış FEFO ile mutabakata alındı" if rec_cnt > 0 else ""
            return (
                f"• [Mal Kabul/Stok] {item['file_name']} → {gr['created_batches_count']} parti eklendi, "
                f"Stok Değeri={gr['total_stock_value']:,.2f} TL{rec_txt}",
                True
            )

        # B. Tezgâh Firesi / Zayiat Kayıtları
        if retail_doc_type == "RETAIL_SPOILAGE":
            sp = RetailExcelAdapter.parse_and_commit_spoilage(
                db, item["path"], tenant.id, default_branch_id=branch.id, imported_by="DesktopUser"
            )
            return (
                f"• [Fire/Zayiat] {item['file_name']} → {sp['created_spoilage_count']} fire kaydı, "
                f"Toplam Kayıp={sp['total_loss_amount']:,.2f} TL",
                True
            )

        # C. Günlük Satış Verileri (Kullanıcı onaylı özel sütun eşleştirmesi ile)
        parsed = RetailExcelAdapter.parse_and_validate(
            item["path"],
            custom_column_map=item["column_mappings"]
        )
        res = RetailExcelAdapter.commit_to_database(
            db, parsed, tenant.id, branch.id, imported_by="DesktopUser"
        )

        # Onaylı şablonu profil hafızasına kaydet
        if save_profile:
            DataRecognitionEngine.save_approved_profile(
                db=db,
                tenant_id=tenant.id,
                profile_name=f"Şablon_{Path(item['file_name']).stem[:30]}",
                fingerprint=item["schema_fingerprint"],
                dataset_type="RETAIL_SALES",
                column_mappings=item["column_mappings"],
                approved_by="DesktopUser"
            )

        recon = res.get("reconciliation_required_count", 0)
        recon_txt = f", ⚠️ Mutabakat={recon}" if recon > 0 else ""
        err_cnt = parsed.get("error_rows_count", 0)
        err_txt = f", Hatalı Satır={err_cnt}" if err_cnt > 0 else ""
        return (
            f"• {item['file_name']} ({branch.name}) → {res['committed_receipts_count']} belge, "
            f"Ciro={parsed['total_net_turnover']:,.2f} TL, SMM={res['total_cogs']:,.2f} TL{err_txt}{recon_txt}",
            True
        )

    def _import_single_mfg_file(
        self,
        db,
        item: Dict[str, Any],
        save_profile: bool
    ) -> Tuple[str, bool]:
        tenant = db.query(Tenant).first()
        if not tenant:
            tenant = Tenant(name="Akdeniz Plastik & Metal Sanayi A.Ş.")
            db.add(tenant)
            db.commit()
            db.refresh(tenant)

        adapter = ExcelAdapter(str(item["path"]))
        existing_batch = db.query(UploadBatch).filter_by(
            tenant_id=tenant.id,
            file_hash=adapter.file_hash
        ).first()
        if existing_batch:
            return (
                f"• {item['file_name']} — Daha önce yüklendi ({existing_batch.uploaded_at.strftime('%d.%m.%Y %H:%M')})",
                False
            )

        mappings = item["column_mappings"]
        extracted = adapter.extract_and_normalize(mappings, "COMBINED")

        batch = UploadBatch(
            tenant_id=tenant.id,
            file_name=item["file_name"],
            file_hash=adapter.file_hash,
            dataset_type="COMBINED",
            data_period_start=extracted["period_start"],
            data_period_end=extracted["period_end"],
            total_rows=extracted["total_rows"],
            valid_rows=extracted["valid_rows"],
            error_rows=extracted["error_rows"],
            status="PROCESSED" if extracted["error_rows"] == 0 else "PARTIAL"
        )
        db.add(batch)
        db.flush()

        prod_cnt = 0
        down_cnt = 0
        ord_cnt = 0
        for r in extracted["records"]:
            r_date = r.get("record_date") or extracted["period_start"] or date.today()
            if r.get("planned_qty") is not None or r.get("actual_qty") is not None:
                db.add(ProductionRecord(
                    batch_id=batch.id,
                    tenant_id=tenant.id,
                    record_date=r_date,
                    shift=r.get("shift"),
                    work_center=r.get("work_center"),
                    machine_code=r.get("machine_code", "GENEL"),
                    product_code=r.get("product_code"),
                    product_name=r.get("product_name"),
                    planned_qty=r.get("planned_qty"),
                    actual_qty=r.get("actual_qty"),
                    good_qty=r.get("good_qty"),
                    scrap_qty=r.get("scrap_qty"),
                    planned_runtime_min=r.get("planned_runtime_min"),
                    actual_runtime_min=r.get("actual_runtime_min")
                ))
                prod_cnt += 1

            if r.get("duration_min") is not None and float(r.get("duration_min")) > 0:
                db.add(DowntimeRecord(
                    batch_id=batch.id,
                    tenant_id=tenant.id,
                    record_date=r_date,
                    shift=r.get("shift"),
                    machine_code=r.get("machine_code", "GENEL"),
                    category=r.get("category", "UNPLANNED"),
                    reason=r.get("reason", "Belirtilmemiş Duruş"),
                    duration_min=r.get("duration_min")
                ))
                down_cnt += 1

            if r.get("order_no"):
                o_qty = r.get("order_qty") or 0
                d_qty = r.get("delivered_qty") or 0
                p_del = r.get("planned_delivery_date") or r_date
                status_val = "DELIVERED" if d_qty >= o_qty and o_qty > 0 else ("DELAYED" if p_del < date.today() else "PENDING")
                db.add(OrderRecord(
                    batch_id=batch.id,
                    tenant_id=tenant.id,
                    order_no=str(r.get("order_no")),
                    customer_name=r.get("customer_name"),
                    product_code=r.get("product_code") or "TANIMSIZ",
                    order_qty=o_qty,
                    delivered_qty=d_qty,
                    planned_delivery_date=p_del,
                    status=status_val
                ))
                ord_cnt += 1

        db.commit()

        if save_profile:
            DataRecognitionEngine.save_approved_profile(
                db=db,
                tenant_id=tenant.id,
                profile_name=f"Uretim_{Path(item['file_name']).stem[:30]}",
                fingerprint=item["schema_fingerprint"],
                dataset_type="MANUFACTURING_COMBINED",
                column_mappings=mappings,
                approved_by="DesktopUser"
            )

        return (
            f"• {item['file_name']} → {prod_cnt} üretim, {down_cnt} duruş, {ord_cnt} sipariş kaydı "
            f"(Hatalı: {extracted['error_rows']})",
            True
        )

    # -------------------------------------------------------------------------
    # Yüklenen Dosyalar Geçmişi Tablosu
    # -------------------------------------------------------------------------
    def _load_upload_history(self):
        rows: List[Tuple[datetime, str, str, str]] = []
        db = SessionLocal()
        try:
            # 1. Üretim geçmişi (UploadBatch)
            batches = db.query(UploadBatch).order_by(UploadBatch.uploaded_at.desc()).limit(50).all()
            for b in batches:
                rows.append((
                    b.uploaded_at or datetime.utcnow(),
                    "🏭 Üretim",
                    f"{b.file_name} ({b.valid_rows} geçerli / {b.error_rows} hatalı)",
                    b.status or "PROCESSED"
                ))

            # 2. Şarküteri geçmişi (AuditLog EXCEL_IMPORT)
            audits = db.query(AuditLog).filter(
                AuditLog.action == "EXCEL_IMPORT"
            ).order_by(AuditLog.timestamp.desc()).limit(50).all()
            for a in audits:
                rows.append((
                    a.timestamp or datetime.utcnow(),
                    "🏪 Perakende",
                    a.reason or a.entity_id,
                    "PROCESSED"
                ))
        except Exception:
            pass
        finally:
            db.close()

        rows.sort(key=lambda x: x[0], reverse=True)
        self.history_table.setRowCount(len(rows))
        for r_idx, (ts, mod, desc_txt, st) in enumerate(rows):
            self.history_table.setItem(r_idx, 0, QTableWidgetItem(ts.strftime("%d.%m.%Y %H:%M")))
            self.history_table.setItem(r_idx, 1, QTableWidgetItem(mod))
            self.history_table.setItem(r_idx, 2, QTableWidgetItem(desc_txt))
            st_it = QTableWidgetItem(st)
            st_it.setForeground(QColor("#10b981") if st == "PROCESSED" else QColor("#f59e0b"))
            self.history_table.setItem(r_idx, 3, st_it)
