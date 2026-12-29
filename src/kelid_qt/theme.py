"""Visual design tokens and Qt stylesheet translated from src/kelid/web/style.css.

The web interface is the source of truth for the dark theme: surfaces, ink,
lines, accent, semantic colours, radii, typography and rhythm are copied from
the CSS custom properties. Qt does not understand CSS variables, flexbox or
grid, so layouts live in Python and this module turns the tokens into QSS.
"""

from __future__ import annotations

from pathlib import Path

TOKENS = {
    "bg": "#08090a",
    "surface": "#0f1212",
    "surface_2": "#161a1a",
    "surface_3": "#0b0e0e",
    "ink": "#c7cecc",
    "ink_strong": "#f1f5f3",
    "ink_muted": "#8b9693",
    "border": "#242929",
    "border_strong": "#394140",
    "accent": "#39ff88",
    "accent_soft": "rgba(57, 255, 136, 0.10)",
    "accent_hover": "#63f5a1",
    "success": "#39ff88",
    "danger": "#e35d5d",
    "danger_soft": "rgba(227, 93, 93, 0.12)",
    "warning": "#e8b55a",
    "warning_soft": "rgba(232, 181, 90, 0.11)",
    "info": "#66a3ff",
    "info_soft": "rgba(102, 163, 255, 0.11)",
    "news": "#3acbd0",
    "radius": "10px",
    "radius_sm": "7px",
    "radius_lg": "16px",
    "sidebar_w": "244px",
    "header_h": "60px",
    "font_fa": '"Vazirmatn", "Vazir", "Noto Sans Arabic", "Tahoma", sans-serif',
    "font_latin": '"Hack", "DejaVu Sans Mono", "Liberation Mono", monospace',
    "font_size": "14px",
}

ASSETS = Path(__file__).resolve().parent / "assets"
CHECK_SVG = (ASSETS / "check.svg").as_posix()
CHEVRON_SVG = (ASSETS / "chevron-down.svg").as_posix()


