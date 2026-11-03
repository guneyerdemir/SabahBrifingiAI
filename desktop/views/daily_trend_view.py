"""
Sabah Brifingi AI — Gün Gün Gerçekleşen Hedef Detay Ekranı (Koyu Tema)
14 günlük üretim vs hedef analitiği, sapma oranları ve yüksek kontrastlı döküm tablosu.
"""

from datetime import date
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QFrame,
    QTableWidget, QTableWidgetItem, QHeaderView
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QPainter, QColor, QPen, QFont
from PySide6.QtCharts import (
    QChart, QChartView, QBarSeries, QBarSet, QBarCategoryAxis, QValueAxis
)
from desktop.data_service import DataService
from desktop.theme import AMBER_ACCENT, COLOR_CYAN

class DailyTrendView(QWidget):
    def __init__(self, current_date: date, parent=None):
        super().__init__(parent)
        self.current_date = current_date
        self._init_ui()
        self.refresh_data(self.current_date)

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 10, 14, 14)
        layout.setSpacing(14)

        # 1. Başlık Kartı
        header_card = QFrame()
        header_card.setProperty("class", "dark-card")
        h_layout = QHBoxLayout(header_card)
        h_layout.setContentsMargins(18, 14, 18, 14)

        info_box = QVBoxLayout()
        info_box.setSpacing(2)
        t_lbl = QLabel("📊 Gün Gün Gerçekleşen Hedef Analizi (14 Günlük Trend)")
        t_lbl.setStyleSheet("font-size: 16px; font-weight: 800; color: #ffffff;")
        s_lbl = QLabel("Planlanan üretim hedefleri ile gerçekleşen adetlerin günlük sapma analizi")
        s_lbl.setStyleSheet("font-size: 12px; color: #94a3b8;")
        info_box.addWidget(t_lbl)
        info_box.addWidget(s_lbl)
        h_layout.addLayout(info_box)
        h_layout.addStretch()

        self.kpi_avg = QLabel("Ortalama Ulaşma: %91.4")
        self.kpi_avg.setStyleSheet("background: #1e293b; color: #38bdf8; border: 1px solid #334155; padding: 8px 16px; border-radius: 8px; font-weight: 800; font-size: 13px;")
        h_layout.addWidget(self.kpi_avg)
        layout.addWidget(header_card)

        # 2. Büyük Grafik Kartı
        chart_card = QFrame()
        chart_card.setProperty("class", "dark-card")
        c_layout = QVBoxLayout(chart_card)
        c_layout.setContentsMargins(18, 16, 18, 16)

        self.chart = QChart()
        self.chart.setBackgroundVisible(False)
        self.chart.legend().setVisible(True)
        self.chart.legend().setAlignment(Qt.AlignBottom)
        self.chart.legend().setLabelColor(QColor("#cbd5e1"))
        self.chart.legend().setFont(QFont("Segoe UI", 9))

        self.chart_view = QChartView(self.chart)
        self.chart_view.setRenderHint(QPainter.Antialiasing)
        self.chart_view.setFixedHeight(260)
        self.chart_view.setStyleSheet("background: transparent;")
        c_layout.addWidget(self.chart_view)

        grid_pen = QPen(QColor("#252d3d"))
        grid_pen.setWidth(1)

        self.axis_x = QBarCategoryAxis()
        self.axis_x.setLabelsColor(QColor("#cbd5e1"))
        self.axis_x.setGridLinePen(grid_pen)

        self.axis_y = QValueAxis()
        self.axis_y.setLabelsColor(QColor("#cbd5e1"))
        self.axis_y.setGridLinePen(grid_pen)
        self.axis_y.setLabelFormat("%d")

        self.chart.addAxis(self.axis_x, Qt.AlignBottom)
        self.chart.addAxis(self.axis_y, Qt.AlignLeft)

        layout.addWidget(chart_card)

        # 3. Günlük Döküm Tablosu
        table_card = QFrame()
        table_card.setProperty("class", "dark-card")
        t_layout = QVBoxLayout(table_card)
        t_layout.setContentsMargins(18, 14, 18, 14)

        table_title = QLabel("Günlük Üretim ve Fire Detay Dökümü")
        table_title.setStyleSheet("font-size: 14px; font-weight: 800; color: #ffffff; margin-bottom: 6px;")
        t_layout.addWidget(table_title)

        self.table = QTableWidget()
        self.table.setColumnCount(6)
        self.table.setHorizontalHeaderLabels(["Tarih", "Hedeflenen Adet", "Gerçekleşen Adet", "Fire Adedi", "Gerçekleşme %", "Durum"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.setFixedHeight(180)
        t_layout.addWidget(self.table)

        layout.addWidget(table_card)

    def refresh_data(self, target_date: date):
        self.current_date = target_date
        trend_data = DataService.get_daily_trend_series(num_days=14, end_date=target_date)

        # Grafik güncelle
        self.chart.removeAllSeries()
        categories = [item["label"] for item in trend_data]
        self.axis_x.setCategories(categories)

        set_planned = QBarSet("Planlanan Hedef")
        set_planned.setColor(QColor(AMBER_ACCENT))
        set_planned.setBorderColor(QColor(AMBER_ACCENT))

        set_actual = QBarSet("Gerçekleşen Üretim")
        set_actual.setColor(QColor(COLOR_CYAN))
        set_actual.setBorderColor(QColor(COLOR_CYAN))

        max_val = 1000
        total_p = 0
        total_a = 0

        for item in trend_data:
            p = item["planned"]
            a = item["actual"]
            set_planned.append(p)
            set_actual.append(a)
            max_val = max(max_val, p, a)
            total_p += p
            total_a += a

        series = QBarSeries()
        series.append(set_planned)
        series.append(set_actual)
        self.chart.addSeries(series)
        series.attachAxis(self.axis_x)
        series.attachAxis(self.axis_y)
        self.axis_y.setRange(0, max_val * 1.15)

        avg_pct = (total_a / total_p * 100) if total_p > 0 else 0
        self.kpi_avg.setText(f"14 Günlük Ortalama: %{avg_pct:.1f}")

        # Tablo güncelle
        self.table.setRowCount(len(trend_data))
        for row_idx, item in enumerate(reversed(trend_data)):
            pct = item["attainment_pct"]
            status_txt = "Hedef Aşıldı" if pct >= 100 else ("Normal" if pct >= 90 else "Hedef Gerisinde")
            status_color = "#34d399" if pct >= 90 else ("#fbbf24" if pct >= 80 else "#f87171")

            self.table.setItem(row_idx, 0, QTableWidgetItem(item["date"].strftime("%Y-%m-%d (%A)")))
            self.table.setItem(row_idx, 1, QTableWidgetItem(f"{int(item['planned']):,}"))
            self.table.setItem(row_idx, 2, QTableWidgetItem(f"{int(item['actual']):,}"))
            self.table.setItem(row_idx, 3, QTableWidgetItem(f"{int(item['scrap']):,}"))
            
            pct_item = QTableWidgetItem(f"%{pct:.1f}")
            pct_item.setForeground(QColor(status_color))
            self.table.setItem(row_idx, 4, pct_item)

            st_item = QTableWidgetItem(status_txt)
            st_item.setForeground(QColor(status_color))
            self.table.setItem(row_idx, 5, st_item)
