"""
Sabah Brifingi AI — ERP Güvenlik ve Salt Okunur (Read-Only) Doğrulayıcı (Fail-Closed)
Fabrika ve perakende ERP veritabanlarının bütünlüğünü korumak için:
1. Yalnızca SELECT / WITH (CTE) sorgularına izin verir.
2. Yalnızca izinli raporlama View'larının hedeflenmesine izin verir (yetkisiz tablo erişimini reddeder).
3. Veritabanı oturumu seviyesinde salt okunur modu fail-closed olarak zorunlu kılar ve doğrular;
   salt okunur mod etkinleştirilemezse bağlantıyı kapatır, güvenlik hatası loglar ve işlemi reddeder.
"""
import re
import logging
from typing import Optional, Iterable, Set

logger = logging.getLogger("sabahbrifingi.erp.security")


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
    r"\bATTACH\b",
    r"\bDETACH\b",
    r"\bPRAGMA\b",
    r"\bVACUUM\b",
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
    clean_query = (query_str or "").strip()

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
    """HTTP başlıklarındaki (headers) gizli kimlik ve yetkilendirme anahtarlarını maskeler."""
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


def validate_view_identifier(view_name: str, allowed_views: Optional[Iterable[str]] = None) -> str:
    """
    ERP View adının SQL enjeksiyonu içermeyen güvenli bir alfanümerik tanımlayıcı olduğunu doğrular.
    İzinli liste verilmişse tam eşleşme zorunludur.
    """
    clean_name = (view_name or "").strip()
    if not clean_name:
        raise ErpSecurityViolation("ERP View adı boş olamaz.")

    if not SAFE_IDENTIFIER_PATTERN.match(clean_name):
        raise ErpSecurityViolation(
            f"Güvenlik İhlali: Geçersiz ERP Görünüm (View) adı: '{clean_name}'. "
            f"View adları yalnızca harf, rakam ve alt çizgi içerebilir (SQL Injection engeli)."
        )

    for pattern in COMPILED_FORBIDDEN_PATTERNS:
        if pattern.search(clean_name):
            raise ErpSecurityViolation(
                f"Güvenlik İhlali: View adı yasaklı bir SQL anahtar sözcüğü içeremez: '{clean_name}'"
            )

    if allowed_views is not None:
        allowed_set = set(allowed_views)
        if clean_name not in allowed_set:
            raise ErpSecurityViolation(
                f"Güvenlik İhlali: '{clean_name}' izinli ERP raporlama görünümleri listesinde yer almıyor. "
                f"İzin verilenler: {', '.join(sorted(allowed_set))}"
            )

    return clean_name


def validate_query_targets_allowed_views(query_str: str, allowed_views: Iterable[str]) -> None:
    """
    SQL sorgusundaki tüm FROM ve JOIN hedeflerinin yalnızca izinli raporlama View'ları
    olduğunu doğrular. Yetkisiz tablo (örn. tbl_erp_uretim, users, sqlite_master) erişimini reddeder.
    """
    allowed_lower: Set[str] = {v.strip().lower() for v in allowed_views if v}
    if not allowed_lower:
        raise ErpSecurityViolation("Güvenlik İhlali: İzinli ERP görünüm listesi (allowed_views) boş olamaz.")

    # CTE (WITH cte_name AS (...)) tanımlarını bul ve geçici isim olarak muaf tut
    cte_names: Set[str] = {
        m.group(1).lower()
        for m in re.finditer(r"(?:\bWITH\b|,)\s*([A-Za-z_][A-Za-z0-9_]*)\s+AS\s*\(", query_str, re.IGNORECASE)
    }

    # FROM ve JOIN hedeflerini çıkar (opsiyonel şema öneki ve tırnak/köşeli parantez dahil)
    target_pattern = re.compile(
        r"\b(?:FROM|JOIN)\s+([`\"'\[\]A-Za-z0-9_.]+)",
        re.IGNORECASE
    )
    referenced = target_pattern.findall(query_str)

    for raw_target in referenced:
        # Köşeli parantez, tırnak ve şema önekini temizle (örn: [dbo].[vw_Uretim] -> vw_Uretim)
        cleaned = raw_target.strip().strip('`"\'[]')
        if "." in cleaned:
            cleaned = cleaned.split(".")[-1].strip('`"\'[]')
        target_lower = cleaned.lower()

        if target_lower in cte_names:
            continue
        if target_lower not in allowed_lower:
            logger.error(
                "ERP Güvenlik İhlali: Yetkisiz tablo/nesne erişim girişimi engellendi: '%s'",
                raw_target
            )
            raise ErpSecurityViolation(
                f"Güvenlik İhlali: Yetkisiz tablo/nesne erişimi reddedildi: '{raw_target}'. "
                f"Yalnızca izinli ERP raporlama görünümleri okunabilir: {', '.join(sorted(allowed_lower))}"
            )


