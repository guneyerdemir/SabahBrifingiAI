"""
Sabah Brifingi AI — E-Posta (SMTP) ve PDF Dağıtım Servisi
Sabah brifingi yönetici özetini ve A4 PDF raporunu yöneticilere otomatik iletir.
"""
import smtplib
import ssl
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.application import MIMEApplication
from datetime import date
from typing import List, Dict, Any, Optional
from pydantic import BaseModel


class SmtpSettings(BaseModel):
    enabled: bool = False
    smtp_server: str = "smtp.gmail.com"
    smtp_port: int = 587
    use_tls: bool = True
    use_ssl: bool = False
    username: str = ""
    password: str = ""
    sender_email: str = "sabah.brifingi@firma.com"
    sender_name: str = "Sabah Brifingi AI"
    recipients: List[str] = []
    timeout_seconds: int = 15


class EmailDispatcher:
    """
    SMTP e-posta gönderim yöneticisi.
    """
    def __init__(self, settings: Optional[SmtpSettings] = None):
        self.settings = settings or SmtpSettings()

    def _create_smtp_client(self, config: SmtpSettings):
        """Bağlantı protokolüne uygun SMTP istemcisini hazırlar."""
        if config.use_ssl:
            context = ssl.create_default_context()
            server = smtplib.SMTP_SSL(
                host=config.smtp_server,
                port=config.smtp_port,
                context=context,
                timeout=config.timeout_seconds
            )
        else:
            server = smtplib.SMTP(
                host=config.smtp_server,
                port=config.smtp_port,
                timeout=config.timeout_seconds
            )
            if config.use_tls:
                context = ssl.create_default_context()
                server.starttls(context=context)

        if config.username and config.password:
            server.login(config.username, config.password)
            
        return server

    def test_connection(self, config: Optional[SmtpSettings] = None) -> Dict[str, Any]:
        """SMTP sunucu bağlantısını ve kimlik doğrulamasını test eder."""
        cfg = config or self.settings
        try:
            with self._create_smtp_client(cfg) as server:
                server.noop()
            return {
                "success": True,
                "message": f"{cfg.smtp_server}:{cfg.smtp_port} sunucusuna bağlantı ve doğrulama başarılı!",
                "code": 200
            }
        except Exception as e:
            return {
                "success": False,
                "message": f"SMTP Bağlantı Hatası: {str(e)}",
                "code": 500
            }

    def generate_html_body(
        self,
        report_date: date,
        kpis: Dict[str, Any],
        alerts_count: int = 0,
        actions_count: int = 0
    ) -> str:
        """Yönetici e-postası için modern, şık HTML şablonu oluşturur."""
        attainment = kpis.get("attainment_pct", "-")
        scrap = kpis.get("scrap_pct", "-")
        downtime = kpis.get("downtime_minutes", "-")
        otif = kpis.get("otif_pct", "-")

        attainment_str = f"%{attainment:.1f}" if isinstance(attainment, (int, float)) else str(attainment)
        scrap_str = f"%{scrap:.1f}" if isinstance(scrap, (int, float)) else str(scrap)
        downtime_str = f"{downtime:.0f} dk" if isinstance(downtime, (int, float)) else str(downtime)
        otif_str = f"%{otif:.1f}" if isinstance(otif, (int, float)) else str(otif)

        date_formatted = report_date.strftime("%d.%m.%Y")

        return f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<style>
  body {{ font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; background-color: #f4f6f9; margin: 0; padding: 20px; }}
  .container {{ max-width: 650px; margin: auto; background: #ffffff; border-radius: 8px; overflow: hidden; box-shadow: 0 4px 12px rgba(0,0,0,0.08); }}
  .header {{ background: #0f172a; color: #ffffff; padding: 24px; text-align: left; }}
  .header h1 {{ margin: 0; font-size: 20px; font-weight: 700; color: #38bdf8; }}
  .header p {{ margin: 5px 0 0; font-size: 13px; color: #94a3b8; }}
  .content {{ padding: 24px; color: #334155; }}
  .kpi-grid {{ display: table; width: 100%; margin: 20px 0; border-collapse: separate; border-spacing: 10px; }}
  .kpi-row {{ display: table-row; }}
  .kpi-card {{ display: table-cell; width: 25%; background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 6px; padding: 12px; text-align: center; }}
  .kpi-title {{ font-size: 11px; text-transform: uppercase; color: #64748b; font-weight: 600; margin-bottom: 4px; }}
  .kpi-value {{ font-size: 18px; font-weight: 700; color: #0f172a; }}
  .alert-banner {{ background: #fef2f2; border-left: 4px solid #ef4444; padding: 12px 16px; margin: 16px 0; border-radius: 4px; font-size: 13px; color: #991b1b; }}
  .footer {{ background: #f8fafc; border-top: 1px solid #e2e8f0; padding: 16px 24px; font-size: 12px; color: #64748b; text-align: center; }}
  .btn {{ display: inline-block; background: #0284c7; color: #ffffff !text-decoration: none; padding: 10px 18px; border-radius: 6px; font-weight: 600; font-size: 13px; margin-top: 15px; }}
</style>
</head>
<body>
<div class="container">
  <div class="header">
    <h1>SABAH BRİFİNGİ AI — GÜNLÜK YÖNETİCİ RAPORU</h1>
    <p>Rapor Tarihi: <strong>{date_formatted}</strong> | Üretim ve Performans Özeti</p>
  </div>
  <div class="content">
    <p>Sayın Fabrika Yöneticisi,</p>
    <p><strong>{date_formatted}</strong> tarihli üretim vardiyalarının deterministik performans sonuçları ve sapma analizleri hazırlanmıştır.</p>
    
    <div class="kpi-grid">
      <div class="kpi-row">
        <div class="kpi-card">
          <div class="kpi-title">Hedef Gerçekleşme</div>
          <div class="kpi-value">{attainment_str}</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-title">Fire Oranı</div>
          <div class="kpi-value">{scrap_str}</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-title">Duruş Süresi</div>
          <div class="kpi-value">{downtime_str}</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-title">Sevkiyat OTIF</div>
          <div class="kpi-value">{otif_str}</div>
        </div>
      </div>
    </div>

    {f'<div class="alert-banner"><strong>Dikkat:</strong> Bu raporda <strong>{alerts_count} adet uyarı</strong> ve <strong>{actions_count} adet öncelikli aksiyon</strong> tespit edilmiştir.</div>' if alerts_count > 0 else ''}

    <p style="font-size: 13px; color: #475569; line-height: 1.5;">
      Detaylı 7 bölümlük Sabah Brifingi raporu (Pareto analizleri, makine bazlı fireler ve aksiyon maddeleri) ekte yer alan PDF dosyasında sunulmuştur.
    </p>
  </div>
  <div class="footer">
    Bu e-posta <strong>Sabah Brifingi AI</strong> otomasyon servisi tarafından yerel üretim verilerinizle üretilmiştir.<br>
    Verileriniz %100 yerel ortamınızda işlenir, hiçbir üçüncü taraf bulut hizmetine aktarılmaz.
  </div>
</div>
</body>
</html>"""

    def send_briefing_email(
        self,
        report_date: date,
        kpis: Dict[str, Any],
        pdf_bytes: bytes,
        recipients: Optional[List[str]] = None,
        alerts_count: int = 0,
        actions_count: int = 0,
        config: Optional[SmtpSettings] = None
    ) -> Dict[str, Any]:
        """
        Sabah brifingi e-postasını PDF ekli olarak dağıtım listesine gönderir.
        """
        cfg = config or self.settings
        recipient_list = recipients or cfg.recipients

        if not recipient_list:
            return {
                "success": False,
                "message": "Gönderim yapılacak e-posta adresi (alıcı) bulunamadı.",
                "code": 400
            }

        date_str = report_date.strftime("%d.%m.%Y")
        subject = f"Sabah Brifingi — {date_str} Üretim ve Performans Raporu"

        msg = MIMEMultipart("mixed")
        msg["Subject"] = subject
        msg["From"] = f"{cfg.sender_name} <{cfg.sender_email}>"
        msg["To"] = ", ".join(recipient_list)

        # HTML Gövde
        html_content = self.generate_html_body(
            report_date=report_date,
            kpis=kpis,
            alerts_count=alerts_count,
            actions_count=actions_count
        )
        html_part = MIMEText(html_content, "html", "utf-8")
        msg.attach(html_part)

        # PDF Eki
        if pdf_bytes:
            pdf_filename = f"Sabah_Brifingi_{report_date.strftime('%Y-%m-%d')}.pdf"
            pdf_attachment = MIMEApplication(pdf_bytes, _subtype="pdf")
            pdf_attachment.add_header(
                "Content-Disposition",
                "attachment",
                filename=pdf_filename
            )
            msg.attach(pdf_attachment)

        try:
            with self._create_smtp_client(cfg) as server:
                server.sendmail(cfg.sender_email, recipient_list, msg.as_string())

            return {
                "success": True,
                "message": f"Brifing raporu {len(recipient_list)} alıcıya başarıyla e-postalandı.",
                "recipients": recipient_list,
                "code": 200
            }
        except Exception as e:
            return {
                "success": False,
                "message": f"E-posta gönderimi başarısız oldu: {str(e)}",
                "code": 500
            }

    def send_test_email(self, to_email: str, config: Optional[SmtpSettings] = None) -> Dict[str, Any]:
        """Test amaçlı doğrulama e-postası gönderir."""
        cfg = config or self.settings
        try:
            msg = MIMEMultipart()
            msg["Subject"] = "Sabah Brifingi AI — SMTP Test E-Postası"
            msg["From"] = f"{cfg.sender_name} <{cfg.sender_email}>"
            msg["To"] = to_email

            body = """<h3>Sabah Brifingi AI SMTP Bağlantı Testi Başarılı!</h3>
            <p>Bu e-postayı alıyorsanız, SMTP sunucu yapılandırmanız ve kimlik doğrulamanız eksiksiz çalışmaktadır.</p>
            <p>Sabah brifingi otomasyonu her sabah A4 PDF raporunu bu kanaldan iletecektir.</p>"""
            msg.attach(MIMEText(body, "html", "utf-8"))

            with self._create_smtp_client(cfg) as server:
                server.sendmail(cfg.sender_email, [to_email], msg.as_string())

            return {
                "success": True,
                "message": f"Test e-postası başarıyla {to_email} adresine iletildi.",
                "code": 200
            }
        except Exception as e:
            return {
                "success": False,
                "message": f"Test e-postası gönderilemedi: {str(e)}",
                "code": 500
            }


# Varsayılan global e-posta yöneticisi örneği
email_dispatcher = EmailDispatcher()
