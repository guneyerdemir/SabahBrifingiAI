"""
SabahBrifingiAI Retail Edition — Finansal ve Miktar Hassasiyet Tipleri
SQLite ve PostgreSQL arasında float sapmasını engelleyen TypeDecorator ve
merkezi birim dönüşüm motoru (Decimal, ROUND_HALF_UP).
"""

from decimal import Decimal, ROUND_HALF_UP, InvalidOperation
from enum import Enum
from typing import Any, Optional, Tuple, Union
from sqlalchemy import types
from sqlalchemy.dialects.postgresql import NUMERIC as PG_NUMERIC


class UnitType(str, Enum):
    KG = "KG"
    GR = "GR"
    ADET = "ADET"
    PAKET = "PAKET"
    KOLI = "KOLI"


class InvalidUnitQuantityError(ValueError):
    """Birim kuralı ihlal edildiğinde fırlatılır (örn: kesirli adet satışı)."""
    pass


class PreciseDecimal(types.TypeDecorator):
    """
    PostgreSQL'de yerel NUMERIC(precision, scale),
    SQLite'ta ise float dönüşümünü engellemek için metinsel VARCHAR saklar.
    Python katmanında daima `decimal.Decimal` nesnesi üretir ve döndürür.
    """
    impl = types.String
    cache_ok = True

    def __init__(self, precision: int = 14, scale: int = 2, *args: Any, **kwargs: Any):
        super().__init__(*args, **kwargs)
        self.precision = precision
        self.scale = scale
        self.quantizer = Decimal("10") ** -scale

    def load_dialect_impl(self, dialect):
        if dialect.name == "postgresql":
            return dialect.type_descriptor(PG_NUMERIC(self.precision, self.scale))
        return dialect.type_descriptor(types.VARCHAR(self.precision + self.scale + 4))

    def process_bind_param(self, value: Any, dialect) -> Optional[Union[str, Decimal]]:
        if value is None:
            return None
        if not isinstance(value, Decimal):
            try:
                # String veya int doğrudan çevrilir. Float gelirse önce str yapılarak float kayması minimize edilir
                value = Decimal(str(value))
            except (InvalidOperation, ValueError, TypeError) as exc:
                raise ValueError(f"Geçersiz Decimal değeri: {value}") from exc
        
        # Dialect PostgreSQL ise SQLAlchemy doğrudan Decimal bekler
        if dialect.name == "postgresql":
            return value
        
        # SQLite için canonical string (örn: '1250.50' veya '0.345') saklanır
        return f"{value:.{self.scale}f}"

    def process_result_value(self, value: Any, dialect) -> Optional[Decimal]:
        if value is None:
            return None
        if isinstance(value, Decimal):
            return value
        try:
            return Decimal(str(value))
        except (InvalidOperation, ValueError) as exc:
            raise ValueError(f"Veritabanından okunan değer Decimal yapılamadı: {value}") from exc


class UnitConverter:
    """
    KG, GR, ADET ve PAKET birimlerinin merkezi doğrulama ve taban birim çevrim motoru.
    """
    CURRENCY_EXP = Decimal("0.01")
    QTY_EXP = Decimal("0.001")
    COST_EXP = Decimal("0.0001")

    @classmethod
    def to_decimal(cls, val: Any) -> Decimal:
        """Herhangi bir sayıyı güvenle Decimal'e dönüştürür."""
        if val is None:
            return Decimal("0.00")
        if isinstance(val, Decimal):
            return val
        return Decimal(str(val))

    @classmethod
    def validate_and_normalize(
        cls,
        quantity: Union[Decimal, float, int, str],
        unit: Union[UnitType, str],
        pack_multiplier: Optional[Union[Decimal, float, str]] = None,
        pack_base_unit: str = "KG"
    ) -> Tuple[Decimal, str]:
        """
        Gelen miktarı ve birimi denetler, taban birime (KG veya ADET) çevirir.
        Döndürür: (taban_miktar, taban_birim)
        """
        qty = cls.to_decimal(quantity)
        u = unit.value if isinstance(unit, UnitType) else str(unit).upper().strip()

        if qty <= Decimal("0"):
            raise InvalidUnitQuantityError("Miktar sıfır veya negatif olamaz.")

        if u == "ADET":
            # ADET tam sayı olmalı (örn: 1.5 adet konserve satılamaz)
            if qty % Decimal("1") != Decimal("0"):
                raise InvalidUnitQuantityError(f"ADET birimi için miktar tam sayı olmalıdır: {qty}")
            return qty, "ADET"

        if u == "GR":
            # 1 KG = 1000 GR
            base_qty = qty / Decimal("1000")
            return base_qty, "KG"

        if u == "KG":
            return qty, "KG"

        if u in ("PAKET", "KOLI"):
            if qty % Decimal("1") != Decimal("0"):
                raise InvalidUnitQuantityError(f"{u} birimi için miktar tam sayı olmalıdır: {qty}")
            if pack_multiplier is not None:
                mult = cls.to_decimal(pack_multiplier)
                if mult <= Decimal("0"):
                    raise InvalidUnitQuantityError("Dönüşüm katsayısı pozitif olmalıdır.")
                base_qty = qty * mult
                target_base = pack_base_unit.upper().strip()
                if target_base == "ADET" and (base_qty % Decimal("1") != Decimal("0")):
                    raise InvalidUnitQuantityError(f"Paket açılımında ADET tam sayı çıkmalıdır: {base_qty}")
                return base_qty, target_base
            return qty, u

        raise InvalidUnitQuantityError(f"Desteklenmeyen birim türü: {u}")

    @classmethod
    def round_currency(cls, val: Decimal) -> Decimal:
        """Kuruş düzeyinde kesin yuvarlama (ROUND_HALF_UP)."""
        return val.quantize(cls.CURRENCY_EXP, rounding=ROUND_HALF_UP)

    @classmethod
    def round_quantity(cls, val: Decimal) -> Decimal:
        """Gram düzeyinde miktar yuvarlama (3 basamak: 0.001)."""
        return val.quantize(cls.QTY_EXP, rounding=ROUND_HALF_UP)

    @classmethod
    def round_unit_cost(cls, val: Decimal) -> Decimal:
        """Birim maliyet düzeyinde hassas yuvarlama (4 basamak: 0.0001)."""
        return val.quantize(cls.COST_EXP, rounding=ROUND_HALF_UP)

    @classmethod
    def format_currency_tr(cls, val: Union[Decimal, float, int, str, None]) -> str:
        """
        Türk Lirası para birimi gösterim standardı: '70.000,00 TL'
        Nokta binlik ayracı, virgül ondalık ayracı olarak biçimlendirilir.
        """
        if val is None:
            return "0,00 TL"
        dec = cls.to_decimal(val)
        rounded = cls.round_currency(dec)
        formatted = f"{rounded:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
        return f"{formatted} TL"

    @classmethod
    def format_number_tr(cls, val: Union[Decimal, float, int, str, None], decimals: int = 2) -> str:
        """
        Türkçe sayı gösterimi standardı (örn: '1.250,50' veya '40.000').
        """
        if val is None:
            return "0"
        dec = cls.to_decimal(val)
        if decimals == 0:
            formatted = f"{int(round(dec)):,}".replace(",", ".")
        else:
            exp = Decimal("10") ** -decimals
            quantized = dec.quantize(exp, rounding=ROUND_HALF_UP)
            formatted = f"{quantized:,.{decimals}f}".replace(",", "X").replace(".", ",").replace("X", ".")
        return formatted
