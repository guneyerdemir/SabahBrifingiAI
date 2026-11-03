import os
from typing import Dict, Any
from pathlib import Path
import io
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

def generate_briefing_pdf_bytes(briefing_data: Dict[str, Any]) -> bytes:
    """PDF raporunu bellek içi bayt dizisi (bytes) olarak üretir."""
    buffer = io.BytesIO()
    export_briefing_to_pdf(briefing_data, buffer)
    return buffer.getvalue()

def setup_turkish_fonts():
    """
    Türkçe karakterleri (ş, Ş, ğ, Ğ, ı, İ, ö, Ö, ü, Ü, ç, Ç)
    sorunsuz görüntüleyebilmek için TrueType font kaydeder.
    """
    regular_font = "Helvetica"
    bold_font = "Helvetica-Bold"
    
    # Windows sistem fontları kontrolü
    windir = os.environ.get("WINDIR", "C:\\Windows")
    arial_path = Path(windir) / "Fonts" / "arial.ttf"
    arial_bold_path = Path(windir) / "Fonts" / "arialbd.ttf"
    
    try:
        if arial_path.exists():
            pdfmetrics.registerFont(TTFont("TurkishArial", str(arial_path)))
            regular_font = "TurkishArial"
        if arial_bold_path.exists():
            pdfmetrics.registerFont(TTFont("TurkishArialBold", str(arial_bold_path)))
            bold_font = "TurkishArialBold"
    except Exception as e:
        print(f"Font yükleme uyarısı: {e}")
        
    return regular_font, bold_font

