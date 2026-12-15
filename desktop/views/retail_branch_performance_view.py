"""
Sabah Brifingi AI — Perakende Şube Performansları Ekranı
Çok şubeli şarküteri zincirleri için şube bazlı ciro, hedef gerçekleşme,
işlem hacmi, ortalama işlem tutarı ve tezgâh firesi kıyaslaması.
DASH D stili yatay performans çubukları ve detaylı operasyonel denetim tablosu.
"""

from datetime import date
from typing import Dict, Any, List
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QFrame,
    QTableWidget, QTableWidgetItem, QHeaderView, QProgressBar,
    QScrollArea, QPushButton
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont

from desktop.data_service import DataService
from desktop.theme import (
    CARD_BG, CARD_BORDER, TEXT_BRIGHT, TEXT_MUTED,
    COLOR_CYAN, COLOR_GREEN, COLOR_RED, AMBER_BRIGHT
)


def format_currency_tl(val: float) -> str:
    """Türk Lirası para birimi standardı: 70.000,00 TL"""
    return f"{val:,.2f} TL".replace(",", "X").replace(".", ",").replace("X", ".")


class RetailBranchPerformanceView(QWidget):
    def __init__(self, current_date: date, parent=None):
        super().__init__(parent)
        self.current_date = current_date
        self._init_ui()
        self.refresh_data(self.current_date)

    def _init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(14, 10, 14, 14)
        main_layout.setSpacing(12)

        # ---------------------------------------------------------------------
        # 1. Başlık Kartı
        # ---------------------------------------------------------------------
        header_card = QFrame()
        header_card.setStyleSheet(f"""
            QFrame {{
                background-color: {CARD_BG};
                border: 1px solid {CARD_BORDER};
                border-left: 4px solid {COLOR_CYAN};
                border-radius: 8px;
                padding: 12px 16px;
            }}
        """)
        h_layout = QHBoxLayout(header_card)
        h_layout.setContentsMargins(0, 0, 0, 0)

        t_box = QVBoxLayout()
        t_box.setSpacing(2)
        self.title_lbl = QLabel(f"🏢 Şube Performans & Kârlılık Analizi — {self.current_date}")
        self.title_lbl.setStyleSheet(f"font-size: 15px; font-weight: 800; color: {TEXT_BRIGHT};")

        sub_lbl = QLabel("Çok şubeli perakende işletmelerinde ciro gerçekleşme, işlem hacmi, yetkili izleme ve fire karnesi")
        sub_lbl.setStyleSheet(f"font-size: 11px; color: {TEXT_MUTED};")
        t_box.addWidget(self.title_lbl)
        t_box.addWidget(sub_lbl)
        h_layout.addLayout(t_box)

        h_layout.addStretch()

        manage_btn = QPushButton("🏢 Şubeleri Yönet / Düzenle")
        manage_btn.setCursor(Qt.PointingHandCursor)
        manage_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: #1e293b;
                color: {COLOR_CYAN};
                border: 1px solid {COLOR_CYAN};
                border-radius: 6px;
                padding: 6px 12px;
                font-size: 11px;
                font-weight: 700;
            }}
            QPushButton:hover {{
                background-color: {COLOR_CYAN};
                color: #0d1117;
            }}
        """)
        manage_btn.clicked.connect(self._open_branch_setup)
        h_layout.addWidget(manage_btn)

        self.badge_best = QLabel("🏆 En Başarılı: -")
        self.badge_best.setStyleSheet(f"""
            background-color: rgba(16, 185, 129, 0.15);
            color: {COLOR_GREEN};
            border: 1px solid {COLOR_GREEN};
            border-radius: 6px;
            padding: 6px 12px;
            font-size: 11px;
            font-weight: 700;
        """)
        h_layout.addWidget(self.badge_best)

        main_layout.addWidget(header_card)

        # ---------------------------------------------------------------------
        # 2. Üst Kart: DASH D Stili Yatay Kıyaslama Çubukları
        # ---------------------------------------------------------------------
        self.dash_card = QFrame()
        self.dash_card.setStyleSheet(f"""
            QFrame {{
                background-color: {CARD_BG};
                border: 1px solid {CARD_BORDER};
                border-radius: 8px;
                padding: 12px;
            }}
        """)
        dash_layout = QVBoxLayout(self.dash_card)
        dash_layout.setContentsMargins(8, 8, 8, 8)
        dash_layout.setSpacing(8)

        # DASH D Başlık ve Eşik Renk Açıklaması
        dash_header = QHBoxLayout()
        dash_header.setContentsMargins(0, 0, 0, 0)

        dash_title = QLabel("🏆 Şube Hedef Gerçekleşme Sıralaması (DASH D Analizi)")
        dash_title.setStyleSheet(f"font-size: 13px; font-weight: 800; color: {TEXT_BRIGHT};")

        dash_legend = QLabel(
            f"<span style='color:{COLOR_GREEN}; font-weight:700;'>● ≥ %100 Hedef Üstü</span> &nbsp;|&nbsp; "
            f"<span style='color:{AMBER_BRIGHT}; font-weight:700;'>● %85 - %99 Hedefe Yakın</span> &nbsp;|&nbsp; "
            f"<span style='color:{COLOR_RED}; font-weight:700;'>● &lt; %85 Kritik Fark</span>"
        )
        dash_legend.setStyleSheet(f"font-size: 11px; color: {TEXT_MUTED};")

        dash_header.addWidget(dash_title)
        dash_header.addStretch()
        dash_header.addWidget(dash_legend)
        dash_layout.addLayout(dash_header)

        # Şubelerin listelendiği dinamik dikey kutu
        self.bars_container = QVBoxLayout()
        self.bars_container.setSpacing(8)
        dash_layout.addLayout(self.bars_container)

        main_layout.addWidget(self.dash_card)

        # ---------------------------------------------------------------------
        # 3. Alt Detay Tablosu (Operasyonel Karne)
        # ---------------------------------------------------------------------
        table_card = QFrame()
        table_card.setStyleSheet(f"""
            QFrame {{
                background-color: {CARD_BG};
                border: 1px solid {CARD_BORDER};
                border-radius: 8px;
            }}
        """)
        t_layout = QVBoxLayout(table_card)
        t_layout.setContentsMargins(12, 12, 12, 12)
        t_layout.setSpacing(8)

        tbl_title = QLabel("📊 Şube Bazlı Detaylı Operasyonel Denetim Karnesi")
        tbl_title.setStyleSheet(f"font-size: 12px; font-weight: 700; color: {COLOR_CYAN};")
        t_layout.addWidget(tbl_title)

        self.table = QTableWidget()
        self.table.setColumnCount(7)
        self.table.setHorizontalHeaderLabels([
            "Şube Adı", "Gerçekleşen Ciro", "Günlük Hedef", "Hedef Gerçekleşme",
            "Satış Belgesi Sayısı", "Ort. İşlem Tutarı", "Tezgâh Firesi & Zayiat"
        ])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.setAlternatingRowColors(True)
        self.table.setStyleSheet("""
            QTableWidget {
                background-color: #0f172a;
                alternate-background-color: #1e293b;
                gridline-color: #334155;
                color: #f8fafc;
                font-size: 11px;
                border: none;
            }
            QHeaderView::section {
                background-color: #1e293b;
                color: #94a3b8;
                font-weight: 700;
                font-size: 11px;
                padding: 6px;
                border: 1px solid #334155;
            }
        """)
        t_layout.addWidget(self.table, 1)

        main_layout.addWidget(table_card, 1)

    def refresh_data(self, target_date: date):
        self.current_date = target_date
        self.title_lbl.setText(f"🏢 Şube Performans & Kârlılık Analizi — {self.current_date}")

        try:
            briefing = DataService.get_retail_briefing(self.current_date)
            branches = briefing.get("branches", [])
            summary = briefing.get("chain_summary", {})

            best = summary.get("best_branch", "Belirlenmedi")
            self.badge_best.setText(f"🏆 Lider Şube: {best}")

            # -----------------------------------------------------------------
            # 1. DASH D Yatay Kıyaslama Çubuklarını Oluştur
            # -----------------------------------------------------------------
            while self.bars_container.count():
                item = self.bars_container.takeAt(0)
                if item.widget():
                    item.widget().deleteLater()

            # Attainment %'ye göre azalan sırada sırala
            sorted_branches = sorted(
                branches,
                key=lambda x: float(x.get("attainment_pct", 0.0)),
                reverse=True
            )

            for rank, b in enumerate(sorted_branches, 1):
                branch_name = b.get("branch_name", "Şube")
                confirmed_gross = float(b.get("gross_turnover", 0.0))
                recon_gross = float(b.get("reconciliation_gross_turnover", 0.0))
                recon_cnt = int(b.get("reconciliation_required_count", 0))
                gross_val = confirmed_gross + recon_gross
                target_val = float(b.get("target_turnover", 0.0))
                attain_pct = round((gross_val / target_val) * 100.0, 1) if target_val > 0 else float(b.get("attainment_pct", 0.0))
                rcount = int(b.get("receipt_count", 0)) + recon_cnt
                basket_val = (gross_val / rcount) if rcount > 0 else float(b.get("average_basket_size", 0.0))
                spoil_val = float(b.get("direct_spoilage_cost", 0.0))
                spoil_pct = float(b.get("direct_spoilage_rate_pct", 0.0))
                recon_tag = f" <span style='color:{AMBER_BRIGHT}; font-size:10px;'>(⚠️ {recon_cnt} belge stok mutabakatı bekliyor)</span>" if recon_cnt > 0 else ""

                # Renk eşik kuralı (Yeşil >=100%, Amber 85-99%, Kırmızı <85%)
                if attain_pct >= 100.0:
                    status_color = COLOR_GREEN
                    bg_badge = "rgba(16, 185, 129, 0.15)"
                elif attain_pct >= 85.0:
                    status_color = AMBER_BRIGHT
                    bg_badge = "rgba(245, 158, 11, 0.15)"
                else:
                    status_color = COLOR_RED
                    bg_badge = "rgba(239, 68, 68, 0.15)"

                row_frame = QFrame()
                row_frame.setStyleSheet(f"""
                    QFrame {{
                        background-color: #1e293b;
                        border: 1px solid #334155;
                        border-left: 3px solid {status_color};
                        border-radius: 6px;
                        padding: 6px 12px;
                    }}
                """)
                row_layout = QVBoxLayout(row_frame)
                row_layout.setContentsMargins(0, 0, 0, 0)
                row_layout.setSpacing(4)

                # Üst Bilgi Satırı: İsim, Ciro / Hedef ve Rozet
                info_row = QHBoxLayout()
                info_row.setContentsMargins(0, 0, 0, 0)

                name_lbl = QLabel(f"<b>#{rank}</b> {branch_name}{recon_tag}")
                name_lbl.setStyleSheet(f"font-size: 12px; font-weight: 700; color: {TEXT_BRIGHT};")

                kpi_stats = QLabel(
                    f"Ciro: <b style='color:{TEXT_BRIGHT};'>{format_currency_tl(gross_val)}</b> / "
                    f"Hedef: <b style='color:{TEXT_MUTED};'>{format_currency_tl(target_val)}</b> &nbsp;|&nbsp; "
                    f"İşlem: <b style='color:{COLOR_CYAN};'>{rcount}</b> &nbsp;|&nbsp; "
                    f"Ort. İşlem: <b style='color:{TEXT_BRIGHT};'>{format_currency_tl(basket_val)}</b> &nbsp;|&nbsp; "
                    f"Fire: <b style='color:{COLOR_RED if spoil_val > 0 else TEXT_MUTED};'>{format_currency_tl(spoil_val)} (%{spoil_pct:.1f})</b>"
                )
                kpi_stats.setStyleSheet("font-size: 11px;")

                attain_badge = QLabel(f" %{attain_pct:.1f} ")
                attain_badge.setStyleSheet(f"""
                    background-color: {bg_badge};
                    color: {status_color};
                    border: 1px solid {status_color};
                    border-radius: 4px;
                    padding: 2px 8px;
                    font-size: 11px;
                    font-weight: 800;
                """)

                info_row.addWidget(name_lbl)
                info_row.addSpacing(16)
                info_row.addWidget(kpi_stats)
                info_row.addStretch()
                info_row.addWidget(attain_badge)
                row_layout.addLayout(info_row)

                # Kayıtlı şube yetkilisi, telefon ve adres bilgisi varsa ince bilgi satırı olarak göster
                meta_parts = []
                if b.get("manager_name"):
                    mgr_str = f"👤 Yetkili: {b['manager_name']}"
                    if b.get("manager_phone"):
                        mgr_str += f" ({b['manager_phone']})"
                    meta_parts.append(mgr_str)
                if b.get("branch_address"):
                    meta_parts.append(f"📍 {b['branch_address']}")
                if meta_parts:
                    meta_lbl = QLabel("   •   ".join(meta_parts))
                    meta_lbl.setStyleSheet(f"font-size: 10px; color: {TEXT_MUTED};")
                    row_layout.addWidget(meta_lbl)

                # DASH D Stili Yatay Dolgu Çubuğu
                pbar = QProgressBar()
                pbar.setFixedHeight(8)
                pbar.setTextVisible(False)
                pbar.setRange(0, 100)
                fill_val = min(100, int(attain_pct)) if attain_pct > 0 else 0
                pbar.setValue(fill_val)
                pbar.setStyleSheet(f"""
                    QProgressBar {{
                        background-color: #0f172a;
                        border-radius: 4px;
                        border: none;
                    }}
                    QProgressBar::chunk {{
                        background-color: {status_color};
                        border-radius: 4px;
                    }}
                """)
                row_layout.addWidget(pbar)

                self.bars_container.addWidget(row_frame)

            # -----------------------------------------------------------------
            # 2. Alt Detay Tablosunu Doldur
            # -----------------------------------------------------------------
            self.table.setRowCount(len(branches))
            for row_idx, b in enumerate(branches):
                recon_cnt = int(b.get("reconciliation_required_count", 0))
                recon_gross = float(b.get("reconciliation_gross_turnover", 0.0))
                b_label = b.get("branch_name", "Şube")
                if recon_cnt > 0:
                    b_label = f"{b_label} (⚠️ {recon_cnt} mutabakat)"
                name_item = QTableWidgetItem(b_label)
                name_item.setFont(QFont("Segoe UI", 10, QFont.Bold))

                gross_val = float(b.get("gross_turnover", 0.0)) + recon_gross
                target_val = float(b.get("target_turnover", 0.0))
                attain_pct = round((gross_val / target_val) * 100.0, 1) if target_val > 0 else float(b.get("attainment_pct", 0.0))
                rcount = int(b.get("receipt_count", 0)) + recon_cnt
                basket_val = (gross_val / rcount) if rcount > 0 else float(b.get("average_basket_size", 0.0))
                spoil_val = float(b.get("direct_spoilage_cost", 0.0))
                spoil_pct = float(b.get("direct_spoilage_rate_pct", 0.0))

                gross_item = QTableWidgetItem(format_currency_tl(gross_val))
                target_item = QTableWidgetItem(format_currency_tl(target_val))

                attain_item = QTableWidgetItem(f"%{attain_pct:.1f}")
                attain_item.setTextAlignment(Qt.AlignCenter)
                if attain_pct >= 100.0:
                    attain_item.setForeground(QColor(COLOR_GREEN))
                elif attain_pct >= 85.0:
                    attain_item.setForeground(QColor(AMBER_BRIGHT))
                else:
                    attain_item.setForeground(QColor(COLOR_RED))

                receipts_item = QTableWidgetItem(str(rcount))
                receipts_item.setTextAlignment(Qt.AlignCenter)

                basket_item = QTableWidgetItem(format_currency_tl(basket_val))

                spoil_item = QTableWidgetItem(f"{format_currency_tl(spoil_val)} (%{spoil_pct:.1f})")
                if spoil_val > 0:
                    spoil_item.setForeground(QColor(COLOR_RED))

                self.table.setItem(row_idx, 0, name_item)
                self.table.setItem(row_idx, 1, gross_item)
                self.table.setItem(row_idx, 2, target_item)
                self.table.setItem(row_idx, 3, attain_item)
                self.table.setItem(row_idx, 4, receipts_item)
                self.table.setItem(row_idx, 5, basket_item)
                self.table.setItem(row_idx, 6, spoil_item)

        except Exception as e:
            import logging
            logging.error(f"RetailBranchPerformanceView error: {e}", exc_info=True)

    def _open_branch_setup(self):
        from desktop.dialogs.branch_setup_dialog import BranchSetupDialog
        dlg = BranchSetupDialog(parent=self, is_onboarding=False)
        if dlg.exec() == BranchSetupDialog.Accepted:
            win = self.window()
            if win is not None and hasattr(win, "_refresh_all_views"):
                win._refresh_all_views()
            else:
                self.refresh_data(self.current_date)
