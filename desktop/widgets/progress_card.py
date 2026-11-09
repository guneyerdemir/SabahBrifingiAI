"""
Sabah Brifingi AI — Makine Gerçekleşme Oranları Kartı (Koyu Tema)
Yüksek kontrastlı ilerleme çubukları, net beyaz yazılar ve parlak altın değer kartı.
"""

from typing import List, Dict, Any
from PySide6.QtWidgets import (
    QFrame, QVBoxLayout, QHBoxLayout, QLabel, QProgressBar
)
from PySide6.QtCore import Qt

class MachineProgressCard(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setProperty("class", "dark-card")
        self._init_ui()

    def _init_ui(self):
        self.main_layout = QVBoxLayout(self)
        self.main_layout.setContentsMargins(18, 16, 18, 16)
        self.main_layout.setSpacing(14)

        # Kart Başlığı
        header_box = QHBoxLayout()
        title_lbl = QLabel("Makine Gerçekleşme Oranları")
        title_lbl.setProperty("class", "card-title-light")
        
        dots_lbl = QLabel("•••")
        dots_lbl.setStyleSheet("color: #64748b; font-weight: 800; font-size: 13px;")

        header_box.addWidget(title_lbl)
        header_box.addStretch()
        header_box.addWidget(dots_lbl)
        self.main_layout.addLayout(header_box)

        # İlerleme Çubukları Konteyneri
        self.bars_container = QVBoxLayout()
        self.bars_container.setSpacing(12)
        self.main_layout.addLayout(self.bars_container)

    def update_data(self, machines: List[Dict[str, Any]]):
        # Eski çubukları temizle
        while self.bars_container.count():
            item = self.bars_container.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
            elif item.layout():
                while item.layout().count():
                    sub = item.layout().takeAt(0)
                    if sub.widget():
                        sub.widget().deleteLater()

        for m in machines[:6]:
            row = QVBoxLayout()
            row.setSpacing(5)

            top_row = QHBoxLayout()
            p_qty = m.get("planned_qty", 0)
            a_qty = m.get("actual_qty", 0)
            name_lbl = QLabel(
                f"<b style='color:#ffffff;font-size:13px;'>{m['machine_code']}</b> "
                f"<span style='color:#94a3b8;font-size:11px;'>({m.get('product_name', 'Mamul')})</span> "
                f"<span style='color:#64748b;font-size:10px;'>({a_qty:,} / {p_qty:,} Adet)</span>".replace(",", ".")
            )
            name_lbl.setTextFormat(Qt.RichText)

            pct = m["attainment_pct"]
            oee = m.get("oee_pct")
            oee_txt = f" <span style='font-size:10px; color:#94a3b8; font-weight:600;'>| OEE: %{oee:.1f}</span>" if oee is not None else ""

            val_color = "#34d399" if pct >= 90 else ("#fbbf24" if pct >= 80 else "#f87171")
            val_lbl = QLabel(f"<b>%{pct:.1f}</b>{oee_txt}")
            val_lbl.setTextFormat(Qt.RichText)
            val_lbl.setStyleSheet(f"font-size: 13px; font-weight: 800; color: {val_color};")

            top_row.addWidget(name_lbl)
            top_row.addStretch()
            top_row.addWidget(val_lbl)
            row.addLayout(top_row)

            # Özel İlerleme Çubuğu
            bar = QProgressBar()
            bar.setProperty("class", "custom-bar")
            bar.setTextVisible(False)
            bar.setRange(0, 100)
            bar.setValue(min(100, int(pct)))
            
            # Dinamik renkli chunk
            bar.setStyleSheet(f"""
                QProgressBar {{
                    border: none;
                    background-color: #0d1117;
                    border-radius: 4px;
                    height: 8px;
                }}
                QProgressBar::chunk {{
                    background-color: {val_color};
                    border-radius: 4px;
                }}
            """)
            row.addWidget(bar)

            self.bars_container.addLayout(row)


class TotalOutputCard(QFrame):
    """Kullanıcı görselindeki 'All Time Earnings' tarzı yüksek kontrastlı özet kartı"""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setProperty("class", "dark-card")
        self._init_ui()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 14, 18, 14)
        layout.setSpacing(6)

        header = QHBoxLayout()
        lbl = QLabel("Toplam Günlük Çıktı / Değer")
        lbl.setProperty("class", "card-title-light")
        dots = QLabel("•••")
        dots.setStyleSheet("color: #64748b; font-weight: 800;")
        header.addWidget(lbl)
        header.addStretch()
        header.addWidget(dots)
        layout.addLayout(header)

        self.value_lbl = QLabel("653.345 TL")
        self.value_lbl.setStyleSheet("font-size: 24px; font-weight: 900; color: #fbbf24; letter-spacing: 0.5px;")
        self.value_lbl.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.value_lbl)

        self.sub_lbl = QLabel("21.850 Adet Mamul Üretildi")
        self.sub_lbl.setStyleSheet("font-size: 11px; font-weight: 600; color: #94a3b8;")
        self.sub_lbl.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.sub_lbl)

    def set_value(self, formatted_val: str, total_qty: int):
        self.value_lbl.setText(f"{formatted_val}")
        self.sub_lbl.setText(f"{total_qty:,} Adet Mamul Üretildi".replace(",", "."))