def build_qss(lang: str = "fa") -> str:
    """Return a complete Qt stylesheet for the selected interface language."""
    t = TOKENS
    font = t["font_latin"] if lang == "en" else t["font_fa"]
    sidebar_border = "border-left" if lang == "fa" else "border-right"
    nav_align = "right" if lang == "fa" else "left"
    return f"""
* {{
    outline: 0;
}}
QWidget {{
    background: transparent;
    color: {t['ink']};
    font-family: {font};
    font-size: {t['font_size']};
    selection-background-color: {t['accent']};
    selection-color: #04140a;
}}
QMainWindow, QWidget#RootWindow {{
    background-color: {t['bg']};
}}
QToolTip {{
    background-color: {t['surface_2']};
    color: {t['ink_strong']};
    border: 1px solid {t['border_strong']};
    border-radius: 6px;
    padding: 6px 9px;
}}
QFrame#AppHeader {{
    background-color: {t['surface_3']};
    border: none;
    border-bottom: 1px solid {t['border']};
    min-height: {t['header_h']};
}}
QFrame#Sidebar {{
    background-color: {t['surface_3']};
    border: none;
    {sidebar_border}: 1px solid {t['border']};
}}
QFrame[card="true"] {{
    background-color: {t['surface']};
    border: 1px solid {t['border']};
    border-radius: {t['radius']};
}}
QFrame[card="true"][output="true"] {{
    border-color: rgba(57, 255, 136, 0.26);
}}
QFrame[card="true"][advanced="true"] {{
    background-color: {t['surface']};
}}
QFrame[warning="true"] {{
    background-color: {t['warning_soft']};
    border: 1px solid rgba(232, 181, 90, 0.28);
    border-{ 'right' if lang == 'fa' else 'left' }: 3px solid {t['warning']};
    border-radius: {t['radius_sm']};
}}
QFrame[info="true"] {{
    background-color: {t['info_soft']};
    border: 1px solid rgba(102, 163, 255, 0.30);
    border-{ 'right' if lang == 'fa' else 'left' }: 3px solid {t['info']};
    border-radius: {t['radius_sm']};
}}
QFrame[error="true"] {{
    background-color: {t['danger_soft']};
    border: 1px solid rgba(227, 93, 93, 0.40);
    border-radius: {t['radius_sm']};
}}
QFrame[empty="true"] {{
    background-color: {t['surface_3']};
    border: 1px dashed {t['border_strong']};
    border-radius: {t['radius_sm']};
}}
QFrame[row="true"] {{
    background-color: {t['surface_3']};
    border: 1px solid {t['border']};
    border-radius: {t['radius_sm']};
}}
QFrame[row="true"][accent="true"] {{
    border-color: rgba(57, 255, 136, 0.45);
    background-color: {t['accent_soft']};
}}
QFrame[row="true"][warn="true"] {{
    border-color: rgba(232, 181, 90, 0.35);
    background-color: {t['warning_soft']};
}}
QFrame[surface3="true"] {{
    background-color: {t['surface_3']};
    border: 1px solid {t['border']};
    border-radius: {t['radius_sm']};
}}
QFrame[progressTrack="true"] {{
    background-color: {t['surface_2']};
    border-radius: 3px;
    max-height: 6px;
}}
QFrame[progressBar="true"] {{
    background-color: {t['accent']};
    border-radius: 3px;
}}
QFrame[divider="true"] {{
    background-color: {t['border']};
    max-height: 1px;
    min-height: 1px;
    border: none;
}}
QFrame#OperationMonitor {{
    background-color: {t['surface']};
    border: 1px solid {t['border']};
    border-radius: {t['radius']};
}}
QLabel {{
    background: transparent;
    color: {t['ink']};
}}
QLabel[role="h1"] {{
    color: {t['ink_strong']};
    font-size: 22px;
    font-weight: 700;
}}
QLabel[role="h2"] {{
    color: {t['ink_strong']};
    font-size: 18px;
    font-weight: 700;
}}
QLabel[role="h3"] {{
    color: {t['ink_strong']};
    font-size: 15px;
    font-weight: 700;
}}
QLabel[role="eyebrow"] {{
    color: {t['accent']};
    font-size: 11px;
    font-weight: 600;
}}
QLabel[role="pageEyebrow"] {{
    color: {t['accent']};
    font-family: {t['font_latin']};
    font-size: 11px;
}}
QLabel[role="strong"] {{
    color: {t['ink_strong']};
    font-weight: 600;
}}
QLabel[role="muted"] {{
    color: {t['ink_muted']};
    font-size: 12px;
}}
QLabel[role="micro"] {{
    color: {t['ink_muted']};
    font-size: 11px;
}}
QLabel[role="label"] {{
    color: {t['ink']};
    font-size: 12px;
    font-weight: 600;
}}
QLabel[role="warning"] {{
    color: {t['ink']};
    font-size: 12px;
}}
QLabel[role="error"] {{
    color: #ff9090;
    font-size: 12px;
}}
QLabel[role="ok"] {{
    color: {t['accent']};
    font-weight: 600;
}}
QLabel[role="bad"] {{
    color: {t['danger']};
    font-weight: 600;
}}
QLabel[role="warn"] {{
    color: {t['warning']};
}}
QLabel[role="info"] {{
    color: {t['info']};
}}
QLabel[role="fingerprint"], QLabel[role="mono"] {{
    font-family: {t['font_latin']};
    color: {t['ink_muted']};
    font-size: 11px;
}}
QLabel[role="brand"] {{
    color: {t['ink_strong']};
    font-family: {t['font_latin']};
    font-size: 14px;
    font-weight: 700;
}}
QLabel[role="navGroup"] {{
    color: {t['ink_muted']};
    padding: 2px 12px;
    font-size: 11px;
}}
QPushButton[nav="true"] QLabel[role="navCaption"] {{
    color: {t['ink_muted']};
    font-size: 13px;
}}
QPushButton[nav="true"] QLabel[role="navCaption"][active="true"] {{
    color: {t['accent']};
    font-weight: 600;
}}
QLabel[role="version"] {{
    color: {t['ink_muted']};
    font-size: 11px;
}}
QLabel[role="statusOnline"] {{ color: {t['accent']}; font-size: 11px; }}
QLabel[role="statusOffline"] {{ color: {t['danger']}; font-size: 11px; }}
QLabel[role="statusUnknown"] {{ color: {t['warning']}; font-size: 11px; }}
QLabel[role="makers"] {{
    color: {t['ink_muted']};
    font-size: 11px;
}}
QLabel[role="blockLetter"] {{
    color: {t['accent']};
    background-color: {t['surface_2']};
    border: 1px solid {t['border_strong']};
    border-radius: 6px;
    font-family: {t['font_latin']};
    font-size: 11px;
    font-weight: 700;
    min-width: 24px;
    max-width: 24px;
    min-height: 24px;
    max-height: 24px;
    qproperty-alignment: AlignCenter;
}}
QLabel[role="tag"] {{
    background-color: {t['surface_2']};
    border: 1px solid {t['border']};
    border-radius: 11px;
    color: {t['ink_muted']};
    font-size: 10px;
    padding: 2px 9px;
}}
QLabel[role="tagGreen"] {{
    background-color: {t['accent_soft']};
    border: 1px solid rgba(57, 255, 136, 0.30);
    border-radius: 11px;
    color: {t['accent']};
    font-size: 10px;
    padding: 2px 9px;
}}
QLabel[role="tagWarn"] {{
    background-color: {t['warning_soft']};
    border: 1px solid rgba(232, 181, 90, 0.30);
    border-radius: 11px;
    color: {t['warning']};
    font-size: 10px;
    padding: 2px 9px;
}}
QLabel[role="tagDanger"] {{
    background-color: {t['danger_soft']};
    border: 1px solid rgba(227, 93, 93, 0.35);
    border-radius: 11px;
    color: {t['danger']};
    font-size: 10px;
    padding: 2px 9px;
}}
QLabel[role="tagInfo"] {{
    background-color: {t['info_soft']};
    border: 1px solid rgba(102, 163, 255, 0.30);
    border-radius: 11px;
    color: {t['info']};
    font-size: 10px;
    padding: 2px 9px;
}}
QLabel[indicatorState="ok"] {{ color: {t['success']}; font-weight: 700; }}
QLabel[indicatorState="warn"] {{ color: {t['warning']}; font-weight: 700; }}
QLabel[indicatorState="bad"] {{ color: {t['danger']}; font-weight: 700; }}
QLabel[indicatorState="info"] {{ color: {t['info']}; font-weight: 700; }}
QLabel[indicatorState="unknown"] {{ color: {t['ink_muted']}; font-weight: 700; }}

QPushButton {{
    background-color: {t['surface_2']};
    color: {t['ink_strong']};
    border: 1px solid transparent;
    border-radius: {t['radius_sm']};
    min-height: 26px;
    padding: 8px 14px;
    font-size: 13px;
    font-weight: 600;
}}
QPushButton:hover {{
    background-color: #1d2323;
}}
QPushButton:pressed {{
    background-color: {t['surface_3']};
}}
QPushButton:disabled {{
    color: #6b7573;
    background-color: #111515;
    border-color: {t['border']};
}}
QPushButton[kind="primary"] {{
    background-color: {t['accent']};
    border-color: {t['accent']};
    color: #04140a;
}}
QPushButton[kind="primary"]:hover {{
    background-color: {t['accent_hover']};
    border-color: {t['accent_hover']};
}}
QPushButton[kind="outline"] {{
    background-color: transparent;
    border-color: {t['border_strong']};
    color: {t['ink_strong']};
}}
QPushButton[kind="outline"]:hover {{
    border-color: {t['accent']};
    background-color: {t['accent_soft']};
    color: {t['accent']};
}}
QPushButton[kind="quiet"] {{
    background-color: transparent;
    border-color: transparent;
    color: {t['ink_muted']};
}}
QPushButton[kind="quiet"]:hover {{
    background-color: {t['surface_2']};
    color: {t['ink_strong']};
}}
QPushButton[small="true"] {{
    padding: 5px 10px;
    min-height: 22px;
    font-size: 12px;
    border-radius: 6px;
}}
QPushButton[header="true"] {{
    background-color: transparent;
    border: 1px solid transparent;
    color: {t['ink_muted']};
    padding: 6px 10px;
    font-weight: 400;
}}
QPushButton[header="true"]:hover {{
    background-color: {t['surface_2']};
    color: {t['ink_strong']};
}}
QPushButton[lang="true"] {{
    background-color: transparent;
    border: 1px solid {t['border']};
    color: {t['ink']};
    font-family: {t['font_latin']};
    font-weight: 700;
    min-width: 38px;
}}
QPushButton[nav="true"] {{
    min-height: 38px;
    background-color: transparent;
    border: none;
    border-radius: 9px;
    color: {t['ink_muted']};
    font-weight: 400;
    font-size: 13px;
    padding: 0;
}}
QPushButton[nav="true"]:hover {{
    background-color: {t['surface_2']};
    color: {t['ink_strong']};
}}
QPushButton[nav="true"]:checked {{
    background-color: {t['accent_soft']};
    color: {t['accent']};
    font-weight: 600;
}}
QPushButton[opTile="true"] {{
    background-color: {t['surface_3']};
    border: 1px solid {t['border']};
    border-radius: {t['radius_sm']};
    color: {t['ink']};
    font-weight: 400;
    text-align: {nav_align};
    padding: 12px 14px;
}}
QPushButton[opTile="true"]:hover {{
    border-color: rgba(57, 255, 136, 0.45);
    background-color: {t['surface_2']};
}}
QPushButton[opTile="true"] QLabel {{ color: {t['ink']}; }}
QPushButton[segment="true"] {{
    background-color: transparent;
    border-color: transparent;
    color: {t['ink_muted']};
    font-weight: 400;
    padding: 5px 14px;
}}
QPushButton[segment="true"]:checked {{
    background-color: {t['surface_2']};
    border-color: {t['border_strong']};
    color: {t['ink_strong']};
    font-weight: 600;
}}
QPushButton[link="true"] {{
    background-color: transparent;
    border: none;
    color: {t['accent']};
    padding: 0;
    min-height: 0;
    font-weight: 400;
    text-decoration: underline;
}}
QPushButton[choice="true"] {{
    background-color: {t['surface_3']};
    border: 1px solid {t['border']};
    border-radius: {t['radius_sm']};
    color: {t['ink']};
    font-weight: 400;
    text-align: {nav_align};
    padding: 10px 14px;
}}
QPushButton[choice="true"]:hover {{
    border-color: {t['accent']};
    background-color: {t['accent_soft']};
}}
QPushButton[palette="true"] {{
    background-color: transparent;
    border: 1px solid transparent;
    color: {t['ink']};
    font-weight: 400;
    text-align: {nav_align};
    padding: 9px 12px;
}}
QPushButton[palette="true"]:hover {{
    background-color: {t['accent_soft']};
    border-color: rgba(57, 255, 136, 0.30);
    color: {t['ink_strong']};
}}

QLineEdit, QTextEdit, QPlainTextEdit, QComboBox, QSpinBox {{
    background-color: {t['surface_3']};
    color: {t['ink_strong']};
    border: 1px solid {t['border']};
    border-radius: {t['radius_sm']};
    padding: 8px 11px;
    min-height: 22px;
    selection-background-color: rgba(57, 255, 136, 0.30);
}}
QTextEdit, QPlainTextEdit {{
    line-height: 180%;
}}
QTextBrowser {{ min-height: 360px; padding: 12px; }}
QLineEdit:hover, QTextEdit:hover, QPlainTextEdit:hover, QComboBox:hover {{
    border-color: {t['border_strong']};
}}
QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QComboBox:focus {{
    border: 1px solid {t['accent']};
}}
QLineEdit[invalid="true"], QTextEdit[invalid="true"], QComboBox[invalid="true"] {{
    border: 1px solid {t['danger']};
}}
QLineEdit:disabled, QTextEdit:disabled, QComboBox:disabled {{
    color: {t['ink_muted']};
    background-color: #0e1111;
}}
QLineEdit[readOnly="true"], QTextEdit[readOnly="true"] {{
    color: {t['ink']};
}}
QLineEdit[mono="true"], QTextEdit[mono="true"], QPlainTextEdit[mono="true"],
QComboBox[mono="true"], QComboBox[mono="true"] QAbstractItemView {{
    font-family: {t['font_latin']};
    font-size: 12px;
}}
QComboBox {{
    padding-{ 'left' if lang == 'fa' else 'right' }: 30px;
}}
QComboBox::drop-down {{
    subcontrol-origin: padding;
    subcontrol-position: center { 'left' if lang == 'fa' else 'right' };
    width: 28px;
    border: none;
    background: transparent;
}}
QComboBox::down-arrow {{
    image: url("{CHEVRON_SVG}");
    width: 14px;
    height: 14px;
}}
QComboBox QAbstractItemView {{
    background-color: {t['surface_2']};
    color: {t['ink']};
    border: 1px solid {t['border_strong']};
    border-radius: 6px;
    padding: 4px;
    outline: 0;
    selection-background-color: {t['accent_soft']};
    selection-color: {t['ink_strong']};
}}

QCheckBox {{
    color: {t['ink']};
    spacing: 9px;
    font-size: 12px;
}}
QCheckBox::indicator {{
    width: 16px;
    height: 16px;
    border: 1px solid {t['border_strong']};
    border-radius: 4px;
    background-color: {t['surface_3']};
}}
QCheckBox::indicator:hover {{
    border-color: {t['accent']};
}}
QCheckBox::indicator:checked {{
    background-color: {t['accent']};
    border-color: {t['accent']};
    image: url("{CHECK_SVG}");
}}

QScrollArea {{
    border: none;
    background: transparent;
}}
QScrollArea > QWidget > QWidget {{
    background: transparent;
}}
QScrollBar:vertical {{
    background: transparent;
    width: 10px;
    margin: 0;
}}
QScrollBar::handle:vertical {{
    background: #2b3332;
    border-radius: 5px;
    border: 2px solid {t['bg']};
    min-height: 28px;
}}
QScrollBar::handle:vertical:hover {{ background: #3b4644; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
QScrollBar:horizontal {{
    background: transparent;
    height: 10px;
    margin: 0;
}}
QScrollBar::handle:horizontal {{
    background: #2b3332;
    border-radius: 5px;
    border: 2px solid {t['bg']};
    min-width: 28px;
}}
QScrollBar::handle:horizontal:hover {{ background: #3b4644; }}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0; }}
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{ background: transparent; }}

QTableWidget, QTableView {{
    background-color: {t['surface_3']};
    alternate-background-color: {t['surface_3']};
    border: 1px solid {t['border']};
    border-radius: {t['radius_sm']};
    gridline-color: {t['border']};
    color: {t['ink']};
    selection-background-color: {t['accent_soft']};
    selection-color: {t['ink_strong']};
}}
QHeaderView::section {{
    background-color: {t['surface_2']};
    color: {t['ink_muted']};
    border: none;
    border-bottom: 1px solid {t['border']};
    padding: 8px 10px;
    font-size: 11px;
    font-weight: 600;
}}
QTableCornerButton::section {{
    background-color: {t['surface_2']};
    border: none;
}}
QProgressBar {{
    background-color: {t['surface_2']};
    border: none;
    border-radius: 4px;
    max-height: 8px;
    min-height: 8px;
    text-align: center;
    color: transparent;
}}
QProgressBar::chunk {{
    background-color: {t['accent']};
    border-radius: 4px;
}}

QDialog {{
    background-color: {t['surface']};
    color: {t['ink']};
}}
QDialog#FramelessDialog {{
    background: transparent;
}}
QFrame#ModalContent {{
    background-color: {t['surface']};
    border: 1px solid {t['border_strong']};
    border-radius: {t['radius_lg']};
}}
QFrame#Toast {{
    background-color: {t['surface_2']};
    border: 1px solid {t['border_strong']};
    border-radius: {t['radius']};
}}
QFrame#Toast[toastKind="success"] {{ border-color: rgba(57, 255, 136, 0.45); }}
QFrame#Toast[toastKind="error"] {{ border-color: rgba(227, 93, 93, 0.55); }}
QFrame#Toast[toastKind="warn"] {{ border-color: rgba(232, 181, 90, 0.50); }}
QFrame#Toast[toastKind="info"] {{ border-color: rgba(102, 163, 255, 0.50); }}
QLabel#ToastLabel {{
    color: {t['ink_strong']};
    font-size: 12px;
}}
QFrame#CardHeading {{ background: transparent; }}
QFrame#NavGroup {{ background: transparent; }}
QFrame#HeaderBrand {{ background: transparent; }}
QFrame#SidebarFooter {{ background: transparent; border-top: 1px solid {t['border']}; }}
QFrame#PageHeader {{ background: transparent; border-bottom: 1px solid {t['border']}; }}
QFrame#MessageNotes {{ background: transparent; border-top: 1px solid {t['border']}; }}
QFrame#FileLine {{ background-color: {t['surface_3']}; border: 1px solid {t['border']}; border-radius: {t['radius_sm']}; }}
QFrame#ListRow {{
    background-color: {t['surface_3']};
    border: 1px solid {t['border']};
    border-radius: {t['radius_sm']};
}}
QFrame#ListRow[accent="true"] {{
    border-{ 'right' if lang == 'fa' else 'left' }: 3px solid {t['accent']};
}}
QFrame#ListRow[info="true"] {{
    border-{ 'right' if lang == 'fa' else 'left' }: 3px solid {t['info']};
}}
QFrame#ListRow[signature="ok"] {{ border-color: rgba(57, 255, 136, 0.35); }}
QFrame#ListRow[signature="bad"] {{
    border-color: rgba(227, 93, 93, 0.45);
    background-color: {t['danger_soft']};
}}
QFrame#ListRow[signature="unknown"] {{
    border-color: rgba(232, 181, 90, 0.35);
    background-color: {t['warning_soft']};
}}
QFrame#ListRow[signature="news"] {{ border-color: rgba(58, 203, 208, 0.40); }}
QFrame#Indicator {{
    background-color: {t['surface_3']};
    border: 1px solid {t['border']};
    border-radius: {t['radius_sm']};
}}
QFrame#IdentityCell {{
    background-color: {t['surface_3']};
    border: 1px solid {t['border']};
    border-radius: {t['radius_sm']};
}}
QFrame#SelectionRow {{
    background-color: {t['surface_3']};
    border: 1px solid {t['border']};
    border-radius: {t['radius_sm']};
}}
QFrame#SelectionRow:hover {{ border-color: {t['border_strong']}; }}
QFrame#SignatureBox {{
    background-color: {t['surface_3']};
    border: 1px solid {t['border']};
    border-radius: {t['radius_sm']};
}}
QFrame#InspectRow {{
    background: transparent;
    border-bottom: 1px solid {t['border']};
}}
QLabel#EmptyHint {{
    background-color: {t['surface_3']};
    border: 1px dashed {t['border_strong']};
    border-radius: {t['radius_sm']};
    color: {t['ink_muted']};
    font-size: 12px;
    padding: 12px;
}}
QLabel#BrandNative {{ color: {t['ink_muted']}; font-size: 10px; }}
QLabel#BrandNative[hidden="true"] {{ color: transparent; max-height: 0; }}
"""


def apply_theme(app, lang: str = "fa") -> None:
    """Apply the generated stylesheet to a QApplication."""
    app.setStyleSheet(build_qss(lang))
