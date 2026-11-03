"""
Sabah Brifingi AI — Yüksek Kontrastlı Koyu Tema (High-Contrast Industrial Dark Mode)
Gözü yormayan derin mat siyah/grafit arka plan, yüksek kontrastlı net beyaz yazılar
ve canlı neon/amber vurgular.
"""

# Ana Arka Plan Renkleri
DARK_BG_MAIN = "#0d1117"        # Tüm pencere ve ekran ana zemini (Deep Obsidian)
DARK_SIDEBAR_BG = "#131720"     # Sol menü zemini
DARK_SIDEBAR_HOVER = "#1c2230"  # Menü hover durumu
DARK_SIDEBAR_ACTIVE = "#202838" # Seçili menü durumu

# Kart Zemin ve Çerçeve Renkleri
CARD_BG = "#161b26"             # Tüm kartlar tek tip koyu grafit zemin
CARD_BORDER = "#252d3d"         # Kart sınır çizgisi (Keskin ve net kontrast)
CARD_HOVER_BORDER = "#3b475e"

# Yüksek Kontrastlı Metin Renkleri
TEXT_BRIGHT = "#ffffff"         # Ana başlıklar, sayılar ve önemli metinler
TEXT_MAIN = "#f1f5f9"           # Genel okuma metinleri (Slate 100)
TEXT_MUTED = "#94a3b8"          # İkincil etiketler, açıklamalar (Slate 400 - yüksek okunurluk)
TEXT_DIM = "#64748b"            # İnce detaylar

# Vurgu ve Gösterge Renkleri (Canlı ve Net)
AMBER_ACCENT = "#f59e0b"        # Canlı Amber / Turuncu
AMBER_BRIGHT = "#fbbf24"
COLOR_CYAN = "#38bdf8"          # Elektrik Camgöbeği
COLOR_GREEN = "#10b981"         # Canlı Zümrüt Yeşili (Hedef, Başarılı)
COLOR_RED = "#ef4444"           # Canlı Kırmızı (Gecikme, Fire, Kritik Duruş)
COLOR_PURPLE = "#a855f7"

# Geriye Dönük Uyumluluk Değişkenleri
AMBER_LIGHT = AMBER_BRIGHT
TEXT_LIGHT_MUTED = TEXT_MUTED
TEXT_LIGHT_MAIN = TEXT_BRIGHT
CONTENT_BG = DARK_BG_MAIN
CARD_WHITE_BG = CARD_BG
CARD_DARK_BG = CARD_BG
TEXT_DARK_MAIN = TEXT_BRIGHT
TEXT_DARK_MUTED = TEXT_MUTED

