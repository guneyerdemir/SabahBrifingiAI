"""
Sabah Brifingi AI — SKT Miat Risk Radarı & Kritik Parti Kartı (Koyu Tema)
Donut halkası ve öncelikli aksiyon bekleyen riskli partileri listeler.
"""

from typing import Dict, Any, List
from PySide6.QtWidgets import (
    QFrame, QVBoxLayout, QHBoxLayout, QLabel, QWidget
)
from PySide6.QtCore import Qt, QMargins
from PySide6.QtGui import QPainter, QColor
from PySide6.QtCharts import QChart, QChartView, QPieSeries

from desktop.theme import CARD_BG, CARD_BORDER, TEXT_BRIGHT, TEXT_MUTED, COLOR_RED, AMBER_BRIGHT, COLOR_GREEN


class RetailExpiryRiskCard(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setStyleSheet(f"""
            QFrame {{
                background-color: {CARD_BG};
                border: 1px solid {CARD_BORDER};
                border-radius: 10px;
                padding: 14px;
            }}
        """)
        self._init_ui()

    def _init_ui(self):
        self.main_layout = QVBoxLayout(self)
        self.main_layout.setContentsMargins(16, 14, 16, 14)
        self.main_layout.setSpacing(10)

        # Başlık
        header = QHBoxLayout()
        title_lbl = QLabel("⚠️ SKT Miat Risk Radarı")
        title_lbl.setStyleSheet("font-size: 14px; font-weight: 800; color: #f87171;")
        dots = QLabel("•••")
        dots.setStyleSheet("color: #64748b; font-weight: 800;")
        header.addWidget(title_lbl)
        header.addStretch()
        header.addWidget(dots)
        self.main_layout.addLayout(header)

        # Üst Kısım: Donut ve Lejant
        top_box = QHBoxLayout()
        top_box.setSpacing(10)

        self.series = QPieSeries()
        self.series.setHoleSize(0.60)

        self.chart = QChart()
        self.chart.addSeries(self.series)
        self.chart.legend().hide()
        self.chart.setBackgroundVisible(False)
        self.chart.setMargins(QMargins(0, 0, 0, 0))
        self.chart.layout().setContentsMargins(0, 0, 0, 0)

        self.chart_view = QChartView(self.chart)
        self.chart_view.setRenderHint(QPainter.Antialiasing)
        self.chart_view.setFixedHeight(120)
        self.chart_view.setFixedWidth(130)
        self.chart_view.setStyleSheet("background: transparent;")
        top_box.addWidget(self.chart_view)

        # Risk Sayacı Rozetleri
        self.badges_layout = QVBoxLayout()
        self.badges_layout.setSpacing(6)
        self.badges_layout.setAlignment(Qt.AlignVCenter)

        self.crit_lbl = QLabel("🔴 Kritik (<3 Gün): 0 Parti (0 TL)")
        self.crit_lbl.setStyleSheet(f"font-size: 11px; font-weight: 700; color: {COLOR_RED};")

        self.warn_lbl = QLabel("🟡 İndirim (3-7 Gün): 0 Parti (0 TL)")
        self.warn_lbl.setStyleSheet(f"font-size: 11px; font-weight: 700; color: {AMBER_BRIGHT};")

        self.safe_lbl = QLabel("🟢 Güvenli (>7 Gün): 0 Parti")
        self.safe_lbl.setStyleSheet(f"font-size: 11px; font-weight: 700; color: {COLOR_GREEN};")

        self.badges_layout.addWidget(self.crit_lbl)
        self.badges_layout.addWidget(self.warn_lbl)
        self.badges_layout.addWidget(self.safe_lbl)
        top_box.addLayout(self.badges_layout)

        self.main_layout.addLayout(top_box)

        # Alt Kısım: Acil Müdahale Edilecek Partiler Listesi
        list_header = QLabel("⚡ Öncelikli Reyon Aksiyonları:")
        list_header.setStyleSheet(f"font-size: 11px; font-weight: 800; color: {TEXT_BRIGHT}; margin-top: 4px;")
        self.main_layout.addWidget(list_header)

        self.items_container = QVBoxLayout()
        self.items_container.setSpacing(6)
        self.main_layout.addLayout(self.items_container)

    def update_data(self, risk_data: Dict[str, Any]):
        self.series.clear()

        cats = risk_data.get("categories", [])
        for c in cats:
            count = c.get("count", 0)
            color = c.get("color", "#94a3b8")
            label = c.get("label", "")
            if count > 0:
                s = self.series.append(label, count)
                s.setColor(QColor(color))
                s.setBorderColor(QColor(CARD_BG))
                s.setBorderWidth(2)

        # Eğer veri yoksa güvenli gri halka
        if not self.series.slices():
            s = self.series.append("Veri Yok", 1)
            s.setColor(QColor("#334155"))

        # Sayaçları güncelle
        if len(cats) >= 3:
            crit = cats[0]
            warn = cats[1]
            safe = cats[2]
            self.crit_lbl.setText(f"🔴 Kritik (<3 Gün): {crit['count']} Parti ({crit['risk_tl']:,.0f} TL)".replace(",", "."))
            self.warn_lbl.setText(f"🟡 İndirim (3-7 Gün): {warn['count']} Parti ({warn['risk_tl']:,.0f} TL)".replace(",", "."))
            self.safe_lbl.setText(f"🟢 Güvenli (>7 Gün): {safe['count']} Parti")

        # Acil parti listesini temizle ve yeniden oluştur
        while self.items_container.count():
            item = self.items_container.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        urgent = risk_data.get("urgent_items", [])
        if not urgent:
            lbl = QLabel("Miat riski taşıyan acil parti bulunmuyor.")
            lbl.setStyleSheet(f"font-size: 11px; color: {COLOR_GREEN}; font-style: italic;")
            self.items_container.addWidget(lbl)
            return

        for u in urgent:
            row = QHBoxLayout()
            row.setSpacing(8)

            badge_color = "#ef4444" if u["severity"] == "CRITICAL" else "#f59e0b"
            days = u["days_left"]
            days_text = "SKT DOLDU!" if days < 0 else f"{days} gün kaldı"

            name_lbl = QLabel(f"• {u['product_name']}")
            name_lbl.setStyleSheet(f"font-size: 11px; font-weight: 700; color: {TEXT_BRIGHT};")

            risk_lbl = QLabel(f"{u['quantity']:.1f} {u['unit']} | {u['risk_tl']:,.1f} TL".replace(",", "X").replace(".", ",").replace("X", "."))
            risk_lbl.setStyleSheet(f"font-size: 10px; color: {TEXT_MUTED};")

            tag = QLabel(days_text)
            tag.setStyleSheet(f"""
                background-color: rgba({int(badge_color[1:3], 16)}, {int(badge_color[3:5], 16)}, {int(badge_color[5:7], 16)}, 0.25);
                color: {badge_color};
                font-size: 10px;
                font-weight: 800;
                padding: 2px 6px;
                border-radius: 4px;
                border: 1px solid {badge_color};
            """)

            row.addWidget(name_lbl, 4)
            row.addWidget(risk_lbl, 3)
            row.addWidget(tag, 3, Qt.AlignRight)

            w = QWidget()
            w.setLayout(row)
            self.items_container.addWidget(w)

