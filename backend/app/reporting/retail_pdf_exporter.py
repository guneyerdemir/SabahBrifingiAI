"""
SabahBrifingiAI Retail Edition — A4 Yönetici Brifingi PDF Üretici
ReportLab kullanarak Türkçe karakter destekli, renk kodlu, çift kârlılık tablolu
ve yönetici odaklı şık bir A4 PDF dokümanı oluşturur.
"""

import os
from pathlib import Path
from decimal import Decimal
from typing import Dict, Any, Optional

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import cm
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, KeepTogether, HRFlowable
)
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

from backend.app.core.config import settings

# 1. Türkçe Font Kaydı
def register_turkish_fonts():
    # Windows sistem fontları kontrolü
    font_paths = [
        Path("C:/Windows/Fonts/arial.ttf"),
        Path("C:/Windows/Fonts/calibri.ttf"),
        Path("C:/Windows/Fonts/segoeui.ttf")
    ]
    for fp in font_paths:
        if fp.exists():
            try:
                pdfmetrics.registerFont(TTFont("TurkishSans", str(fp)))
                pdfmetrics.registerFont(TTFont("TurkishSans-Bold", str(fp).replace(".ttf", "bd.ttf") if (fp.parent / (fp.stem + "bd.ttf")).exists() else str(fp)))
                return "TurkishSans"
            except Exception:
                continue
    return "Helvetica"

FONT_NAME = register_turkish_fonts()
FONT_BOLD = f"{FONT_NAME}-Bold" if FONT_NAME != "Helvetica" else "Helvetica-Bold"


class NumberedCanvas(object):
    """ReportLab iki geçişli sayfa numaralandırıcı."""
    pass


