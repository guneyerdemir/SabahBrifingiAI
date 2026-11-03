"""
Sabah Brifingi AI — Sipariş Takip ve Termin Ekranı (Koyu Tema)
Yüksek kontrastlı yönetim tablosu, net okunabilir müşteri ve termin bilgileri.
"""

from typing import List, Dict, Any
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QFrame,
    QLineEdit, QPushButton, QTableWidget, QTableWidgetItem,
    QHeaderView, QProgressBar
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor

from backend.app.models.base import SessionLocal
from backend.app.models.production import OrderRecord

class OrdersView(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.all_orders = []
        self._init_ui()
        self.load_orders()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 10, 14, 14)
        layout.setSpacing(14)

        # 1. Başlık ve KPI Özet Kartı
        header_card = QFrame()
        header_card.setProperty("class", "dark-card")
        h_layout = QHBoxLayout(header_card)
        h_layout.setContentsMargins(18, 14, 18, 14)

        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        t_lbl = QLabel("📋 Sipariş Takip ve Termin Yönetimi")
        t_lbl.setStyleSheet("font-size: 16px; font-weight: 800; color: #ffffff;")
        s_lbl = QLabel("Müşteri siparişlerinin teslimat durumu, sevk edilen miktarlar ve gecikme riskleri")
        s_lbl.setStyleSheet("font-size: 12px; color: #94a3b8;")
        title_box.addWidget(t_lbl)
        title_box.addWidget(s_lbl)
        h_layout.addLayout(title_box)
        h_layout.addStretch()

        self.otif_lbl = QLabel("OTIF Oranı: %94.2")
        self.otif_lbl.setStyleSheet("background: rgba(16, 185, 129, 0.2); color: #34d399; border: 1px solid rgba(16, 185, 129, 0.4); padding: 8px 16px; border-radius: 8px; font-weight: 800; font-size: 13px;")
        h_layout.addWidget(self.otif_lbl)
        layout.addWidget(header_card)

        # 2. Filtre ve Arama Çubuğu
        filter_card = QFrame()
        filter_card.setProperty("class", "dark-card")
        f_layout = QHBoxLayout(filter_card)
        f_layout.setContentsMargins(14, 10, 14, 10)
        f_layout.setSpacing(10)

        # Filtre Butonları
        self.filter_btns = []
        filters = [("Tümü", "ALL"), ("🚨 Gecikenler", "DELAYED"), ("⏳ Bekleyenler", "PENDING"), ("✅ Teslim Edilenler", "DELIVERED")]
        for label, f_type in filters:
            btn = QPushButton(label)
            btn.setProperty("class", "btn-secondary")
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(lambda checked=False, t=f_type: self.filter_orders(t))
            self.filter_btns.append(btn)
            f_layout.addWidget(btn)

        f_layout.addStretch()

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("🔍 Müşteri adı veya sipariş no ara...")
        self.search_input.setStyleSheet("""
            QLineEdit {
                background: #11151e;
                color: #ffffff;
                border: 1px solid #252d3d;
                border-radius: 8px;
                padding: 7px 14px;
                font-size: 12px;
            }
            QLineEdit:focus {
                border-color: #f59e0b;
            }
        """)
        self.search_input.setFixedWidth(260)
        self.search_input.textChanged.connect(self._on_search)
        f_layout.addWidget(self.search_input)

        layout.addWidget(filter_card)

        # 3. Sipariş Tablosu
        table_card = QFrame()
        table_card.setProperty("class", "dark-card")
        t_layout = QVBoxLayout(table_card)
        t_layout.setContentsMargins(14, 14, 14, 14)

        self.table = QTableWidget()
        self.table.setColumnCount(8)
        self.table.setHorizontalHeaderLabels([
            "Sipariş No", "Müşteri Adı", "Ürün Kodu",
            "Sipariş Adedi", "Sevk Edilen", "Termin Tarihi",
            "İlerleme", "Durum"
        ])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.setStyleSheet("""
            QTableWidget {
                font-size: 12px;
                color: #ffffff;
            }
            QTableWidget::item {
                padding: 6px;
                color: #ffffff;
            }
        """)
        t_layout.addWidget(self.table)
        layout.addWidget(table_card)

    def load_orders(self):
        db = SessionLocal()
        try:
            records = db.query(OrderRecord).order_by(OrderRecord.planned_delivery_date.asc()).all()
            self.all_orders = []
            for r in records:
                self.all_orders.append({
                    "order_no": r.order_no,
                    "customer_name": r.customer_name or "Müşteri",
                    "product_code": r.product_code,
                    "order_qty": int(r.order_qty),
                    "delivered_qty": int(r.delivered_qty or 0),
                    "delivery_date": str(r.planned_delivery_date),
                    "status": r.status
                })
            self.display_orders(self.all_orders)
        finally:
            db.close()

    def display_orders(self, orders: List[Dict[str, Any]]):
        self.table.setRowCount(len(orders))
        for row, o in enumerate(orders):
            item_no = QTableWidgetItem(o["order_no"])
            item_no.setForeground(QColor("#ffffff"))
            self.table.setItem(row, 0, item_no)
            
            cust_item = QTableWidgetItem(o["customer_name"])
            cust_item.setForeground(QColor("#ffffff"))
            self.table.setItem(row, 1, cust_item)

            prod_item = QTableWidgetItem(o["product_code"])
            prod_item.setForeground(QColor("#94a3b8"))
            self.table.setItem(row, 2, prod_item)

            qty_item = QTableWidgetItem(f"{o['order_qty']:,}")
            qty_item.setForeground(QColor("#ffffff"))
            self.table.setItem(row, 3, qty_item)

            del_item = QTableWidgetItem(f"{o['delivered_qty']:,}")
            del_item.setForeground(QColor("#38bdf8"))
            self.table.setItem(row, 4, del_item)

            date_item = QTableWidgetItem(o["delivery_date"])
            date_item.setForeground(QColor("#ffffff"))
            self.table.setItem(row, 5, date_item)

            # İlerleme Çubuğu
            pct = int((o["delivered_qty"] / o["order_qty"] * 100)) if o["order_qty"] > 0 else 0
            bar = QProgressBar()
            bar.setRange(0, 100)
            bar.setValue(min(100, pct))
            bar.setTextVisible(True)
            bar.setFormat(f"%{pct}")
            bar.setStyleSheet("""
                QProgressBar {
                    border: none;
                    background: #0d1117;
                    border-radius: 4px;
                    text-align: center;
                    font-size: 10px;
                    font-weight: 700;
                    color: #ffffff;
                    height: 14px;
                }
                QProgressBar::chunk {
                    background-color: #38bdf8;
                    border-radius: 4px;
                }
            """)
            self.table.setCellWidget(row, 6, bar)

            # Durum
            status_map = {
                "DELAYED": ("🚨 Gecikti", "#f87171"),
                "DELIVERED": ("✅ Teslim Edildi", "#34d399"),
                "PENDING": ("⏳ Bekliyor", "#fbbf24")
            }
            txt, col = status_map.get(o["status"], ("Hazır", "#38bdf8"))
            st_item = QTableWidgetItem(txt)
            st_item.setForeground(QColor(col))
            self.table.setItem(row, 7, st_item)

    def filter_orders(self, filter_type: str):
        if filter_type == "ALL":
            self.display_orders(self.all_orders)
        else:
            filtered = [o for o in self.all_orders if o["status"] == filter_type]
            self.display_orders(filtered)

    def _on_search(self, query: str):
        q = query.lower().strip()
        if not q:
            self.display_orders(self.all_orders)
            return
        filtered = [
            o for o in self.all_orders
            if q in o["customer_name"].lower() or q in o["order_no"].lower() or q in o["product_code"].lower()
        ]
        self.display_orders(filtered)