def export_briefing_to_pdf(briefing_data: Dict[str, Any], output_path: str) -> str:
    """
    Sabah Brifingi Raporunu offline olarak profesyonel A4 PDF formatında kaydeder.
    Türkçe karakter desteği tam olarak sağlanmıştır.
    """
    doc = SimpleDocTemplate(
        output_path,
        pagesize=A4,
        rightMargin=36,
        leftMargin=36,
        topMargin=36,
        bottomMargin=36
    )
    
    regular_font, bold_font = setup_turkish_fonts()
    styles = getSampleStyleSheet()
    
    # Türkçe Karakter Destekli Özel Stiller
    title_style = ParagraphStyle(
        'DocTitle',
        parent=styles['Heading1'],
        fontName=bold_font,
        fontSize=18,
        leading=22,
        textColor=colors.HexColor('#1e293b')
    )
    
    section_style = ParagraphStyle(
        'SectionTitle',
        parent=styles['Heading2'],
        fontName=bold_font,
        fontSize=12,
        leading=16,
        textColor=colors.HexColor('#0f172a'),
        spaceBefore=12,
        spaceAfter=6
    )
    
    body_style = ParagraphStyle(
        'Body',
        parent=styles['Normal'],
        fontName=regular_font,
        fontSize=8.5,
        leading=12,
        textColor=colors.HexColor('#334155')
    )
    
    table_cell_style = ParagraphStyle(
        'TableCell',
        parent=styles['Normal'],
        fontName=regular_font,
        fontSize=8,
        leading=11,
        textColor=colors.HexColor('#1e293b')
    )

    table_cell_bold = ParagraphStyle(
        'TableCellBold',
        parent=styles['Normal'],
        fontName=bold_font,
        fontSize=8,
        leading=11,
        textColor=colors.HexColor('#1e293b')
    )

    summary_box_style = ParagraphStyle(
        'SummaryBox',
        parent=styles['Normal'],
        fontName=regular_font,
        fontSize=9,
        leading=14,
        textColor=colors.HexColor('#0f172a')
    )

    story = []
    
    # 1. Başlık ve Üst Bilgi
    report_title = briefing_data.get("title", "Sabah Brifingi")
    story.append(Paragraph(report_title, title_style))
    story.append(Paragraph(
        f"Rapor Tarihi: {briefing_data.get('report_date')} | Üretilme Zamanı: {briefing_data.get('generated_at', '')[:16]}", 
        body_style
    ))
    story.append(Spacer(1, 10))
    
    # 2. Yönetici Özeti Kutusu
    story.append(Paragraph("1. YÖNETİCİ SABAH BRİFİNGİ ÖZETİ", section_style))
    exec_text = briefing_data.get("executive_summary", "Özet bulunamadı.")
    exec_formatted = exec_text.replace("\n", "<br/>")
    summary_table = Table([[Paragraph(exec_formatted, summary_box_style)]], colWidths=[520])
    summary_table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,-1), colors.HexColor('#f1f5f9')),
        ('BOX', (0,0), (-1,-1), 1, colors.HexColor('#cbd5e1')),
        ('TOPPADDING', (0,0), (-1,-1), 8),
        ('BOTTOMPADDING', (0,0), (-1,-1), 8),
        ('LEFTPADDING', (0,0), (-1,-1), 10),
        ('RIGHTPADDING', (0,0), (-1,-1), 10),
    ]))
    story.append(summary_table)
    story.append(Spacer(1, 10))
    
    # 3. Temel KPI Tablosu
    story.append(Paragraph("2. TEMEL ÜRETİM VE OPERASYON GÖSTERGELERİ", section_style))
    kpi_data = [
        [
            Paragraph("<b>Metrik Adı</b>", table_cell_bold),
            Paragraph("<b>Gerçekleşen</b>", table_cell_bold),
            Paragraph("<b>Hedef</b>", table_cell_bold),
            Paragraph("<b>Sapma</b>", table_cell_bold),
            Paragraph("<b>Veri Durumu</b>", table_cell_bold)
        ]
    ]
    for k in briefing_data.get("kpis", []):
        val = f"{k.get('metric_value') if k.get('metric_value') is not None else '-'} {k.get('unit', '')}"
        tgt = f"{k.get('target_value') if k.get('target_value') is not None else '-'} {k.get('unit', '')}"
        dev = f"{k.get('deviation_value') if k.get('deviation_value') is not None else '-'}"
        kpi_data.append([
            Paragraph(k.get('metric_name', ''), table_cell_style),
            Paragraph(val, table_cell_style),
            Paragraph(tgt, table_cell_style),
            Paragraph(dev, table_cell_style),
            Paragraph(k.get('data_adequacy', ''), table_cell_style)
        ])
        
    kpi_table = Table(kpi_data, colWidths=[180, 85, 85, 85, 85])
    kpi_table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#e2e8f0')),
        ('FONTNAME', (0,0), (-1,-1), regular_font),
        ('ROWBACKGROUNDS', (0,1), (-1,-1), [colors.white, colors.HexColor('#f8fafc')]),
        ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor('#cbd5e1')),
        ('TOPPADDING', (0,0), (-1,-1), 4),
        ('BOTTOMPADDING', (0,0), (-1,-1), 4),
    ]))
    story.append(kpi_table)
    story.append(Spacer(1, 10))
    
    # 4. En Çok Duruşa Yol Açan Nedenler (Pareto)
    story.append(Paragraph("3. EN ÇOK SÜRE KAYBETTİREN DURUŞLAR (PARETO)", section_style))
    causes = briefing_data.get("downtime_section", {}).get("pareto_causes", [])[:5]
    if causes:
        cause_data = [
            [
                Paragraph("<b>Duruş Nedeni</b>", table_cell_bold),
                Paragraph("<b>Kategori</b>", table_cell_bold),
                Paragraph("<b>Süre (dk)</b>", table_cell_bold),
                Paragraph("<b>Pay (%)</b>", table_cell_bold),
                Paragraph("<b>Tekrar</b>", table_cell_bold)
            ]
        ]
        for c in causes:
            cause_data.append([
                Paragraph(c.get("reason", ""), table_cell_style),
                Paragraph(c.get("category", ""), table_cell_style),
                Paragraph(f"{c.get('total_duration_min')} dk", table_cell_style),
                Paragraph(f"%{c.get('percentage_of_total')}", table_cell_style),
                Paragraph(f"{c.get('frequency')} kez", table_cell_style)
            ])
        cause_table = Table(cause_data, colWidths=[180, 100, 80, 80, 80])
        cause_table.setStyle(TableStyle([
            ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#e2e8f0')),
            ('FONTNAME', (0,0), (-1,-1), regular_font),
            ('ROWBACKGROUNDS', (0,1), (-1,-1), [colors.white, colors.HexColor('#f8fafc')]),
            ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor('#cbd5e1')),
            ('TOPPADDING', (0,0), (-1,-1), 4),
            ('BOTTOMPADDING', (0,0), (-1,-1), 4),
        ]))
        story.append(cause_table)
    else:
        story.append(Paragraph("Kayıtlı duruş verisi bulunmuyor.", body_style))
    story.append(Spacer(1, 10))
    
    # 5. Bugünün Öncelikli Aksiyonları
    story.append(Paragraph("4. BUGÜNÜN ÖNCELİKLİ AKSİYONLARI VE TAKİP LİSTESİ", section_style))
    actions = briefing_data.get("priorities_section", [])
    if actions:
        action_data = [
            [
                Paragraph("<b>Öncelik</b>", table_cell_bold),
                Paragraph("<b>Aksiyon Başlığı</b>", table_cell_bold),
                Paragraph("<b>Sorumlu Rol</b>", table_cell_bold),
                Paragraph("<b>Detay ve Doğrulama</b>", table_cell_bold)
            ]
        ]
        for a in actions:
            prio = a.get("priority", "").replace("_", " ")
            desc_text = a.get("description", "")
            verif_text = f"<br/><font color='#059669'><b>Doğrulama:</b> {a.get('verification_method', '')}</font>" if a.get('verification_method') else ""
            action_data.append([
                Paragraph(f"<b>{prio}</b>", table_cell_style),
                Paragraph(f"<b>{a.get('title', '')}</b>", table_cell_style),
                Paragraph(a.get("assigned_role", ""), table_cell_style),
                Paragraph(f"{desc_text}{verif_text}", table_cell_style)
            ])
        action_table = Table(action_data, colWidths=[70, 140, 110, 200])
        action_table.setStyle(TableStyle([
            ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#e2e8f0')),
            ('FONTNAME', (0,0), (-1,-1), regular_font),
            ('ROWBACKGROUNDS', (0,1), (-1,-1), [colors.white, colors.HexColor('#f8fafc')]),
            ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor('#cbd5e1')),
            ('TOPPADDING', (0,0), (-1,-1), 5),
            ('BOTTOMPADDING', (0,0), (-1,-1), 5),
            ('VALIGN', (0,0), (-1,-1), 'TOP'),
        ]))
        story.append(action_table)
    else:
        story.append(Paragraph("Aksiyon gerektiren kritik bir sapma bulunmuyor.", body_style))
        
    doc.build(story)
    return output_path
