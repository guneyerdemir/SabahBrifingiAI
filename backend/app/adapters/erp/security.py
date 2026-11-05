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