def export_retail_briefing_to_pdf(
    briefing: Dict[str, Any],
    ai_narrative: Optional[str] = None,
    output_path: Optional[Path] = None,
    tenant_name: str = "Gourmet Şarküteri A.Ş."
) -> Path:
    """Sabah Brifingi PDF çıktısını oluşturur ve dosya yolunu döner."""
    if ai_narrative is None:
        from backend.app.reporting.retail_ai_narrative import generate_internal_retail_nlg
        ai_narrative = generate_internal_retail_nlg(briefing)
    rep_date_str = briefing.get("report_date", "").replace("-", "")
    if output_path is None:
        reports_dir = settings.STORAGE_DIR / "pdf_reports"
        reports_dir.mkdir(parents=True, exist_ok=True)
        output_path = reports_dir / f"Retail_Sabah_Brifingi_{rep_date_str}.pdf"

    doc = SimpleDocTemplate(
        str(output_path),
        pagesize=A4,
        leftMargin=1.5 * cm,
        rightMargin=1.5 * cm,
        topMargin=1.2 * cm,
        bottomMargin=1.2 * cm
    )

    styles = getSampleStyleSheet()
    
    # Özel Stiller
    title_style = ParagraphStyle(
        "DocTitle", fontName=FONT_BOLD, fontSize=16, leading=20, textColor=colors.HexColor("#0F172A")
    )
    subtitle_style = ParagraphStyle(
        "DocSub", fontName=FONT_NAME, fontSize=9, leading=12, textColor=colors.HexColor("#64748B")
    )
    h2_style = ParagraphStyle(
        "SectionH2", fontName=FONT_BOLD, fontSize=11, leading=15, textColor=colors.HexColor("#1E293B"), spaceBefore=8, spaceAfter=4
    )
    body_style = ParagraphStyle(
        "BodyTextTR", fontName=FONT_NAME, fontSize=8.5, leading=11, textColor=colors.HexColor("#334155")
    )
    narrative_style = ParagraphStyle(
        "NarrativeStyle", fontName=FONT_NAME, fontSize=8.5, leading=12, textColor=colors.HexColor("#0F172A")
    )
    table_cell_style = ParagraphStyle(
        "TableCell", fontName=FONT_NAME, fontSize=7.5, leading=9.5, textColor=colors.HexColor("#1E293B")
    )
    table_cell_bold = ParagraphStyle(
        "TableCellB", fontName=FONT_BOLD, fontSize=7.5, leading=9.5, textColor=colors.HexColor("#0F172A")
    )

    story = []

    # 1. Başlık & Künye
    rep_date = briefing.get("report_date", "")
    gen_time = briefing.get("generated_at", "").split("T")[1][:5] if "T" in briefing.get("generated_at", "") else ""
    story.append(Paragraph(f"SABAH YÖNETİCİ BRİFİNGİ — RETAIL EDITION", title_style))
    story.append(Paragraph(f"İşletme: <b>{tenant_name}</b> | Rapor Tarihi: <b>{rep_date}</b> | Üretim Saati: <b>{gen_time} UTC</b>", subtitle_style))
    story.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor("#3B82F6"), spaceAfter=8, spaceBefore=4))

    # 2. Yönetici Özeti (AI Narrative)
    story.append(Paragraph("GENEL YÖNETİM DEĞERLENDİRMESİ", h2_style))
    narrative_p = Paragraph(ai_narrative.replace("\n\n", "<br/><br/>"), narrative_style)
    narrative_table = Table([[narrative_p]], colWidths=[18 * cm])
    narrative_table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,-1), colors.HexColor("#F8FAFC")),
        ('BOX', (0,0), (-1,-1), 1, colors.HexColor("#E2E8F0")),
        ('TOPPADDING', (0,0), (-1,-1), 6),
        ('BOTTOMPADDING', (0,0), (-1,-1), 6),
        ('LEFTPADDING', (0,0), (-1,-1), 8),
        ('RIGHTPADDING', (0,0), (-1,-1), 8),
    ]))
    story.append(narrative_table)
    story.append(Spacer(1, 8))

    # 3. Çift Kârlılık Özet Tablosu
    chain = briefing.get("chain_summary", {})
    gross = chain.get("gross_turnover", Decimal("0.00"))
    net = chain.get("net_sales_ex_vat", Decimal("0.00"))
    s_profit = chain.get("sales_gross_profit", Decimal("0.00"))
    s_margin = chain.get("sales_gross_margin_pct", Decimal("0.00"))
    spoilage = chain.get("direct_spoilage_cost", Decimal("0.00"))
    spoilage_rate = chain.get("direct_spoilage_rate_pct", Decimal("0.00"))
    op_profit = chain.get("operational_gross_profit", Decimal("0.00"))
    op_margin = chain.get("operational_gross_margin_pct", Decimal("0.00"))

    story.append(Paragraph("ZİNCİR KÂRLILIK VE FİRE GÖSTERGELERİ", h2_style))
    kpi_data = [
        [
            Paragraph("<b>Günlük Brüt Ciro</b>", table_cell_style),
            Paragraph(f"<b>{gross:,.2f} TL</b>", table_cell_bold),
            Paragraph("<b>1. Satış Brüt Kârı</b>", table_cell_style),
            Paragraph(f"<font color='#059669'><b>{s_profit:,.2f} TL (%{s_margin:.1f})</b></font>", table_cell_bold),
        ],
        [
            Paragraph("<b>Net Satış (KDV Hariç)</b>", table_cell_style),
            Paragraph(f"<b>{net:,.2f} TL</b>", table_cell_bold),
            Paragraph("<b>Doğrudan Tezgâh Firesi</b>", table_cell_style),
            Paragraph(f"<font color='#DC2626'><b>{spoilage:,.2f} TL (%{spoilage_rate:.1f})</b></font>", table_cell_bold),
        ],
        [
            Paragraph("<b>Satış Belgesi Sayısı</b>", table_cell_style),
            Paragraph(f"<b>{chain.get('receipt_count', 0):,}</b>", table_cell_bold),
            Paragraph("<b>2. Operasyonel Brüt Kâr</b>", table_cell_style),
            Paragraph(f"<font color='#2563EB'><b>{op_profit:,.2f} TL (%{op_margin:.1f})</b></font>", table_cell_bold),
        ]
    ]
    kpi_table = Table(kpi_data, colWidths=[4.5 * cm, 4.5 * cm, 4.5 * cm, 4.5 * cm])
    kpi_table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,-1), colors.HexColor("#FFFFFF")),
        ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor("#CBD5E1")),
        ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
        ('TOPPADDING', (0,0), (-1,-1), 4),
        ('BOTTOMPADDING', (0,0), (-1,-1), 4),
    ]))
    story.append(kpi_table)
    story.append(Spacer(1, 8))

    # 4. Şube Karşılaştırma Matrisi
    branches = briefing.get("branches", [])
    if branches:
        story.append(Paragraph("ŞUBE PERFORMANS KARŞILAŞTIRMASI", h2_style))
        b_headers = [
            Paragraph("<b>Şube Adı</b>", table_cell_bold),
            Paragraph("<b>İşlem</b>", table_cell_bold),
            Paragraph("<b>Ciro (TL)</b>", table_cell_bold),
            Paragraph("<b>Hedef %</b>", table_cell_bold),
            Paragraph("<b>Satış Kârı</b>", table_cell_bold),
            Paragraph("<b>Satış Marjı</b>", table_cell_bold),
            Paragraph("<b>Fire Tutarı</b>", table_cell_bold),
            Paragraph("<b>Operasyonel Kâr</b>", table_cell_bold),
        ]
        b_rows = [b_headers]
        for b in branches:
            b_rows.append([
                Paragraph(b["branch_name"], table_cell_style),
                Paragraph(str(b["receipt_count"]), table_cell_style),
                Paragraph(f"{b['gross_turnover']:,.2f}", table_cell_style),
                Paragraph(f"%{b['attainment_pct']:.1f}", table_cell_style),
                Paragraph(f"{b['sales_gross_profit']:,.2f}", table_cell_style),
                Paragraph(f"%{b['sales_gross_margin_pct']:.1f}", table_cell_style),
                Paragraph(f"{b['direct_spoilage_cost']:,.2f}", table_cell_style),
                Paragraph(f"<b>{b['operational_gross_profit']:,.2f}</b>", table_cell_bold),
            ])
        b_table = Table(b_rows, colWidths=[3.2*cm, 1.2*cm, 2.5*cm, 1.8*cm, 2.3*cm, 1.8*cm, 2.2*cm, 3.0*cm])
        b_table.setStyle(TableStyle([
            ('BACKGROUND', (0,0), (-1,0), colors.HexColor("#F1F5F9")),
            ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor("#CBD5E1")),
            ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
            ('TOPPADDING', (0,0), (-1,-1), 3),
            ('BOTTOMPADDING', (0,0), (-1,-1), 3),
        ]))
        story.append(b_table)
        story.append(Spacer(1, 8))

    # 5. Kritik SKT Riskleri
    skt_alerts = briefing.get("skt_alerts", [])[:5]
    if skt_alerts:
        story.append(Paragraph("KRİTİK SKT VE BOZULMA RİSKLERİ (<7 GÜN)", h2_style))
        skt_headers = [
            Paragraph("<b>Parti Kodu</b>", table_cell_bold),
            Paragraph("<b>Şube</b>", table_cell_bold),
            Paragraph("<b>Ürün</b>", table_cell_bold),
            Paragraph("<b>Miktar</b>", table_cell_bold),
            Paragraph("<b>SKT</b>", table_cell_bold),
            Paragraph("<b>Kalan Gün</b>", table_cell_bold),
            Paragraph("<b>Risk (TL)</b>", table_cell_bold),
        ]
        s_rows = [skt_headers]
        for s in skt_alerts:
            color_val = "#DC2626" if s["days_left"] <= 3 else "#D97706"
            s_rows.append([
                Paragraph(s["batch_code"], table_cell_style),
                Paragraph(s["branch_name"], table_cell_style),
                Paragraph(s["product_name"], table_cell_style),
                Paragraph(f"{s['current_quantity']:.2f}", table_cell_style),
                Paragraph(s["expiration_date"], table_cell_style),
                Paragraph(f"<font color='{color_val}'><b>{s['days_left']} Gün</b></font>", table_cell_style),
                Paragraph(f"{s['total_risk_tl']:,.2f}", table_cell_style),
            ])
        s_table = Table(s_rows, colWidths=[2.5*cm, 2.5*cm, 5.0*cm, 1.8*cm, 2.0*cm, 1.8*cm, 2.4*cm])
        s_table.setStyle(TableStyle([
            ('BACKGROUND', (0,0), (-1,0), colors.HexColor("#FEF2F2")),
            ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor("#FCA5A5")),
            ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
            ('TOPPADDING', (0,0), (-1,-1), 3),
            ('BOTTOMPADDING', (0,0), (-1,-1), 3),
        ]))
        story.append(s_table)
        story.append(Spacer(1, 8))

    # 6. Öncelikli Aksiyon Listesi
    actions = briefing.get("prioritized_actions", [])[:4]
    if actions:
        story.append(Paragraph("ÖNCELİKLİ YÖNETİCİ AKSİYON LİSTESİ", h2_style))
        a_headers = [
            Paragraph("<b>Öncelik</b>", table_cell_bold),
            Paragraph("<b>Konu & İlgili Birim</b>", table_cell_bold),
            Paragraph("<b>Sorumlu</b>", table_cell_bold),
            Paragraph("<b>Önerilen Aksiyon</b>", table_cell_bold),
        ]
        a_rows = [a_headers]
        for a in actions:
            p_color = "#DC2626" if "P1" in a["priority"] else "#D97706"
            a_rows.append([
                Paragraph(f"<font color='{p_color}'><b>{a['priority']}</b></font>", table_cell_style),
                Paragraph(f"<b>{a['title']}</b><br/>{a['affected_entity']}", table_cell_style),
                Paragraph(a["responsible_role"], table_cell_style),
                Paragraph(a["action"], table_cell_style),
            ])
        a_table = Table(a_rows, colWidths=[2.0*cm, 5.5*cm, 3.5*cm, 7.0*cm])
        a_table.setStyle(TableStyle([
            ('BACKGROUND', (0,0), (-1,0), colors.HexColor("#F8FAFC")),
            ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor("#CBD5E1")),
            ('VALIGN', (0,0), (-1,-1), 'TOP'),
            ('TOPPADDING', (0,0), (-1,-1), 4),
            ('BOTTOMPADDING', (0,0), (-1,-1), 4),
        ]))
        story.append(a_table)

    # Dipnot
    story.append(Spacer(1, 10))
    story.append(Paragraph(
        "<i>* Not: Bu rapor işletme içi yönetim ve operasyonel karar destek dokümanıdır; resmi mali fatura veya vergi beyannamesi niteliği taşımaz.</i>",
        subtitle_style
    ))

    # PDF Oluştur
    doc.build(story)
    return output_path
