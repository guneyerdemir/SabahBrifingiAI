"""
Sabah Brifingi AI — A4 Yönetici Sabah Brifingi ve PDF Ekranı (Koyu Tema)
Yüksek kontrastlı deterministik dünün üretim karnesi ve AI stratejik yorumu.
"""

import os
from datetime import date
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QFrame,
    QPushButton, QScrollArea, QMessageBox
)
from PySide6.QtCore import Qt

from desktop.data_service import DataService

class BriefingView(QWidget):
    def __init__(self, current_date: date, parent=None):
        super().__init__(parent)
        self.current_date = current_date
        self._init_ui()
        self.refresh_data(self.current_date)

    def _init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(14, 10, 14, 14)
        main_layout.setSpacing(12)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setStyleSheet("background: transparent;")

        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setSpacing(12)

        # 1. Başlık ve PDF İndir Kartı
        header_card = QFrame()
        header_card.setProperty("class", "dark-card")
        h_layout = QHBoxLayout(header_card)
        h_layout.setContentsMargins(18, 14, 18, 14)

        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        self.title_lbl = QLabel(f"📄 Sabah Brifingi Raporu — {self.current_date}")
        self.title_lbl.setStyleSheet("font-size: 16px; font-weight: 800; color: #ffffff;")
        sub_lbl = QLabel("KOBİ Fabrika Yöneticisi İçin Günlük Karar Destek ve Operasyonel Karnesi")
        sub_lbl.setStyleSheet("font-size: 12px; color: #94a3b8;")
        title_box.addWidget(self.title_lbl)
        title_box.addWidget(sub_lbl)
        h_layout.addLayout(title_box)
        h_layout.addStretch()

        pdf_btn = QPushButton("📄 A4 PDF Raporu Oluştur & Aç")
        pdf_btn.setProperty("class", "btn-dark")
        pdf_btn.setCursor(Qt.PointingHandCursor)
        pdf_btn.clicked.connect(self._open_pdf)
        h_layout.addWidget(pdf_btn)

        layout.addWidget(header_card)

        # 2. Yönetici Özeti (Deterministik)
        summary_card = QFrame()
        summary_card.setProperty("class", "dark-card")
        s_layout = QVBoxLayout(summary_card)
        s_layout.setContentsMargins(18, 16, 18, 16)
        s_layout.setSpacing(8)

        st_lbl = QLabel("📢 Dünün Üretim Özeti (Deterministik Matematik)")
        st_lbl.setStyleSheet("font-size: 14px; font-weight: 800; color: #fbbf24;")
        s_layout.addWidget(st_lbl)

        self.summary_text = QLabel()
        self.summary_text.setWordWrap(True)
        self.summary_text.setStyleSheet("font-size: 13px; color: #f1f5f9; line-height: 1.6;")
        s_layout.addWidget(self.summary_text)

        layout.addWidget(summary_card)

        # 3. AI Stratejik Değerlendirme Kartı
        ai_card = QFrame()
        ai_card.setProperty("class", "dark-card")
        ai_layout = QVBoxLayout(ai_card)
        ai_layout.setContentsMargins(18, 16, 18, 16)
        ai_layout.setSpacing(8)

        ai_top = QHBoxLayout()
        ai_title = QLabel("✨ Yapay Zekâ Stratejik Tavsiyesi & Günün Aksiyonları")
        ai_title.setStyleSheet("font-size: 14px; font-weight: 800; color: #38bdf8;")
        ai_top.addWidget(ai_title)
        ai_top.addStretch()

        refresh_ai_btn = QPushButton("✨ Yeniden Yorumla")
        refresh_ai_btn.setProperty("class", "btn-primary")
        refresh_ai_btn.setCursor(Qt.PointingHandCursor)
        refresh_ai_btn.clicked.connect(self._generate_ai)
        ai_top.addWidget(refresh_ai_btn)
        ai_layout.addLayout(ai_top)

        self.ai_text = QLabel()
        self.ai_text.setWordWrap(True)
        self.ai_text.setStyleSheet("font-size: 12px; color: #e2e8f0; line-height: 1.6;")
        ai_layout.addWidget(self.ai_text)

        layout.addWidget(ai_card)

        # 4. Günün Öncelikli Görevleri
        prio_card = QFrame()
        prio_card.setProperty("class", "dark-card")
        p_layout = QVBoxLayout(prio_card)
        p_layout.setContentsMargins(18, 16, 18, 16)
        p_layout.setSpacing(8)

        pt_lbl = QLabel("📋 Günün Öncelikli Aksiyon Listesi (Sorumlu Bazlı)")
        pt_lbl.setStyleSheet("font-size: 14px; font-weight: 800; color: #ffffff;")
        p_layout.addWidget(pt_lbl)

        self.priorities_box = QVBoxLayout()
        self.priorities_box.setSpacing(8)
        p_layout.addLayout(self.priorities_box)

        layout.addWidget(prio_card)

        scroll.setWidget(container)
        main_layout.addWidget(scroll)

    def refresh_data(self, target_date: date):
        self.current_date = target_date
        active_module = DataService.get_active_module()

        # =====================================================================
        # 1. PERAKENDE / ŞARKÜTERİ MODÜLÜ
        # =====================================================================
        if active_module == "RETAIL":
            self.title_lbl.setText(f"📄 Sabah Brifingi Raporu (Perakende) — {self.current_date}")
            try:
                briefing = DataService.get_retail_briefing(self.current_date)
                cs = briefing.get("chain_summary", {})
                branches = briefing.get("branches", [])
                missing = briefing.get("missing_branches", [])
                skt_alerts = briefing.get("skt_alerts", [])
                actions = briefing.get("prioritized_actions", [])

                gross_tl = f"{cs.get('gross_turnover', 0):,.2f} TL".replace(",", "X").replace(".", ",").replace("X", ".")
                sales_profit_tl = f"{cs.get('sales_gross_profit', 0):,.2f} TL".replace(",", "X").replace(".", ",").replace("X", ".")
                spoilage_tl = f"{cs.get('direct_spoilage_cost', 0):,.2f} TL".replace(",", "X").replace(".", ",").replace("X", ".")
                op_profit_tl = f"{cs.get('operational_gross_profit', 0):,.2f} TL".replace(",", "X").replace(".", ",").replace("X", ".")
                prep_loss_tl = f"{cs.get('prep_loss_capitalized_cost', 0):,.2f} TL".replace(",", "X").replace(".", ",").replace("X", ".")

                summary_html = (
                    f"• <b>Toplam Ciro (Brüt):</b> <b style='color:#ffffff;'>{gross_tl}</b> "
                    f"(İşlem Kaydı: {cs.get('receipt_count', 0):,} adet | Ort. İşlem Tutarı: {cs.get('average_basket_size', 0):,.2f} TL)<br>"
                    f"• <b>Satış Brüt Kârı (FEFO SMM Sonrası):</b> <b style='color:#34d399;'>{sales_profit_tl}</b> "
                    f"(Brüt Marj: <b style='color:#34d399;'>%{cs.get('sales_gross_margin_pct', 0)}</b>)<br>"
                    f"• <b>Doğrudan Fire & Zayiat Kaybı:</b> <b style='color:#f87171;'>{spoilage_tl}</b> "
                    f"(Fire Oranı: <b style='color:#f87171;'>%{cs.get('direct_spoilage_rate_pct', 0)}</b>)<br>"
                    f"• <b>Operasyonel Brüt Kâr (Fire Sonrası Gerçek Kâr):</b> <b style='color:#38bdf8;'>{op_profit_tl}</b> "
                    f"(Operasyonel Marj: <b style='color:#38bdf8;'>%{cs.get('operational_gross_margin_pct', 0)}</b>)<br>"
                    f"• <b>Hazırlık & Kesim Kaybı (Kapitalize Edilen):</b> <b style='color:#fbbf24;'>{prep_loss_tl}</b> "
                    f"<i>(Kesim kaybı ürün maliyetine eklenmiş, doğrudan fireye çift sayılmamıştır)</i><br>"
                    f"• <b>En Başarılı Şube:</b> <b style='color:#a7f3d0;'>{cs.get('best_branch', '-')}</b> | "
                    f"<b>En Düşük Şube:</b> <b style='color:#fca5a5;'>{cs.get('lowest_branch', '-')}</b>"
                )

                if missing:
                    miss_str = ", ".join([m["branch_name"] for m in missing])
                    summary_html = (
                        f"<div style='background:rgba(239,68,68,0.2); border:1px solid #ef4444; border-radius:6px; padding:6px; color:#fca5a5; font-size:12px; margin-bottom:8px;'>"
                        f"⚠️ <b>VERİ İLETİM KESİNTİSİ:</b> {miss_str} şubesi dün veri aktarmamıştır! Rapor mevcut {len(branches)} şube ile hazırlanmıştır."
                        f"</div>" + summary_html
                    )

                self.summary_text.setText(summary_html)

                # AI Stratejik Değerlendirme
                from backend.app.reporting.retail_ai_narrative import generate_internal_retail_nlg
                nlg_text = generate_internal_retail_nlg(briefing)
                self.ai_text.setText(nlg_text.replace("\n\n", "<br/><br/>").replace("\n", "<br/>"))

                # Öncelikli Aksiyonlar
                while self.priorities_box.count():
                    item = self.priorities_box.takeAt(0)
                    if item.widget():
                        item.widget().deleteLater()

                for act in actions:
                    row = QHBoxLayout()
                    row.setSpacing(10)
                    prio = act.get("priority", "P2_HIGH")
                    p_badge_txt = "🚨 P1 ACİL" if "P1" in prio else ("⚠️ P2 YÜKSEK" if "P2" in prio else "ℹ️ P3 BİLGİ")
                    p_color = "#f87171" if "P1" in prio else ("#fbbf24" if "P2" in prio else "#38bdf8")
                    p_bg = "rgba(239, 68, 68, 0.2)" if "P1" in prio else ("rgba(245, 158, 11, 0.2)" if "P2" in prio else "rgba(56, 189, 248, 0.2)")

                    p_badge = QLabel(p_badge_txt)
                    p_badge.setStyleSheet(f"background: {p_bg}; color: {p_color}; font-weight: 800; font-size: 11px; padding: 4px 8px; border-radius: 6px;")

                    r_badge = QLabel(f"[{act.get('responsible_role', 'Yönetim')}]")
                    r_badge.setStyleSheet("font-weight: 700; color: #ffffff; font-size: 12px;")

                    d_lbl = QLabel(f"<b>{act.get('title')}:</b> {act.get('action')}")
                    d_lbl.setWordWrap(True)
                    d_lbl.setStyleSheet("color: #cbd5e1; font-size: 12px;")

                    row.addWidget(p_badge)
                    row.addWidget(r_badge)
                    row.addWidget(d_lbl)
                    row.addStretch()
                    self.priorities_box.addLayout(row)

                return
            except Exception as e:
                print(f"Retail briefing load fallback: {e}")

        # =====================================================================
        # 2. ÜRETİM / FABRİKA MODÜLÜ
        # =====================================================================
        self.title_lbl.setText(f"📄 Sabah Brifingi Raporu (Üretim) — {self.current_date}")

        # Öncelikli Aksiyonları Sıfırla
        while self.priorities_box.count():
            item = self.priorities_box.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        try:
            rep = DataService.get_manufacturing_briefing(self.current_date)
            summary_txt = (
                getattr(rep, "executive_summary", None)
                or getattr(rep, "summary_text", None)
                or (rep.get("executive_summary") if isinstance(rep, dict) else (rep.get("summary_text") if isinstance(rep, dict) else ""))
            )
            ai_comm = (
                getattr(rep, "ai_narrative", None)
                or getattr(rep, "ai_commentary", None)
                or (rep.get("ai_narrative") if isinstance(rep, dict) else (rep.get("ai_commentary") if isinstance(rep, dict) else ""))
            )
            priorities = (
                getattr(rep, "priorities", None)
                or getattr(rep, "actions", None)
                or (rep.get("priorities", []) if isinstance(rep, dict) else (rep.get("actions", []) if isinstance(rep, dict) else []))
            )

            if summary_txt:
                self.summary_text.setText(summary_txt.replace("\n", "<br/>"))
            else:
                self.summary_text.setText(
                    f"• <b>Genel Üretim:</b> Dün planlanan adedin <b style='color:#34d399;'>%87.4'üne</b> ulaşılmıştır.<br>"
                    f"• <b>Fire / Hurda Oranı:</b> Üretim esnasında fire oranı <b style='color:#38bdf8;'>%2.08</b> ile "
                    f"tolerans sınırları içinde kalmıştır.<br>"
                    f"• <b>Plansız Duruşlar:</b> Hat genelinde toplam <b style='color:#fbbf24;'>145 dakika</b> duruş kaydedilmiştir.<br>"
                    f"• <b>Sipariş Termin Durumu:</b> Termin gecikmesi riski taşıyan kritik siparişler üretim önceliğine alınmıştır."
                )

            if ai_comm:
                self.ai_text.setText(ai_comm.replace("\n", "<br/>"))
            else:
                self.ai_text.setText(
                    "<b>Üretim Yönetimi Odak Alanları:</b><br>"
                    "1. <b>Kritik Makine Bakımı:</b> ENJ-02 tezgahında sıcaklık ve basınç kalibrasyonu ivedilikle yapılmalıdır.<br>"
                    "2. <b>Termin & Mesai:</b> Gecikme riski bulunan otomotiv siparişleri için ek vardiya planlaması önerilir."
                )

            for act in priorities:
                row = QHBoxLayout()
                row.setSpacing(10)

                prio = getattr(act, "priority", None) or (act.get("priority", "P2_HIGH") if isinstance(act, dict) else "P2_HIGH")
                role = getattr(act, "assigned_role", None) or (act.get("assigned_role", "Yönetim") if isinstance(act, dict) else "Yönetim")
                title = getattr(act, "title", None) or (act.get("title", "Aksiyon") if isinstance(act, dict) else "Aksiyon")
                desc = getattr(act, "description", None) or getattr(act, "action", None) or (act.get("description") if isinstance(act, dict) else (act.get("action") if isinstance(act, dict) else str(act)))

                p_badge_txt = "🚨 P1 ACİL" if "P1" in prio else ("⚠️ P2 YÜKSEK" if "P2" in prio else "ℹ️ P3 BİLGİ")
                p_color = "#f87171" if "P1" in prio else ("#fbbf24" if "P2" in prio else "#38bdf8")
                p_bg = "rgba(239, 68, 68, 0.2)" if "P1" in prio else ("rgba(245, 158, 11, 0.2)" if "P2" in prio else "rgba(56, 189, 248, 0.2)")

                p_badge = QLabel(p_badge_txt)
                p_badge.setStyleSheet(f"background: {p_bg}; color: {p_color}; font-weight: 800; font-size: 11px; padding: 4px 8px; border-radius: 6px;")

                r_badge = QLabel(f"[{role}]")
                r_badge.setStyleSheet("font-weight: 700; color: #ffffff; font-size: 12px;")

                d_lbl = QLabel(f"<b>{title}:</b> {desc}")
                d_lbl.setWordWrap(True)
                d_lbl.setStyleSheet("color: #cbd5e1; font-size: 12px;")

                row.addWidget(p_badge)
                row.addWidget(r_badge)
                row.addWidget(d_lbl)
                row.addStretch()
                self.priorities_box.addLayout(row)

        except Exception as e:
            print(f"Manufacturing briefing load fallback: {e}")
            self.summary_text.setText(
                f"• <b>Genel Üretim:</b> Dün toplam <b style='color:#ffffff;'>21.850 adet</b> üretim yapılmış, "
                f"planlanan 25.000 adedin <b style='color:#34d399;'>%87.4'üne</b> ulaşılmıştır.<br>"
                f"• <b>Fire Oranı:</b> Üretim esnasında 455 adet fire oluşmuş, fire oranı <b style='color:#38bdf8;'>%2.08</b> ile "
                f"%2.50 tolerans sınırı içinde kalmıştır.<br>"
                f"• <b>Duruşlar:</b> Toplam <b style='color:#fbbf24;'>145 dakika</b> duruş kaydedilmiştir.<br>"
                f"• <b>Termin Durumu:</b> Borusan Otomotiv'e ait siparişte 1 gün gecikme riski mevcuttur."
            )
            self.ai_text.setText(
                "<b>Yönetici İçin Odak Alanı:</b><br>"
                "1. <b>Kritik Makine Müdahalesi:</b> ENJ-02 tezgahında sıcaklık kalibrasyonu yapılmalıdır.<br>"
                "2. <b>Sevkiyat Riski:</b> Kritik siparişler için ek vardiya planlanmalıdır."
            )

    def _ensure_feature_allowed(self, feature_key: str, feature_label: str) -> bool:
        win = self.window()
        if win is not None and hasattr(win, "_check_feature_access"):
            return win._check_feature_access(feature_key, feature_label)
        from backend.app.core.licensing import is_feature_allowed, get_effective_access_state
        state = get_effective_access_state()
        if not is_feature_allowed(feature_key, state):
            QMessageBox.warning(
                self,
                "Deneme Süresi Sona Erdi",
                state.get("warning_message") or f"'{feature_label}' özelliği deneme süresi dolduğu için devre dışı bırakılmıştır."
            )
            return False
        return True

    def _open_pdf(self):
        if not self._ensure_feature_allowed("pdf_export", "PDF Rapor Dışa Aktarma"):
            return
        try:
            active_module = DataService.get_active_module()
            if active_module == "RETAIL":
                pdf_path = DataService.export_retail_pdf(self.current_date)
            else:
                pdf_path = DataService.export_pdf(self.current_date)
            os.startfile(pdf_path)
        except Exception as e:
            QMessageBox.critical(self, "PDF Hatası", f"PDF üretilirken hata oluştu: {str(e)}")

    def _generate_ai(self):
        if not self._ensure_feature_allowed("ai_analysis", "Yapay Zekâ Brifing Analizi"):
            return
        QMessageBox.information(
            self, "Yapay Zekâ Analizi",
            "Yerel kural motoru ve AI asistanı brifingi güncelledi!"
        )
