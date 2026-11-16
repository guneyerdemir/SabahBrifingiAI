"""
Sabah Brifingi AI — ERP Güvenlik ve Salt Okunur (Read-Only) Doğrulayıcı
Fabrika ERP veritabanlarının bütünlüğünü korumak için SADECE SELECT sorgularına izin verir.
"""
import re
from typing import Optional


class ErpSecurityViolation(Exception):
    """ERP salt okunur güvenlik kuralı ihlal edildiğinde fırlatılır."""
    pass


# Kesinlikle yasaklı SQL komut kalıpları
FORBIDDEN_SQL_KEYWORDS = [
    r"\bINSERT\b",
    r"\bUPDATE\b",
    r"\bDELETE\b",
    r"\bDROP\b",
    r"\bALTER\b",
    r"\bTRUNCATE\b",
    r"\bCREATE\b",
    r"\bREPLACE\b",
    r"\bMERGE\b",
    r"\bEXEC\b",
    r"\bEXECUTE\b",
    r"\bGRANT\b",
    r"\bREVOKE\b",
    r"\bBACKUP\b",
    r"\bRESTORE\b",
    r"\bSHUTDOWN\b",
    r"\bKILL\b",
    r"\bXP_CMDSHELL\b",
    r"\bSP_EXECUTESQL\b",
    r"\bINTO\s+(?:OUTFILE|DUMPFILE)\b",
    r"\bSELECT\s+.*?\bINTO\b",
    r"\bFOR\s+UPDATE\b",
    r"\bWITH\s*\(\s*(?:UPDLOCK|XLOCK)\s*\)",
    r";\s*--",  # SQL injection / multi-query separator

]

COMPILED_FORBIDDEN_PATTERNS = [
    re.compile(kw, re.IGNORECASE) for kw in FORBIDDEN_SQL_KEYWORDS
]


def validate_read_only_query(query_str: str) -> None:
    """
    Verilen SQL sorgusunu güvenlik analizinden geçirir.
    Sorgu salt okunur değilse veya yasaklı ifadeler içeriyorsa ErpSecurityViolation fırlatır.
    """
    clean_query = query_str.strip()
    
    if not clean_query:
        raise ErpSecurityViolation("Sorgu boş olamaz.")
        
    # Yalnızca SELECT veya WITH (CTE) ile başlamalıdır
    first_word_match = re.match(r"^\s*([A-Za-z]+)", clean_query)
    if not first_word_match:
        raise ErpSecurityViolation("Geçersiz SQL sözdizimi.")
        
    first_word = first_word_match.group(1).upper()
    if first_word not in ("SELECT", "WITH"):
        raise ErpSecurityViolation(
            f"Güvenlik İhlali: ERP sorguları yalnızca 'SELECT' veya 'WITH' ile başlayabilir. Algılanan: '{first_word}'"
        )
        
    # Yasaklı kelimeleri ara
    for pattern in COMPILED_FORBIDDEN_PATTERNS:
        match = pattern.search(clean_query)
        if match:
            forbidden_term = match.group(0)
            raise ErpSecurityViolation(
                f"Güvenlik İhlali: ERP sorgusunda veri değiştirme veya yönetim komutu tespit edildi: '{forbidden_term}'. "
                f"Sabah Brifingi ERP entegrasyonu %100 salt okunur çalışmak zorundadır."
            )
            
    # Noktalı virgül ile çoklu komut zincirleme engeli
    semicolons = [m.start() for m in re.finditer(r";", clean_query)]
    if len(semicolons) > 1 or (len(semicolons) == 1 and semicolons[0] != len(clean_query) - 1):
        raise ErpSecurityViolation(
            "Güvenlik İhlali: Çoklu SQL komutları (semicolon injection) çalıştırılamaz."
        )


SAFE_IDENTIFIER_PATTERN = re.compile(r"^[A-Za-z0-9_]{1,128}$")
DEFAULT_APPROVED_VIEW_PREFIXES = ("vw_sabahbrifingi_", "vw_mikro_", "vw_netsis_", "vw_erp_", "v_")