def enforce_connection_read_only(connection, dialect_name: str) -> None:
    """
    Veritabanı sürücüsü seviyesinde aktif oturumu FAIL-CLOSED olarak salt okunur moda alır ve doğrular.
    Salt okunur mod etkinleştirilemez veya doğrulanamazsa güvenlik hatası loglanır,
    bağlantı kullanılabilir hale getirilmez ve ErpSecurityViolation fırlatılır.
    """
    from sqlalchemy import text

    d = (dialect_name or "").strip().lower()
    if not d:
        logger.error("ERP Güvenlik İhlali: Veritabanı sürücü/diyalekt adı tanımsız; salt okunur mod doğrulanamadı.")
        raise ErpSecurityViolation(
            "Güvenlik İhlali: Veritabanı sürücüsü tanımlanamadığı için salt okunur mod kurulamadı."
        )

    try:
        if "sqlite" in d:
            connection.execute(text("PRAGMA query_only = ON"))
            verify_val = connection.execute(text("PRAGMA query_only")).scalar()
            if verify_val not in (1, True, "1", "on", "ON"):
                raise ErpSecurityViolation(
                    f"SQLite salt okunur modu doğrulanamadı (PRAGMA query_only={verify_val!r})."
                )

        elif "postgres" in d:
            connection.execute(text("SET SESSION CHARACTERISTICS AS TRANSACTION READ ONLY"))
            connection.execute(text("SET TRANSACTION READ ONLY"))
            verify_val = connection.execute(text("SHOW transaction_read_only")).scalar()
            if str(verify_val or "").strip().lower() != "on":
                raise ErpSecurityViolation(
                    f"PostgreSQL salt okunur transaction modu doğrulanamadı (transaction_read_only={verify_val!r})."
                )

        elif "mysql" in d or "mariadb" in d:
            connection.execute(text("SET SESSION TRANSACTION READ ONLY"))
            connection.execute(text("SET TRANSACTION READ ONLY"))
            verify_val = connection.execute(text("SELECT @@transaction_read_only")).scalar()
            if verify_val not in (1, True, "1", "ON", "on"):
                raise ErpSecurityViolation(
                    f"MySQL/MariaDB salt okunur transaction modu doğrulanamadı (@@transaction_read_only={verify_val!r})."
                )

        elif "mssql" in d or "pyodbc" in d or "pymssql" in d:
            # MSSQL'de bağlantı kullanıcısının yazma/yönetici rollerine sahip olmadığını doğrula
            row = connection.execute(
                text(
                    "SELECT IS_SRVROLEMEMBER('sysadmin'), "
                    "IS_MEMBER('db_owner'), "
                    "IS_MEMBER('db_datawriter')"
                )
            ).fetchone()
            if row is None or any(bool(flag) for flag in row):
                raise ErpSecurityViolation(
                    "MSSQL bağlantısında yazma veya yönetici yetkisi (sysadmin/db_owner/db_datawriter) tespit edildi! "
                    "Yalnızca salt okunur ERP veritabanı kullanıcısı ile bağlanılabilir."
                )

        else:
            raise ErpSecurityViolation(
                f"Salt okunur mod doğrulaması desteklenmeyen veritabanı sürücüsü: '{dialect_name}'"
            )

    except ErpSecurityViolation:
        logger.error("ERP Salt Okunur Güvenlik İhlali (dialect=%s): bağlantı reddedildi.", d)
        raise
    except Exception as exc:
        logger.error(
            "ERP Salt Okunur Modu Etkinleştirilemedi (dialect=%s): %s — Fail-Closed gereği bağlantı reddedildi.",
            d,
            str(exc)
        )
        raise ErpSecurityViolation(
            f"Güvenlik İhlali: Veritabanı bağlantısı salt okunur moda alınamadı ({dialect_name}): {exc}"
        ) from exc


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
        script = f"""-- ====================================================================
-- SABAH BRIFINGI AI — MYSQL / MARIADB SALT OKUNUR KULLANICI KURULUMU
-- ====================================================================
CREATE USER '{username}'@'%' IDENTIFIED BY 'GucluParola_123*ChangeMe';
"""
        for v in target_views:
            script += f"GRANT SELECT ON `{db_name}`.`{v}` TO '{username}'@'%';\n"
        script += "FLUSH PRIVILEGES;\n"
        return script
