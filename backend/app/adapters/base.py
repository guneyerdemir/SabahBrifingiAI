from abc import ABC, abstractmethod
from typing import Dict, List, Any, Optional
from pathlib import Path

class BaseDataSourceAdapter(ABC):
    """
    Tüm veri kaynakları için ortak soyut adaptör arayüzü.
    Excel, CSV ve gelecekteki ERP (Logo, Mikro, Netsis vb.) adaptörleri bu arayüzü uygular.
    """
    
    @abstractmethod
    def inspect(self) -> Dict[str, Any]:
        """
        Veri kaynağını inceler: sütunları, tahmini türü ve önizleme satırlarını döner.
        """
        pass
    
    @abstractmethod
    def extract_and_normalize(self, column_mappings: Dict[str, str]) -> Dict[str, Any]:
        """
        Verilen sütun eşleştirmelerine göre veriyi okur, doğrular,
        hatalı satırları ayıklar ve normalize edilmiş kayıt listelerini döner.
        """
        pass
