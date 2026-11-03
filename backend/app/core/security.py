import re
from typing import Any

DANGEROUS_FORMULA_PREFIXES = ('=', '+', '-', '@', '\t', '\r')

def sanitize_formula_injection(value: Any) -> Any:
    """
    Excel ve CSV dosyalarındaki formül enjeksiyonunu (CSV Formula Injection) önler.
    Metinsel bir hücre '=', '+', '-', '@', tab veya cr ile başlıyorsa,
    formül olarak yürütülmesini engellemek için başına tek tırnak (') ekler.
    """
    if isinstance(value, str):
        stripped = value.strip()
        if stripped and stripped.startswith(DANGEROUS_FORMULA_PREFIXES):
            return f"'{value}"
    return value

def sanitize_filename(filename: str) -> str:
    """
    Path traversal saldırılarını önlemek için dosya adını temizler.
    """
    clean_name = re.sub(r'[^a-zA-Z0-9_.-]', '_', filename)
    return clean_name