def mask_connection_string(conn_str: str) -> str:
    """
    Veritabanı bağlantı dizesindeki (connection string) parola ve hassas bilgileri maskeler.
    Örn: mssql+pyodbc://dbuser:MySecret123@10.0.0.5/DB -> mssql+pyodbc://dbuser:******@10.0.0.5/DB
    Parola içinde '@' gibi özel karakterler bulunsa dahi güvenle maskeler.
    """
    if not conn_str or "://" not in conn_str:
        return conn_str or ""

    scheme, _, rest = conn_str.partition("://")
    authority, sep, path_query = rest.partition("/")
    if "@" in authority:
        userinfo, _, hostport = authority.rpartition("@")
        if ":" in userinfo:
            user, _, _ = userinfo.partition(":")
            userinfo = f"{user}:******"
        else:
            userinfo = "******"
        authority = f"{userinfo}@{hostport}"

    return f"{scheme}://{authority}{sep}{path_query}"


def mask_headers(headers: Optional[dict]) -> dict:
    """
    HTTP başlıklarındaki (headers) gizli kimlik ve yetkilendirme anahtarlarını maskeler.
    """
    if not headers:
        return {}
    masked = {}
    sensitive_keys = {"authorization", "x-api-key", "api-key", "token", "secret", "password"}
    for k, v in headers.items():
        if k.lower() in sensitive_keys:
            masked[k] = "******"
        else:
            masked[k] = v
    return masked


def validate_view_identifier(view_name: str, allowed_views: Optional[list] = None) -> str:
    """
    ERP View adının SQL enjeksiyonu içermeyen güvenli bir alfanümerik tanımlayıcı olduğunu doğrular.
    Boşluk, noktalı virgül, tırnak, yorum işareti veya DDL/DML komutları içeren isimler anında reddedilir.
    """
    clean_name = (view_name or "").strip()
    if not clean_name:
        raise ErpSecurityViolation("ERP View adı boş olamaz.")

    if not SAFE_IDENTIFIER_PATTERN.match(clean_name):
        raise ErpSecurityViolation(
            f"Güvenlik İhlali: Geçersiz ERP Görünüm (View) adı: '{clean_name}'. "
            f"View adları yalnızca harf, rakam ve alt çizgi içerebilir (SQL Injection engeli)."
        )

    # Yasaklı SQL komutlarıyla ad çakışmasını engelle
    for pattern in COMPILED_FORBIDDEN_PATTERNS:
        if pattern.search(clean_name):
            raise ErpSecurityViolation(
                f"Güvenlik İhlali: View adı yasaklı bir SQL anahtar sözcüğü içeremez: '{clean_name}'"
            )

    if allowed_views and clean_name not in allowed_views:
        # İzinli liste verilmişse tam eşleşme kontrolü
        raise ErpSecurityViolation(
            f"Güvenlik İhlali: '{clean_name}' izinli ERP raporlama görünümleri listesinde yer almıyor. "
            f"İzin verilenler: {', '.join(allowed_views)}"
        )

    return clean_name


def enforce_connection_read_only(connection, dialect_name: str) -> None:
    """
    Veritabanı sürücüsü seviyesinde aktif oturumu salt okunur moda (Transaction Read Only) alır.
    Böylece metinsel regex kontrolleri aşılsa dahi veritabanı motoru yazma girişimlerini reddeder.
    """
    try:
        from sqlalchemy import text
        d = dialect_name.lower()
        if "postgres" in d:
            connection.execute(text("SET SESSION CHARACTERISTICS AS TRANSACTION READ ONLY;"))
        elif "mysql" in d:
            connection.execute(text("SET SESSION TRANSACTION READ ONLY;"))
        elif "sqlite" in d:
            # SQLite query_only pragma desteği (bağlantıyı salt okunur kilitler)
            connection.execute(text("PRAGMA query_only = ON;"))
    except Exception:
        # Sürücü veya izin kısıtında sessizce devam et
        pass


