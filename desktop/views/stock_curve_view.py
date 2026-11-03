"""
Sabah Brifingi AI — Ürün ve Hammadde Stok Durum Eğrisi Detay Ekranı (Koyu Tema)
Hammadde tüketim projeksiyonları, emniyet stoku tükenme riskleri ve spline eğrileri.
"""

from datetime import date
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QFrame,
    QTableWidget, QTableWidgetItem, QHeaderView
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QPainter, QColor, QPen, QFont
from PySide6.QtCharts import (
    QChart, QChartView, QSplineSeries, QValueAxis
)
from desktop.data_service import DataService
from desktop.theme import AMBER_ACCENT, COLOR_GREEN, COLOR_CYAN

class StockCurveView(QWidget):
    def __init__(self, current_date: date, parent=None):
        super().__init__(parent)
        self.current_date = current_date
        self._init_ui()
        self.refresh_data(self.current_date)

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 10, 14, 14)
        layout.setSpacing(14)

        # 1. Başlık ve KPI Özet Kartları
        top_kpi_row = QHBoxLayout()
        top_kpi_row.setSpacing(12)

        kpis = [
            ("Mevcut Hammadde", "45.200 Kg", "#34d399", "Emniyet Eşiği: 28.000 Kg"),
            ("Mamul Stok Seviyesi", "88.400 Adet", "#38bdf8", "Hazır ve sevk bekleyen"),
            ("Tahmini Tükenme", "14.2 Gün", "#fbbf24", "Mevcut tüketim hızıyla"),
            ("Yoldaki Sevkiyat", "15.000 Kg", "#c084fc", "23 Ekim teslim beklenen")
        ]

        for title, val, col, sub in kpis:
            card = QFrame()
            card.setProperty("class", "dark-card")
            c_lay = QVBoxLayout(card)
            c_lay.setContentsMargins(16, 14, 16, 14)
            c_lay.setSpacing(4)

            t = QLabel(title)
            t.setStyleSheet("font-size: 11px; font-weight: 700; color: #94a3b8;")
            v = QLabel(val)
            v.setStyleSheet(f"font-size: 20px; font-weight: 900; color: {col};")
            s = QLabel(sub)
            s.setStyleSheet("font-size: 10px; color: #64748b;")

            c_lay.addWidget(t)
            c_lay.addWidget(v)
            c_lay.addWidget(s)
            top_kpi_row.addWidget(card)

        layout.addLayout(top_kpi_row)

        # 2. Büyük Spline Eğri Grafiği
        chart_card = QFrame()
        chart_card.setProperty("class", "dark-card")
        c_layout = QVBoxLayout(chart_card)
        c_layout.setContentsMargins(18, 16, 18, 16)

        c_title = QLabel("Ürün Çıktısı vs Hammadde Tüketim & Stok Eğrisi")
        c_title.setProperty("class", "card-title-light")
        c_layout.addWidget(c_title)

        self.chart = QChart()
        self.chart.setBackgroundVisible(False)
        self.chart.legend().setVisible(True)
        self.chart.legend().setAlignment(Qt.AlignBottom)
        self.chart.legend().setLabelColor(QColor("#cbd5e1"))
        self.chart.legend().setFont(QFont("Segoe UI", 9))

        self.chart_view = QChartView(self.chart)
        self.chart_view.setRenderHint(QPainter.Antialiasing)
        self.chart_view.setFixedHeight(240)
        self.chart_view.setStyleSheet("background: transparent;")
        c_layout.addWidget(self.chart_view)

        grid_pen = QPen(QColor("#252d3d"))
        grid_pen.setWidth(1)

        self.axis_x = QValueAxis()
        self.axis_x.setLabelsColor(QColor("#cbd5e1"))
        self.axis_x.setGridLinePen(grid_pen)
        self.axis_x.setLabelFormat("%d Gün")

        self.axis_y = QValueAxis()
        self.axis_y.setLabelsColor(QColor("#cbd5e1"))
        self.axis_y.setGridLinePen(grid_pen)
        self.axis_y.setLabelFormat("%d")

        self.chart.addAxis(self.axis_x, Qt.AlignBottom)
        self.chart.addAxis(self.axis_y, Qt.AlignLeft)

        layout.addWidget(chart_card)

        # 3. Hammadde Türleri Tablosu
        table_card = QFrame()
        table_card.setProperty("class", "dark-card")
        t_layout = QVBoxLayout(table_card)
        t_layout.setContentsMargins(18, 14, 18, 14)

        table_title = QLabel("Kritik Hammadde Kalemleri ve Stok Emniyet Durumu")
        table_title.setStyleSheet("font-size: 14px; font-weight: 800; color: #ffffff; margin-bottom: 6px;")
        t_layout.addWidget(table_title)

        self.table = QTableWidget()
        self.table.setColumnCount(5)
        self.table.setHorizontalHeaderLabels(["Hammadde Cinsi", "Depo Miktarı (Kg)", "Emniyet Eşiği (Kg)", "Günlük Tüketim (Kg)", "Risk Durumu"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.setFixedHeight(140)
        t_layout.addWidget(self.table)

        layout.addWidget(table_card)

    def refresh_data(self, target_date: date):
        self.current_date = target_date
        curve = DataService.get_product_stock_curve(num_days=14, end_date=target_date)

        self.chart.removeAllSeries()

        s_prod = QSplineSeries()
        s_prod.setName("Mamul Üretim Trendi (Adet)")
        pen1 = QPen(QColor(AMBER_ACCENT))
        pen1.setWidth(3)
        s_prod.setPen(pen1)

        s_mat = QSplineSeries()
        s_mat.setName("Hammadde Depo Stoku (Kg)")
        pen2 = QPen(QColor(COLOR_GREEN))
        pen2.setWidth(3)
        s_mat.setPen(pen2)

        s_safe = QSplineSeries()
        s_safe.setName("Kritik Emniyet Eşiği (Kg)")
        pen3 = QPen(QColor(COLOR_CYAN))
        pen3.setWidth(2)
        pen3.setStyle(Qt.DashLine)
        s_safe.setPen(pen3)

        prods = curve.get("product_outputs", [])
        mats = curve.get("raw_material_kg", [])
        safes = curve.get("safety_stock", [])

        min_val = 999999
        max_val = 0

        for i in range(len(prods)):
            x = i + 1
            s_prod.append(x, prods[i])
            s_mat.append(x, mats[i])
            s_safe.append(x, safes[i])
            min_val = min(min_val, prods[i], mats[i], safes[i])
            max_val = max(max_val, prods[i], mats[i], safes[i])

        self.chart.addSeries(s_prod)
        self.chart.addSeries(s_mat)
        self.chart.addSeries(s_safe)

        s_prod.attachAxis(self.axis_x)
        s_prod.attachAxis(self.axis_y)
        s_mat.attachAxis(self.axis_x)
        s_mat.attachAxis(self.axis_y)
        s_safe.attachAxis(self.axis_x)
        s_safe.attachAxis(self.axis_y)

        self.axis_x.setRange(1, max(2, len(prods)))
        self.axis_y.setRange(max(0, min_val * 0.8), max_val * 1.15)

        # Tablo verisi
        materials = [
            ("Polipropilen (PP) Granül - Siyah", "24.500", "15.000", "1.850", "GÜVENLİ", "#34d399"),
            ("Pirinç Çubuk Ø25 (CuZn39Pb3)", "8.200", "5.000", "640", "GÜVENLİ", "#34d399"),
            ("DKP Sac Rulo 1.5mm (Erdemir 6112)", "12.500", "8.000", "920", "GÜVENLİ", "#34d399"),
            ("Masterbatch Kırmızı Boya", "450", "600", "45", "KRİTİK (Sipariş Gerekli)", "#f87171")
        ]
        self.table.setRowCount(len(materials))
        for r_idx, (name, qty, safe, cons, stat, col) in enumerate(materials):
            self.table.setItem(r_idx, 0, QTableWidgetItem(name))
            self.table.setItem(r_idx, 1, QTableWidgetItem(qty))
            self.table.setItem(r_idx, 2, QTableWidgetItem(safe))
            self.table.setItem(r_idx, 3, QTableWidgetItem(cons))
            st_item = QTableWidgetItem(stat)
            st_item.setForeground(QColor(col))
            self.table.setItem(r_idx, 4, st_item)
