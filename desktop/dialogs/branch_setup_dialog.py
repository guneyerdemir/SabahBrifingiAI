"""
Sabah Brifingi AI — Perakende Şube Sayısı ve Şube Bilgi Formu Diyaloğu
Giriş sonrası (veya istenildiğinde Şube Performansları ekranından) toplam şube sayısını sorar,
sayıya göre dinamik doldurulabilir tablo açar (Şube Sıra, Şube Adı, Şube Adresi,
Şube Yetkilisi, Yetkili Telefonu). Doldurmadan geçilirse Şube 1, Şube 2, Şube 3...
şeklinde otomatik adlar atanarak kayıt ve izleme listesi oluşturulur.
"""

from typing import List, Dict, Any, Optional
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QSpinBox,
    QTableWidget, QTableWidgetItem, QHeaderView, QPushButton,
    QFrame, QMessageBox
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont

from desktop.data_service import DataService


class BranchSetupDialog(QDialog):
    def __init__(self, parent=None, is_onboarding: bool = True):
        super().__init__(parent)
        self.is_onboarding = is_onboarding
        self.saved_branches: List[Dict[str, Any]] = []
        self._existing_branches: List[Dict[str, Any]] = DataService.get_retail_branches_detailed()

        self.setWindowTitle("Sabah Brifingi AI — Şube Bilgileri & İzleme Listesi")
        self.setMinimumSize(820, 540)
        self.resize(880, 580)
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowContextHelpButtonHint)
        self.setStyleSheet("""
            QDialog {
                background-color: #0d1117;
                color: #f8fafc;
            }
            QLabel {
                color: #e2e8f0;
            }
            QSpinBox {
                background-color: #161b26;
                color: #ffffff;
                border: 1px solid #334155;
                border-radius: 6px;
                padding: 6px 12px;
                font-size: 14px;
                font-weight: 800;
                min-width: 90px;
            }
            QSpinBox:focus {
                border: 1px solid #38bdf8;
            }
            QTableWidget {
                background-color: #111827;
                alternate-background-color: #161f30;
                color: #f8fafc;
                gridline-color: #1e293b;
                border: 1px solid #252d3d;
                border-radius: 8px;
                font-size: 12px;
            }
            QHeaderView::section {
                background-color: #1e293b;
                color: #38bdf8;
                padding: 8px 6px;
                border: none;
                border-bottom: 1px solid #334155;
                font-weight: 700;
                font-size: 11.5px;
            }
        """)
        self._init_ui()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(14)

        # 1. Üst Başlık ve Açıklama
        title = QLabel("🏢 Perakende Şube Yapılandırması ve İzleme Listesi")
        title.setStyleSheet("font-size: 18px; font-weight: 800; color: #fbbf24;")
        layout.addWidget(title)

        desc = QLabel(
            "İşletmenizin toplam şube sayısını belirleyin ve isterseniz şube adı, adresi, yetkilisi ile "
            "telefon bilgilerini doldurun. Bu adım isteğe bağlıdır: bilgileri boş bırakıp geçerseniz "
            "<b>Şube 1, Şube 2, Şube 3...</b> şeklinde otomatik izleme listesi oluşturulur ve tüm analiz, "
            "brifing ve yapay zekâ yorumları bu şubeler eşliğinde hazırlanır."
        )
        desc.setWordWrap(True)
        desc.setStyleSheet("font-size: 12px; color: #94a3b8; line-height: 1.4;")
        layout.addWidget(desc)

        # 2. Şube Sayısı Seçim Kartı
        count_card = QFrame()
        count_card.setStyleSheet("""
            QFrame {
                background-color: #161b26;
                border: 1px solid #252d3d;
                border-left: 4px solid #38bdf8;
                border-radius: 8px;
            }
        """)
        c_lay = QHBoxLayout(count_card)
        c_lay.setContentsMargins(16, 12, 16, 12)
        c_lay.setSpacing(14)

        cnt_lbl = QLabel("Toplam Şube Sayısı:")
        cnt_lbl.setStyleSheet("font-size: 13px; font-weight: 700; color: #ffffff;")

        self.count_spin = QSpinBox()
        self.count_spin.setRange(1, 50)
        initial_count = len(self._existing_branches) if self._existing_branches else 3
        self.count_spin.setValue(max(1, min(50, initial_count)))
        self.count_spin.valueChanged.connect(self._sync_row_count)

        hint_lbl = QLabel(
            "💡 Sayıyı değiştirdiğinizde aşağıdaki tablo otomatik güncellenir (boş bırakılan adlara otomatik 'Şube 1, 2...' atanır)."
        )
        hint_lbl.setWordWrap(True)
        hint_lbl.setStyleSheet("font-size: 11.5px; color: #94a3b8;")

        c_lay.addWidget(cnt_lbl)
        c_lay.addWidget(self.count_spin)
        c_lay.addWidget(hint_lbl, 1)
        layout.addWidget(count_card)

        # 3. Dinamik Şube Bilgi Tablosu
        self.branch_table = QTableWidget(0, 5)
        self.branch_table.setAlternatingRowColors(True)
        self.branch_table.setHorizontalHeaderLabels([
            "Şube Sıra",
            "Şube Adı (İsteğe Bağlı)",
            "Şube Adresi (İsteğe Bağlı)",
            "Şube Yetkilisi (İsteğe Bağlı)",
            "Yetkili Telefonu (İsteğe Bağlı)",
        ])
        self.branch_table.verticalHeader().setVisible(False)
        hdr = self.branch_table.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        hdr.setSectionResizeMode(1, QHeaderView.Stretch)
        hdr.setSectionResizeMode(2, QHeaderView.Stretch)
        hdr.setSectionResizeMode(3, QHeaderView.Stretch)
        hdr.setSectionResizeMode(4, QHeaderView.ResizeToContents)
        self.branch_table.setColumnWidth(4, 150)

        layout.addWidget(self.branch_table, 1)

        # Mevcut şubelerle tabloyu doldur
        self._populate_initial_rows()

        # 4. Alt Aksiyon Butonları
        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)

        self.skip_btn = QPushButton("⏭️ Doldurmadan Geç (Şube 1, Şube 2... Otomatik Oluştur)")
        self.skip_btn.setCursor(Qt.PointingHandCursor)
        self.skip_btn.setStyleSheet("""
            QPushButton {
                background-color: #1e293b;
                color: #e2e8f0;
                border: 1px solid #475569;
                border-radius: 6px;
                padding: 10px 16px;
                font-weight: 700;
                font-size: 12px;
            }
            QPushButton:hover {
                background-color: #334155;
                border-color: #38bdf8;
                color: #ffffff;
            }
        """)
        self.skip_btn.clicked.connect(self._skip_and_auto_create)

        self.save_btn = QPushButton("✅ Şubeleri Kaydet ve Devam Et")
        self.save_btn.setCursor(Qt.PointingHandCursor)
        self.save_btn.setStyleSheet("""
            QPushButton {
                background-color: #10b981;
                color: #ffffff;
                border: none;
                border-radius: 6px;
                padding: 10px 22px;
                font-weight: 800;
                font-size: 13px;
            }
            QPushButton:hover {
                background-color: #059669;
            }
        """)
        self.save_btn.clicked.connect(self._save_and_continue)

        btn_row.addWidget(self.skip_btn)
        btn_row.addStretch()
        btn_row.addWidget(self.save_btn)
        layout.addLayout(btn_row)

    def _make_order_item(self, idx: int, branch_id: Optional[str] = None) -> QTableWidgetItem:
        it = QTableWidgetItem(str(idx))
        it.setTextAlignment(Qt.AlignCenter)
        it.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
        it.setForeground(QColor("#38bdf8"))
        it.setFont(QFont("Segoe UI", 10, QFont.Bold))
        if branch_id:
            it.setData(Qt.UserRole, branch_id)
        return it

    def _populate_initial_rows(self):
        target_count = self.count_spin.value()
        self.branch_table.setRowCount(target_count)
        for row_idx in range(target_count):
            existing = self._existing_branches[row_idx] if row_idx < len(self._existing_branches) else None
            b_id = existing["id"] if existing else None
            self.branch_table.setItem(row_idx, 0, self._make_order_item(row_idx + 1, b_id))
            self.branch_table.setItem(row_idx, 1, QTableWidgetItem(existing["name"] if existing else ""))
            self.branch_table.setItem(row_idx, 2, QTableWidgetItem(existing.get("address") or "" if existing else ""))
            self.branch_table.setItem(row_idx, 3, QTableWidgetItem(existing.get("manager_name") or "" if existing else ""))
            self.branch_table.setItem(row_idx, 4, QTableWidgetItem(existing.get("manager_phone") or "" if existing else ""))
            self.branch_table.setRowHeight(row_idx, 34)

    def _sync_row_count(self, new_count: int):
        old_count = self.branch_table.rowCount()
        self.branch_table.setRowCount(new_count)
        for row_idx in range(old_count, new_count):
            existing = self._existing_branches[row_idx] if row_idx < len(self._existing_branches) else None
            b_id = existing["id"] if existing else None
            self.branch_table.setItem(row_idx, 0, self._make_order_item(row_idx + 1, b_id))
            self.branch_table.setItem(row_idx, 1, QTableWidgetItem(existing["name"] if existing else ""))
            self.branch_table.setItem(row_idx, 2, QTableWidgetItem(existing.get("address") or "" if existing else ""))
            self.branch_table.setItem(row_idx, 3, QTableWidgetItem(existing.get("manager_name") or "" if existing else ""))
            self.branch_table.setItem(row_idx, 4, QTableWidgetItem(existing.get("manager_phone") or "" if existing else ""))
            self.branch_table.setRowHeight(row_idx, 34)

    def _collect_rows(self) -> List[Dict[str, Any]]:
        rows: List[Dict[str, Any]] = []
        for r in range(self.branch_table.rowCount()):
            ord_item = self.branch_table.item(r, 0)
            b_id = ord_item.data(Qt.UserRole) if ord_item else None
            name_val = (self.branch_table.item(r, 1).text().strip() if self.branch_table.item(r, 1) else "")
            addr_val = (self.branch_table.item(r, 2).text().strip() if self.branch_table.item(r, 2) else "")
            mgr_val = (self.branch_table.item(r, 3).text().strip() if self.branch_table.item(r, 3) else "")
            phone_val = (self.branch_table.item(r, 4).text().strip() if self.branch_table.item(r, 4) else "")
            rows.append({
                "id": b_id,
                "sort_order": r + 1,
                "name": name_val or f"Şube {r + 1}",
                "address": addr_val or None,
                "manager_name": mgr_val or None,
                "manager_phone": phone_val or None,
            })
        return rows

    def _skip_and_auto_create(self):
        count = self.count_spin.value()
        auto_rows: List[Dict[str, Any]] = []
        for r in range(count):
            ord_item = self.branch_table.item(r, 0)
            b_id = ord_item.data(Qt.UserRole) if ord_item else None
            existing_name = (self.branch_table.item(r, 1).text().strip() if self.branch_table.item(r, 1) else "")
            auto_rows.append({
                "id": b_id,
                "sort_order": r + 1,
                "name": existing_name or f"Şube {r + 1}",
                "address": None,
                "manager_name": None,
                "manager_phone": None,
            })
        try:
            self.saved_branches = DataService.save_retail_branch_setup(
                auto_rows, branch_count=count, skipped_details=True
            )
            self.accept()
        except Exception as exc:
            QMessageBox.critical(self, "Şube Kayıt Hatası", f"Şubeler oluşturulamadı:\n{exc}")

    def _save_and_continue(self):
        rows = self._collect_rows()
        try:
            self.saved_branches = DataService.save_retail_branch_setup(
                rows, branch_count=len(rows), skipped_details=False
            )
            self.accept()
        except Exception as exc:
            QMessageBox.critical(self, "Şube Kayıt Hatası", f"Şubeler kaydedilemedi:\n{exc}")