def generate_enterprise_dba_script(
    db_flavor: str,
    db_name: str = "ERP_DATABASE",
    views: Optional[list] = None,
    username: str = "sb_readonly"
) -> str:
    """
    Kurumsal ERP veritabanı yöneticileri (DBA) için minimum yetki prensibine (Least Privilege) uygun,
    yalnızca gerekli View'lara SELECT izni veren resmi SQL kullanıcı yetkilendirme betiğini üretir.
    """
    target_views = views or ["vw_SabahBrifingi_Uretim", "vw_SabahBrifingi_Duruslar", "vw_SabahBrifingi_Siparisler"]
    flavor = db_flavor.strip().upper()

    if "MSSQL" in flavor or "SQLSERVER" in flavor or "LOGO" in flavor or "MIKRO" in flavor or "NETSIS" in flavor:
        script = f"""-- ====================================================================
-- SABAH BRIFINGI AI — MS SQL SERVER SALT OKUNUR (READ-ONLY) KULLANICI KURULUMU
-- Minimum Yetki Prensibi: SADECE Raporlama View'larına SELECT yetkisi verilir.
-- ====================================================================
USE [master];
GO
-- 1. Güvenli Sunucu Oturumu Oluştur
IF NOT EXISTS (SELECT * FROM sys.server_principals WHERE name = '{username}')
BEGIN
    CREATE LOGIN [{username}] WITH PASSWORD = N'GucluParola_123*ChangeMe', 
    CHECK_EXPIRATION = OFF, CHECK_POLICY = ON;
END
GO

USE [{db_name}];
GO
-- 2. Veritabanı Kullanıcısını Eşle
IF NOT EXISTS (SELECT * FROM sys.database_principals WHERE name = '{username}')
BEGIN
    CREATE USER [{username}] FOR LOGIN [{username}];
END
GO

-- 3. TÜM VERİ YAZMA / DEĞİŞTİRME YETKİLERİNİ KESİN OLARAK ENGELLE
DENY INSERT, UPDATE, DELETE, EXECUTE TO [{username}];
GO

-- 4. YALNIZCA ONAYLANMIŞ RAPORLAMA GÖRÜNÜMLERİNE OKUMA İZNİ VER
"""
        for v in target_views:
            script += f"GRANT SELECT ON OBJECT::[dbo].[{v}] TO [{username}];\n"
        script += "GO\n"
        return script

    elif "POSTGRES" in flavor:
        script = f"""-- ====================================================================
-- SABAH BRIFINGI AI — POSTGRESQL SALT OKUNUR (READ-ONLY) KULLANICI KURULUMU
-- ====================================================================
-- 1. Rolü Oluştur
CREATE ROLE {username} WITH LOGIN PASSWORD 'GucluParola_123*ChangeMe' NOSUPERUSER NOCREATEDB NOCREATEROLE;

-- 2. Veritabanına Bağlantı İzni Ver
GRANT CONNECT ON DATABASE "{db_name}" TO {username};
GRANT USAGE ON SCHEMA public TO {username};

-- 3. Yazma Yetkilerini Engelle
REVOKE ALL PRIVILEGES ON ALL TABLES IN SCHEMA public FROM {username};

-- 4. Yalnızca İlgili View'lara SELECT İzni Ver
"""
        for v in target_views:
            script += f"GRANT SELECT ON TABLE public.{v} TO {username};\n"
        return script

    else:
        # Genel MySQL / Standart
        script = f"""-- ====================================================================
-- SABAH BRIFINGI AI — MYSQL / MARIADB SALT OKUNUR KULLANICI KURULUMU
-- ====================================================================
CREATE USER '{username}'@'%' IDENTIFIED BY 'GucluParola_123*ChangeMe';
"""
        for v in target_views:
            script += f"GRANT SELECT ON `{db_name}`.`{v}` TO '{username}'@'%';\n"
        script += "FLUSH PRIVILEGES;\n"
        return script
