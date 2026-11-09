"""
Sabah Brifingi AI — Excel / CSV Veri Yükleme Diyaloğu (Koyu Tema)
Sürükle-bırak veya dosya seçici ile fabrikasyon verilerini yerel SQLite'a aktarır.
"""

from pathlib import Path
from datetime import date
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QFileDialog, QMessageBox, QFrame
)
from PySide6.QtCore import Qt, Signal
from desktop.theme import AMBER_ACCENT, DARK_SIDEBAR_BG
from desktop.data_service import DataService
from backend.app.adapters.excel_adapter import ExcelAdapter
from backend.app.adapters.retail_excel_adapter import RetailExcelAdapter
from backend.app.models.base import SessionLocal
from backend.app.models.production import Tenant, UploadBatch, ProductionRecord, DowntimeRecord, OrderRecord
from backend.app.models.retail import Branch

class UploadDialog(QDialog):
    upload_success = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Excel / CSV Operasyonel Veri Yükleme")
        self.setFixedSize(540, 420)
        self.setStyleSheet("""
            QDialog {
                background-color: #0d1117;
                color: #ffffff;
            }
        """)
        self.selected_file = None
        self._init_ui()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(16)

        # Başlık
        title_box = QVBoxLayout()
        t = QLabel("📥 Fabrika Verisi İçe Aktar")
        t.setStyleSheet("font-size: 16px; font-weight: 800; color: #ffffff;")
        s = QLabel("Excel (.xlsx, .xls) veya CSV (.csv) dosyalarınızı doğrudan sisteme yükleyin.")
        s.setStyleSheet("font-size: 12px; color: #94a3b8;")
        title_box.addWidget(t)
        title_box.addWidget(s)
        layout.addLayout(title_box)

        # Sürükle-bırak / Dosya Seçme Alanı
        self.drop_area = QFrame()
        self.drop_area.setStyleSheet("""
            QFrame {
                background: #161b26;
                border: 2px dashed #334155;
                border-radius: 12px;
            }
            QFrame:hover {
                border-color: #f59e0b;
                background: #1c2230;
            }
        """)
        drop_layout = QVBoxLayout(self.drop_area)
        drop_layout.setContentsMargins(20, 24, 20, 24)
        drop_layout.setAlignment(Qt.AlignCenter)
        drop_layout.setSpacing(8)

        icon_lbl = QLabel("📁")
        icon_lbl.setStyleSheet("font-size: 36px;")
        icon_lbl.setAlignment(Qt.AlignCenter)

        self.file_lbl = QLabel("Dosya seçmek için tıklayın veya sürükleyip bırakın")
        self.file_lbl.setStyleSheet("font-size: 13px; font-weight: 600; color: #cbd5e1;")
        self.file_lbl.setAlignment(Qt.AlignCenter)

        choose_btn = QPushButton("Dosya Seç (.xlsx, .csv)")
        choose_btn.setProperty("class", "btn-secondary")
        choose_btn.setCursor(Qt.PointingHandCursor)
        choose_btn.clicked.connect(self._choose_file)

        drop_layout.addWidget(icon_lbl)
        drop_layout.addWidget(self.file_lbl)
        drop_layout.addWidget(choose_btn, 0, Qt.AlignCenter)
        layout.addWidget(self.drop_area)

        # Faz 2 Otomasyon Bilgilendirme Bandı
        p2_banner = QFrame()
        p2_banner.setStyleSheet("""
            QFrame {
                background: #111827;
                border: 1px dashed #374151;
                border-radius: 8px;
                padding: 6px 10px;
            }
        """)
        p2_l = QHBoxLayout(p2_banner)
        p2_l.setContentsMargins(8, 6, 8, 6)
        p2_txt = QLabel("⚡ <b>Faz 2 Kurumsal Otomasyon:</b> Şeflerin ağ klasörüne bıraktığı dosyalar manuel yükleme gerekmeksizin her sabah otomatik işlenir. <i>(İkinci Faz Entegrasyonu 🔒)</i>")
        p2_txt.setStyleSheet("font-size: 11px; color: #94a3b8;")
        p2_txt.setWordWrap(True)
        p2_l.addWidget(p2_txt)
        layout.addWidget(p2_banner)

        # Butonlar
        btn_box = QHBoxLayout()
        btn_box.addStretch()

        cancel_btn = QPushButton("İptal")
        cancel_btn.setProperty("class", "btn-secondary")
        cancel_btn.clicked.connect(self.reject)

        self.import_btn = QPushButton("Verileri İçe Aktar")
        self.import_btn.setProperty("class", "btn-primary")
        self.import_btn.setEnabled(False)
        self.import_btn.clicked.connect(self._do_import)

        btn_box.addWidget(cancel_btn)
        btn_box.addWidget(self.import_btn)
        layout.addLayout(btn_box)

    def _choose_file(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self, "Üretim / Duruş / Sipariş Dosyası Seç",
            "", "Excel & CSV Dosyaları (*.xlsx *.xls *.csv);;Tüm Dosyalar (*.*)"
        )
        if file_path:
            self.selected_file = file_path
            self.file_lbl.setText(f"Seçildi: <b style='color:#38bdf8;'>{Path(file_path).name}</b>")
            self.import_btn.setEnabled(True)

    def _do_import(self):
        if not self.selected_file:
            return

        # 1. Retail Edition Kontrolü
        retail_tenant_id = DataService.get_retail_tenant_id()
        if retail_tenant_id:
            try:
                parsed = RetailExcelAdapter.parse_and_validate(Path(self.selected_file))
                if parsed.get("valid_rows_count", 0) > 0:
                    db = SessionLocal()
                    try:
                        branch = db.query(Branch).filter(Branch.is_active == True).first()
                        if branch:
                            res = RetailExcelAdapter.commit_to_database(
                                db, parsed, retail_tenant_id, branch.id, imported_by="DesktopUser"
                            )
                            QMessageBox.information(
                                self, "Başarılı",
                                f"Şarküteri Satışları İçe Aktarıldı!\n\n"
                                f"Dosya: {parsed['file_name']}\n"
                                f"Kaydedilen Satış Belgesi: {res['committed_receipts_count']}\n"
                                f"Toplam Ciro: {parsed['total_net_turnover']:,.2f} TL\n"
                                f"FEFO Tahsis Edilen SMM: {res['total_cogs']:,.2f} TL"
                            )
                            self.upload_success.emit()
                            self.accept()
                            return
                    finally:
                        db.close()
            except Exception as e:
                print(f"Retail adapter fallback: {e}")

        # 2. Üretim Modu Fallback
        try:
            adapter = ExcelAdapter(self.selected_file)
            insp = adapter.inspect()
            d_type = insp.get("detected_type", "COMBINED")
            extracted = adapter.extract_and_normalize(insp["suggested_mappings"], d_type)

            db = SessionLocal()
            try:
                tenant = db.query(Tenant).first()
                if not tenant:
                    tenant = Tenant(name="Akdeniz Plastik & Metal Sanayi A.Ş.")
                    db.add(tenant)
                    db.commit()
                    db.refresh(tenant)

                # Mükerrer Yükleme Kontrolü (Idempotency Guard)
                existing_batch = db.query(UploadBatch).filter_by(
                    tenant_id=tenant.id,
                    file_hash=adapter.file_hash
                ).first()
                if existing_batch:
                    QMessageBox.warning(
                        self, "Mükerrer Dosya Uyarısı",
                        f"Bu dosya ({existing_batch.file_name}) daha önce zaten içe aktarılmıştır!\n\n"
                        f"Önceki Yükleme: {existing_batch.uploaded_at.strftime('%d.%m.%Y %H:%M')}\n"
                        f"Veri bütünlüğünü ve deterministik KPI hesaplamalarını korumak için mükerrer yükleme engellendi."
                    )
                    return

                batch = UploadBatch(
                    tenant_id=tenant.id,
                    file_name=Path(self.selected_file).name,
                    file_hash=adapter.file_hash,
                    dataset_type=d_type,
                    data_period_start=extracted["period_start"],
                    data_period_end=extracted["period_end"],
                    total_rows=extracted["total_rows"],
                    valid_rows=extracted["valid_rows"],
                    error_rows=extracted["error_rows"],
                    status="PROCESSED"
                )
                db.add(batch)
                db.commit()
                db.refresh(batch)

                for r in extracted["records"]:
                    r_date = r.get("record_date") or extracted["period_start"] or date.today()
                    if d_type in ["PRODUCTION", "COMBINED"]:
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
                db.commit()

                QMessageBox.information(
                    self, "Başarılı",
                    f"{extracted['valid_rows']} satır veri başarıyla yerel veritabanına aktarıldı!"
                )
                self.upload_success.emit()
                self.accept()
            finally:
                db.close()
        except Exception as e:
            QMessageBox.critical(self, "İçe Aktarma Hatası", f"Dosya işlenirken hata oluştu: {str(e)}")