MAIN_STYLESHEET = f"""
/* Genel Pencere */
QMainWindow, QDialog {{
    background-color: {DARK_BG_MAIN};
    font-family: 'Segoe UI', 'Inter', -apple-system, sans-serif;
    color: {TEXT_MAIN};
}}

QWidget {{
    font-family: 'Segoe UI', 'Inter', sans-serif;
    color: {TEXT_MAIN};
}}

/* Sol Sidebar Menü */
#SidebarContainer {{
    background-color: {DARK_SIDEBAR_BG};
    border-right: 1px solid {CARD_BORDER};
}}

#SidebarLogoTitle {{
    color: {TEXT_BRIGHT};
    font-size: 15px;
    font-weight: 800;
    letter-spacing: 0.5px;
}}

#SidebarSubtitle {{
    color: {AMBER_BRIGHT};
    font-size: 11px;
    font-weight: 600;
}}

QPushButton.sidebar-btn {{
    background-color: transparent;
    color: {TEXT_MUTED};
    text-align: left;
    padding: 12px 16px;
    font-size: 13px;
    font-weight: 600;
    border-radius: 8px;
    border: none;
    margin: 2px 8px;
}}

QPushButton.sidebar-btn:hover {{
    background-color: {DARK_SIDEBAR_HOVER};
    color: {TEXT_BRIGHT};
}}

QPushButton.sidebar-btn.active {{
    background-color: {DARK_SIDEBAR_ACTIVE};
    color: {AMBER_BRIGHT};
    border-left: 4px solid {AMBER_ACCENT};
    font-weight: 700;
}}

/* Üst Header Bar */
#HeaderContainer {{
    background-color: transparent;
    padding: 8px 12px 6px 12px;
}}

#HeaderTitle {{
    font-size: 19px;
    font-weight: 800;
    color: {TEXT_BRIGHT};
}}

#HeaderSubtitle {{
    font-size: 12px;
    font-weight: 500;
    color: {TEXT_MUTED};
}}

QLineEdit.search-box {{
    background-color: {CARD_BG};
    color: {TEXT_BRIGHT};
    border: 1px solid {CARD_BORDER};
    border-radius: 8px;
    padding: 8px 14px;
    font-size: 12px;
}}

QLineEdit.search-box:focus {{
    border: 1px solid {AMBER_ACCENT};
    background-color: #1a202c;
}}

/* Butonlar */
QPushButton.btn-primary {{
    background-color: {AMBER_ACCENT};
    color: #0b0f17;
    font-weight: 800;
    font-size: 12px;
    padding: 8px 16px;
    border-radius: 8px;
    border: none;
}}

QPushButton.btn-primary:hover {{
    background-color: #d97706;
    color: #ffffff;
}}

QPushButton.btn-secondary {{
    background-color: {CARD_BG};
    color: {TEXT_MAIN};
    font-weight: 600;
    font-size: 12px;
    padding: 8px 14px;
    border-radius: 8px;
    border: 1px solid {CARD_BORDER};
}}

QPushButton.btn-secondary:hover {{
    background-color: {DARK_SIDEBAR_HOVER};
    border-color: {TEXT_MUTED};
    color: {TEXT_BRIGHT};
}}

QPushButton.btn-dark {{
    background-color: #1e293b;
    color: {COLOR_CYAN};
    font-weight: 700;
    font-size: 12px;
    padding: 8px 16px;
    border-radius: 8px;
    border: 1px solid #334155;
}}

QPushButton.btn-dark:hover {{
    background-color: #273549;
    border-color: {COLOR_CYAN};
}}

/* Tüm Kartlar Koyu ve Yüksek Kontrastlı */
QFrame.dark-card, QFrame.white-card {{
    background-color: {CARD_BG};
    border-radius: 12px;
    border: 1px solid {CARD_BORDER};
}}

QLabel.card-title-dark, QLabel.card-title-light {{
    font-size: 13px;
    font-weight: 800;
    color: {TEXT_BRIGHT};
    letter-spacing: 0.3px;
}}

/* Özel İlerleme Çubuğu */
QProgressBar.custom-bar {{
    border: none;
    background-color: #0b0f17;
    border-radius: 4px;
    text-align: right;
    height: 8px;
    min-height: 8px;
    max-height: 8px;
}}

QProgressBar.custom-bar::chunk {{
    background-color: {AMBER_ACCENT};
    border-radius: 4px;
}}

/* Tablolar */
QTableWidget {{
    background-color: {CARD_BG};
    color: {TEXT_MAIN};
    border: 1px solid {CARD_BORDER};
    border-radius: 8px;
    gridline-color: #1e2535;
    selection-background-color: rgba(245, 158, 11, 0.25);
    selection-color: {TEXT_BRIGHT};
}}

QHeaderView::section {{
    background-color: #11151e;
    color: {AMBER_BRIGHT};
    font-size: 11px;
    font-weight: 800;
    border: none;
    border-bottom: 1px solid {CARD_BORDER};
    padding: 8px 6px;
    text-transform: uppercase;
    letter-spacing: 0.5px;
}}

/* Scrollbar */
QScrollBar:vertical {{
    background: transparent;
    width: 6px;
    margin: 0px;
}}
QScrollBar::handle:vertical {{
    background: #334155;
    min-height: 20px;
    border-radius: 3px;
}}
QScrollBar::handle:vertical:hover {{
    background: #475569;
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0px;
}}
"""
