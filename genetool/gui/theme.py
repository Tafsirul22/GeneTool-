"""Botanical Scientific Theme for GeneTool Workstation.
Implements the exact color palette, design tokens, and visual styling specified in the GeneTool UI Design System:
- Forest Green (#073B35), Deep Teal (#006B55), Emerald (#0E8F72), Mint (#BCE8D7)
- Warm Off-White (#F7F9F5), White (#FFFFFF), Pale Sage (#E7F2EC), Muted Sage Border (#D8E4DD)
- Module Functional Accents: Blue (Sequence), Teal (Library), Amber (Protein), Violet (Phylo)
"""

from __future__ import annotations
from PySide6.QtCore import Qt, QRectF
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QBrush, QPixmap, QPalette
from PySide6.QtWidgets import QWidget

# ============================================================================
# DESIGN SYSTEM TOKENS (CSS / Python Shared Constants)
# ============================================================================

# Primary Greens & Brand
BRAND_FOREST = "#0B5D4B"      # Main sidebar, dark navigation, strong emphasis
BRAND_TEAL = "#0F766E"        # Primary buttons, selected states, active controls
BRAND_EMERALD = "#10B981"     # Progress bars, success indicators, highlights
BRAND_SAGE = "#84CC96"        # Sage accent & borders
BRAND_MINT = "#DCF4EA"        # Selected backgrounds, illustrations, subtle highlights

# Backgrounds and Neutrals
SURFACE_APP = "#F8FBF7"       # Off-white main application canvas
SURFACE_CARD = "#FFFFFF"      # White cards, editors, tables, dialogs
SURFACE_SAGE = "#EDF6F1"      # Pale Sage: secondary panels and hover states
BORDER_DEFAULT = "#D7E6DD"    # Muted Sage Border: card borders, dividers, field outlines

# Text Colors
TEXT_PRIMARY = "#0F2822"      # Deep forest dark text for maximum readability
TEXT_SECONDARY = "#475569"    # Slate secondary text
TEXT_MUTED = "#64748B"        # Subdued labels and placeholders
TEXT_ON_DARK = "#FFFFFF"      # High contrast white for dark surfaces

# Module Functional Accents
ACCENT_SEQUENCE = "#2563EB"   # Blue accent for sequence workspace
BG_SEQUENCE = "#EFF6FF"
BORDER_SEQUENCE = "#DBEAFE"

ACCENT_LIBRARY = "#0F766E"    # Teal accent for local library
BG_LIBRARY = "#F0FDFA"
BORDER_LIBRARY = "#CCFBF1"

ACCENT_PROTEIN = "#F59E0B"    # Amber accent for transcript & protein tools
BG_PROTEIN = "#FFFBEB"
BORDER_PROTEIN = "#FEF3C7"

ACCENT_PHYLOGENY = "#7C3AED"  # Violet accent for phylogenetics & trees
BG_PHYLOGENY = "#F5F3FF"
BORDER_PHYLOGENY = "#EDE9FE"

# Status & Feedback
STATUS_SUCCESS = "#10B981"    # Completed operation
STATUS_WARNING = "#F59E0B"    # Nonfatal issue
STATUS_ERROR = "#EF4444"      # Failed task
FOCUS_RING = "#0F766E"        # Visible focus ring

# Shapes & Geometry
RADIUS_CARD = "14px"
RADIUS_CONTROL = "8px"
RADIUS_PILL = "16px"
BORDER_WIDTH = "1px"


# ============================================================================
# LIGHT THEME STYLESHEET (Botanical Scientific Workstation)
# ============================================================================



# ============================================================================
# THEME TOKEN SETS
# ----------------------------------------------------------------------------
# One stylesheet template (_QSS_TEMPLATE) is rendered against a token set, so
# light and dark can never drift apart. To restyle the app, change a token
# here -- never hard-code a colour in a view's setStyleSheet() call.
# ============================================================================

LIGHT_TOKENS = {
    # Fills that carry white text. Kept apart from BRAND_TEAL, which also
    # draws focus rings and tab underlines, so text contrast can be held at
    # 4.5:1 or better without darkening those accents.
    "PRIMARY_FILL": "#0F766E",        # white text 5.47:1
    "PRIMARY_FILL_HOVER": "#005644",  # white text 8.70:1
    "NAV_ACTIVE_TEXT": "#052E25",     # on the emerald active-nav pill, 5.9:1
    # Brand
    "BRAND_FOREST": "#0B5D4B",
    "BRAND_TEAL": "#0F766E",
    "BRAND_EMERALD": "#10B981",
    # Surfaces
    "SURFACE_APP": "#F8FBF7",
    "SURFACE_CARD": "#FFFFFF",
    "SURFACE_SAGE": "#EDF6F1",
    "CARD_HOVER_BG": "#FDFFFD",
    "HOVER_SAGE": "#E7F2EC",
    "HOVER_SUBTLE": "#DDEBE3",
    "ALT_ROW_BG": "#FAFCFA",
    "SELECTION_BG": "#E1F3EA",
    "TAB_HOVER_BG": "#DCEDE4",
    # Borders
    "BORDER_DEFAULT": "#D7E6DD",
    "BORDER_STRONG": "#C0D3C9",
    "GRID_LINE": "#EDF3F0",
    # Text
    "TEXT_PRIMARY": "#0F2822",
    "TEXT_SECONDARY": "#475569",
    "TEXT_ON_DARK": "#FFFFFF",
    # Sidebar / navigation
    "SIDEBAR_BORDER": "#052B26",
    "NAV_HOVER_BG": "#0B4F47",
    "NAV_TEXT": "#B3D8CD",
    "NAV_SECTION_TEXT": "#A6CEC3",
    # Controls
    "FIELD_FOCUS_BG": "#FFFFFF",
    "PRIMARY_HOVER": "#005644",
    "PRIMARY_PRESSED": "#004737",
    "DISABLED_BG": "#AEC2B8",
    "SCROLL_HANDLE": "#BDD1C6",
    "SCROLL_HANDLE_HOVER": "#9FB8AC",
    # Status
    "STATUS_SUCCESS": "#10B981",
    "STATUS_WARNING": "#F59E0B",
    "STATUS_ERROR": "#EF4444",
    "SUCCESS_DEEP": "#10663E",
    "WARNING_DEEP": "#9A6214",
    "ERROR_DEEP": "#A8333F",
    # Dialogs
    "DIALOG_BG": "#FFFFFF",
    "DIALOG_TEXT": "#0F172A",
    "DIALOG_FIELD_BG": "#F8FBF7",
    "DIALOG_FIELD_BORDER": "#D7E6DD",
    "DIALOG_BTN_TEXT": "#FFFFFF",
    "DIALOG_BTN_PRESSED": "#083E32",
    # Alert banner
    "WARN_BANNER_BG": "#FFF3CD",
    "WARN_BANNER_BORDER": "#FFE69C",
    "WARN_BANNER_TEXT": "#664D03",
    # Semantic (view-level themed() styles)
    "MINT_BG": "#BCE8D7",
    "MINT_SOFT": "#DCF4EA",
    "MINT_BORDER": "#B2DDD0",
    "WARN_BG": "#FEF3C7",
    "WARN_BG_SOFT": "#FFF8E9",
    "WARN_BG_TINT": "#FFFDF5",
    "WARN_BORDER": "#F4E5C3",
    "WARN_BORDER_SOFT": "#FDE68A",
    "WARN_TEXT_DEEP": "#92400E",
    "WARN_TEXT_MID": "#B45309",
    "WARN_TEXT_AMBER": "#C47A12",
    "WARN_BG_DEEP": "#78350F",
    "ERROR_BG": "#FEE2E2",
    "ERROR_TEXT_DEEP": "#991B1B",
    "ERROR_SOFT": "#F87171",
    "SUCCESS_BG": "#D1FAE5",
    "SUCCESS_BG_SOFT": "#A7F3D0",
    "SUCCESS_TEXT_DEEP": "#047857",
    "SUCCESS_TEXT_DEEPER": "#065F46",
    "INFO_BG": "#E0F2FE",
    "INFO_TEXT": "#0E7490",
    "INFO_TEXT_DEEP": "#0369A1",
    "VIOLET_TEXT": "#4338CA",
    "BRAND_TEAL_DEEP": "#006B55",
    "BRAND_TEAL_BRIGHT": "#0D9488",
    "BRAND_FOREST_DEEPEST": "#071D1A",
    "SURFACE_SUBTLE": "#F2F8F5",
    "SURFACE_SUBTLE2": "#E8F0EC",
    "SURFACE_TINT": "#F4F9F6",
    "SURFACE_TINT2": "#F0F4F2",
    "BORDER_SOFT": "#D6E8DF",
    "NEUTRAL_BORDER": "#E2E8F0",
    "NEUTRAL_BG": "#F1F5F9",
    "NEUTRAL_BORDER2": "#CBD5E1",
    "TEXT_MUTED": "#64748B",
    "TEXT_MUTED2": "#9CA3AF",
    "TEXT_MUTED3": "#6B7280",
    "TEXT_SLATE": "#334155",
    "TEXT_BRAND": "#0B5D4B",
    "BG_LIBRARY": "#F0FDFA",
    "ACCENT_LIBRARY": "#0F766E",
    "BORDER_LIBRARY": "#CCFBF1",
    "BG_SEQUENCE": "#EFF6FF",
    "ACCENT_SEQUENCE": "#2563EB",
    "BORDER_SEQUENCE": "#DBEAFE",
    "BG_PROTEIN": "#FFFBEB",
    "ACCENT_PROTEIN": "#F59E0B",
    "BORDER_PROTEIN": "#FEF3C7",
    "BG_PHYLOGENY": "#F5F3FF",
    "ACCENT_PHYLOGENY": "#7C3AED",
    "BORDER_PHYLOGENY": "#EDE9FE",
    "BRAND_MINT": "#DCF4EA",
    "BRAND_SAGE": "#84CC96",
    "ACCENT_GREEN_FILL": "#065F46",
    "ACCENT_CYAN_FILL": "#0E7490",
    "ACCENT_VIOLET_FILL": "#4338CA",
    "DANGER_FILL": "#B3261E",
    "DANGER_FILL_HOVER": "#8F1D17",
    "WARNING_FILL": "#9A6300",
    "WARNING_FILL_HOVER": "#7C4F00",
    # Type, weight and spacing scale. Identical in both themes: these are
    # structure, not colour.
    "TEXT_2XS": "10px",
    "TEXT_XS": "11px",
    "TEXT_SM": "12px",
    "TEXT_BASE": "13px",
    "TEXT_MD": "15px",
    "TEXT_LG": "18px",
    "TEXT_XL": "22px",
    "WEIGHT_NORMAL": "500",
    "WEIGHT_MEDIUM": "600",
    "WEIGHT_STRONG": "700",
    "SPACE_1": "4px",
    "SPACE_2": "8px",
    "SPACE_3": "12px",
    "SPACE_4": "16px",
    "SPACE_5": "20px",
    "SPACE_6": "24px",
    # Geometry
    "RADIUS_CARD": "14px",
    "RADIUS_CONTROL": "8px",
    "BORDER_WIDTH": "1px",
    # --- Reference-art accents: the lime call to action, and the six
    # tool-family colours the Home cards use. ---
    "ACCENT_LIME": "#3F7A12",
    "ACCENT_LIME_HOVER": "#356810",
    "ACCENT_LIME_TEXT": "#FFFFFF",
    "HERO_BG": "#F4FAF6",
    "HERO_BORDER": "#CFE3D6",
    "SEARCH_BG": "#FFFFFF",
    "SEARCH_BORDER": "#0F766E",
    "CAT_GREEN": "#3F7A12",
    "CAT_GREEN_BG": "#F0F9E4",
    "CAT_TEAL": "#0F766E",
    "CAT_TEAL_BG": "#E6F6F3",
    "CAT_PURPLE": "#6D28D9",
    "CAT_PURPLE_BG": "#F3EDFD",
    "CAT_AMBER": "#92600A",
    "CAT_AMBER_BG": "#FDF4E3",
    "CAT_RED": "#BE3A3E",
    "CAT_RED_BG": "#FDEEEE",
    "CAT_BLUE": "#15689E",
    "CAT_BLUE_BG": "#EAF4FC",
}

DARK_TOKENS = {
    # White text needs a deeper teal than the dark theme's accent: #14A88C
    # managed only 3.0:1, and its lighter hover 2.4:1.
    "PRIMARY_FILL": "#0E7C45",        # white text 5.06:1
    "PRIMARY_FILL_HOVER": "#0A5E34",  # white text 6.44:1
    "NAV_ACTIVE_TEXT": "#FFFFFF",     # on the emerald active-nav pill, 6.4:1
    # Brand -- lifted for contrast against dark surfaces
    "BRAND_FOREST": "#00130D",
    "BRAND_TEAL": "#0FA87F",
    "BRAND_EMERALD": "#016439",
    # Surfaces -- deep botanical slate
    "SURFACE_APP": "#001A11",
    "SURFACE_CARD": "#012815",
    "SURFACE_SAGE": "#00331D",
    "CARD_HOVER_BG": "#01331E",
    "HOVER_SAGE": "#013A22",
    "HOVER_SUBTLE": "#014227",
    "ALT_ROW_BG": "#011F14",
    "SELECTION_BG": "#015233",
    "TAB_HOVER_BG": "#01331E",
    # Borders
    "BORDER_DEFAULT": "#0A4028",
    "BORDER_STRONG": "#0E5C39",
    "GRID_LINE": "#06281A",
    # Text
    "TEXT_PRIMARY": "#E6F7EC",
    "TEXT_SECONDARY": "#9FC9B2",
    "TEXT_ON_DARK": "#FFFFFF",
    # Sidebar / navigation
    "SIDEBAR_BORDER": "#000D08",
    "NAV_HOVER_BG": "#013D24",
    "NAV_TEXT": "#B6DCC6",
    "NAV_SECTION_TEXT": "#7FB89C",
    # Controls
    "FIELD_FOCUS_BG": "#002417",
    "PRIMARY_HOVER": "#17BE9C",
    "PRIMARY_PRESSED": "#0E7D68",
    "DISABLED_BG": "#2C443C",
    "SCROLL_HANDLE": "#0C4A2E",
    "SCROLL_HANDLE_HOVER": "#11633D",
    # Status -- brightened so they read on dark
    "STATUS_SUCCESS": "#34D399",
    "STATUS_WARNING": "#FBBF24",
    "STATUS_ERROR": "#F87171",
    "SUCCESS_DEEP": "#6EE7B7",
    "WARNING_DEEP": "#FCD34D",
    "ERROR_DEEP": "#FCA5A5",
    # Dialogs
    "DIALOG_BG": "#012815",
    "DIALOG_TEXT": "#E8F3ED",
    "DIALOG_FIELD_BG": "#001A11",
    "DIALOG_FIELD_BORDER": "#0A4028",
    "DIALOG_BTN_TEXT": "#FFFFFF",
    "DIALOG_BTN_PRESSED": "#0A4A3C",
    # Alert banner
    "WARN_BANNER_BG": "#3A2E0B",
    "WARN_BANNER_BORDER": "#5C4A12",
    "WARN_BANNER_TEXT": "#FCD34D",
    # Semantic (view-level themed() styles)
    "MINT_BG": "#1E4A3E",
    "MINT_SOFT": "#17382F",
    "MINT_BORDER": "#2C6354",
    "WARN_BG": "#3A2E0B",
    "WARN_BG_SOFT": "#2E2509",
    "WARN_BG_TINT": "#241C07",
    "WARN_BORDER": "#5C4A12",
    "WARN_BORDER_SOFT": "#6B5614",
    "WARN_TEXT_DEEP": "#FCD34D",
    "WARN_TEXT_MID": "#FBBF24",
    "WARN_TEXT_AMBER": "#F6C354",
    "WARN_BG_DEEP": "#78350F",
    "ERROR_BG": "#3B1518",
    "ERROR_TEXT_DEEP": "#FCA5A5",
    "ERROR_SOFT": "#F87171",
    "SUCCESS_BG": "#103B2C",
    "SUCCESS_BG_SOFT": "#17543D",
    "SUCCESS_TEXT_DEEP": "#6EE7B7",
    "SUCCESS_TEXT_DEEPER": "#A7F3D0",
    "INFO_BG": "#10303B",
    "INFO_TEXT": "#67E8F9",
    "INFO_TEXT_DEEP": "#7DD3FC",
    "VIOLET_TEXT": "#A5B4FC",
    "BRAND_TEAL_DEEP": "#14A88C",
    "BRAND_TEAL_BRIGHT": "#19C3A3",
    "BRAND_FOREST_DEEPEST": "#061512",
    "SURFACE_SUBTLE": "#152822",
    "SURFACE_SUBTLE2": "#1A2F28",
    "SURFACE_TINT": "#132420",
    "SURFACE_TINT2": "#182B25",
    "BORDER_SOFT": "#28463E",
    "NEUTRAL_BORDER": "#2C4038",
    "NEUTRAL_BG": "#17251F",
    "NEUTRAL_BORDER2": "#3A564C",
    "TEXT_MUTED": "#8FA9A0",
    "TEXT_MUTED2": "#7E948B",
    "TEXT_MUTED3": "#82968D",
    "TEXT_SLATE": "#B6CCC2",
    "TEXT_BRAND": "#7FD9C4",
    "BG_LIBRARY": "#0F2E2A",
    "ACCENT_LIBRARY": "#5EEAD4",
    "BORDER_LIBRARY": "#1C4A44",
    "BG_SEQUENCE": "#121E33",
    "ACCENT_SEQUENCE": "#93C5FD",
    "BORDER_SEQUENCE": "#1E3357",
    "BG_PROTEIN": "#2E2509",
    "ACCENT_PROTEIN": "#FBBF24",
    "BORDER_PROTEIN": "#5C4A12",
    "BG_PHYLOGENY": "#221B38",
    "ACCENT_PHYLOGENY": "#C4B5FD",
    "BORDER_PHYLOGENY": "#3B2E63",
    "BRAND_MINT": "#17382F",
    "BRAND_SAGE": "#4E9E6E",
    "ACCENT_GREEN_FILL": "#0E7A5C",
    "ACCENT_CYAN_FILL": "#11728C",
    "ACCENT_VIOLET_FILL": "#4F46E5",
    "DANGER_FILL": "#D13B32",
    "DANGER_FILL_HOVER": "#B3261E",
    "WARNING_FILL": "#A06700",
    "WARNING_FILL_HOVER": "#875700",
    # Type, weight and spacing scale. Identical in both themes: these are
    # structure, not colour.
    "TEXT_2XS": "10px",
    "TEXT_XS": "11px",
    "TEXT_SM": "12px",
    "TEXT_BASE": "13px",
    "TEXT_MD": "15px",
    "TEXT_LG": "18px",
    "TEXT_XL": "22px",
    "WEIGHT_NORMAL": "500",
    "WEIGHT_MEDIUM": "600",
    "WEIGHT_STRONG": "700",
    "SPACE_1": "4px",
    "SPACE_2": "8px",
    "SPACE_3": "12px",
    "SPACE_4": "16px",
    "SPACE_5": "20px",
    "SPACE_6": "24px",
    # Geometry
    "RADIUS_CARD": "14px",
    "RADIUS_CONTROL": "8px",
    "BORDER_WIDTH": "1px",
    # --- Reference-art accents: the lime call to action, and the six
    # tool-family colours the Home cards use. ---
    "ACCENT_LIME": "#A3E635",
    "ACCENT_LIME_HOVER": "#BEF264",
    "ACCENT_LIME_TEXT": "#06240F",
    "HERO_BG": "#001A11",
    "HERO_BORDER": "#0A4028",
    "SEARCH_BG": "#002417",
    "SEARCH_BORDER": "#6FBF35",
    "CAT_GREEN": "#8CE02A",
    "CAT_GREEN_BG": "#06260F",
    "CAT_TEAL": "#0FD6B0",
    "CAT_TEAL_BG": "#012925",
    "CAT_PURPLE": "#B56FFF",
    "CAT_PURPLE_BG": "#1B1030",
    "CAT_AMBER": "#FFC933",
    "CAT_AMBER_BG": "#2A1F04",
    "CAT_RED": "#FF7276",
    "CAT_RED_BG": "#2B0F11",
    "CAT_BLUE": "#6EC2FE",
    "CAT_BLUE_BG": "#06212F",
}


def build_stylesheet(tokens: dict) -> str:
    """Renders the single QSS template against a token set."""
    return _QSS_TEMPLATE.format(**tokens)


def tokens_for(theme_name: str) -> dict:
    """Returns the token set for 'light' or 'dark'."""
    return DARK_TOKENS if str(theme_name).lower() == "dark" else LIGHT_TOKENS


_QSS_TEMPLATE = """
/* === Global Window & Typography === */
QMainWindow {{
    background-color: {SURFACE_APP};
    color: {TEXT_PRIMARY};
    font-family: 'Segoe UI Variable Text', 'Segoe UI', system-ui, -apple-system, sans-serif;
    font-size: {TEXT_BASE};
}}

QWidget {{
    font-family: 'Segoe UI Variable Text', 'Segoe UI', system-ui, -apple-system, sans-serif;
    color: {TEXT_PRIMARY};
}}

/* === Sidebar Navigation (Deep Forest Green) === */
QWidget#sidebarContainer {{
    background-color: {BRAND_FOREST};
    border-right: 1px solid {SIDEBAR_BORDER};
}}

QWidget#sidebarContainer QLabel {{
    color: {TEXT_ON_DARK};
    background: transparent;
}}

QPushButton.navBtn {{
    background-color: transparent;
    border: none;
    border-radius: {RADIUS_CONTROL};
    color: {NAV_TEXT};
    text-align: left;
    padding: 5px {SPACE_3};
    font-size: {TEXT_BASE};
    font-weight: {WEIGHT_NORMAL};
    /* Rows were 52 px apart, so the rail needed its own scrollbar at 790 px. */
    min-height: 20px;
}}

QPushButton.navBtn:hover {{
    background-color: {NAV_HOVER_BG};
    color: {TEXT_ON_DARK};
}}

QPushButton.navBtn#activeNav {{
    background-color: {BRAND_EMERALD};
    color: {NAV_ACTIVE_TEXT};
    font-weight: {WEIGHT_MEDIUM};
}}

QLabel#navSectionHeader {{
    color: {NAV_SECTION_TEXT};
    font-size: {TEXT_XS};
    font-weight: {WEIGHT_STRONG};
    text-transform: uppercase;
    letter-spacing: 0.6px;
    padding: {SPACE_2} {SPACE_4} 2px {SPACE_4};
    background: transparent;
}}

/* === Cards and Surfaces === */
QFrame.dashboardCard, QFrame.contentCard, QFrame#projectCard {{
    background-color: {SURFACE_CARD};
    border: {BORDER_WIDTH} solid {BORDER_DEFAULT};
    border-radius: {RADIUS_CARD};
    padding: {SPACE_4};
}}

QFrame.dashboardCard:hover {{
    border: {BORDER_WIDTH} solid {BRAND_TEAL};
    background-color: {CARD_HOVER_BG};
}}

QFrame.dashboardCard QLabel, QFrame.contentCard QLabel, QFrame#projectCard QLabel {{
    background: transparent;
    border: none;
    padding: 0px;
}}

/* === Tab Widget === */
QTabWidget::pane {{
    border: {BORDER_WIDTH} solid {BORDER_DEFAULT};
    background: {SURFACE_CARD};
    border-radius: {RADIUS_CONTROL};
    top: -1px;
}}

QTabBar::tab {{
    background: {SURFACE_SAGE};
    border: {BORDER_WIDTH} solid {BORDER_DEFAULT};
    border-bottom: none;
    color: {TEXT_SECONDARY};
    padding: {SPACE_2} {SPACE_5};
    margin-right: {SPACE_1};
    border-top-left-radius: 8px;
    border-top-right-radius: 8px;
    font-weight: {WEIGHT_MEDIUM};
    font-size: {TEXT_SM};
}}

QTabBar::tab:hover {{
    background: {TAB_HOVER_BG};
    color: {TEXT_BRAND};
}}

QTabBar::tab:selected {{
    background: {SURFACE_CARD};
    color: {TEXT_BRAND};
    border: {BORDER_WIDTH} solid {BORDER_DEFAULT};
    border-bottom: 3px solid {BRAND_TEAL};
    font-weight: {WEIGHT_STRONG};
}}

/* === Data Tables & Lists === */
QTableView, QTableWidget, QListView, QTreeView {{
    background-color: {SURFACE_CARD};
    border: {BORDER_WIDTH} solid {BORDER_DEFAULT};
    border-radius: {RADIUS_CONTROL};
    gridline-color: {GRID_LINE};
    selection-background-color: {SELECTION_BG};
    selection-color: {TEXT_BRAND};
    alternate-background-color: {ALT_ROW_BG};
    outline: none;
}}

QTableView::item {{
    padding: {SPACE_2} {SPACE_3};
    border-bottom: 1px solid {GRID_LINE};
}}

QTableView::item:selected {{
    background-color: {SELECTION_BG};
    color: {TEXT_BRAND};
    font-weight: {WEIGHT_MEDIUM};
}}

QHeaderView::section {{
    background-color: {SURFACE_SAGE};
    color: {TEXT_PRIMARY};
    padding: {SPACE_2} {SPACE_2};
    min-height: 28px;
    border: none;
    border-bottom: 2px solid {BORDER_DEFAULT};
    font-size: {TEXT_XS};
    font-weight: {WEIGHT_STRONG};
    text-transform: uppercase;
}}

/* === Buttons === */
QPushButton {{
    background-color: {PRIMARY_FILL};
    color: {TEXT_ON_DARK};
    border: 1px solid {PRIMARY_HOVER};
    border-radius: {RADIUS_CONTROL};
    padding: {SPACE_2} {SPACE_4};
    font-size: {TEXT_BASE};
    font-weight: {WEIGHT_MEDIUM};
    min-height: 32px;
}}

QPushButton:hover {{
    background-color: {PRIMARY_FILL_HOVER};
}}

QPushButton:pressed {{
    background-color: {PRIMARY_PRESSED};
}}

QPushButton:disabled {{
    background-color: {DISABLED_BG};
    border-color: {DISABLED_BG};
    color: {HOVER_SAGE};
}}

QPushButton#secondaryBtn {{
    background-color: {SURFACE_SAGE};
    border: 1px solid {BORDER_DEFAULT};
    color: {TEXT_PRIMARY};
    font-weight: {WEIGHT_NORMAL};
    min-height: 32px;
}}

QPushButton#secondaryBtn:hover {{
    background-color: {HOVER_SUBTLE};
    color: {TEXT_BRAND};
    border-color: {BORDER_STRONG};
}}

QPushButton#successBtn {{
    background-color: {ACCENT_GREEN_FILL};
    border: 1px solid {SUCCESS_DEEP};
    color: {TEXT_ON_DARK};
    min-height: 32px;
}}

QPushButton#successBtn:hover {{
    background-color: {SUCCESS_DEEP};
}}

QPushButton#dangerBtn {{
    background-color: {DANGER_FILL};
    border: 1px solid {ERROR_DEEP};
    color: {TEXT_ON_DARK};
    min-height: 32px;
}}

QPushButton#dangerBtn:hover {{
    background-color: {DANGER_FILL_HOVER};
}}

QPushButton#warningBtn {{
    background-color: {WARNING_FILL};
    border: 1px solid {WARNING_DEEP};
    color: {TEXT_ON_DARK};
    min-height: 32px;
}}

QPushButton#warningBtn:hover {{
    background-color: {WARNING_FILL_HOVER};
}}

QPushButton#useLibraryBtn {{
    background-color: {PRIMARY_FILL};
    color: {TEXT_ON_DARK};
    border: 1px solid {PRIMARY_HOVER};
    border-radius: {RADIUS_CONTROL};
    padding: {SPACE_2} {SPACE_4};
    font-size: {TEXT_BASE};
    font-weight: {WEIGHT_MEDIUM};
    min-height: 32px;
}}

QPushButton#useLibraryBtn:hover {{
    background-color: {PRIMARY_FILL_HOVER};
    border-color: {BRAND_EMERALD};
}}

QPushButton#useLibraryBtn:pressed {{
    background-color: {PRIMARY_PRESSED};
}}

/* === Form Inputs === */
QLineEdit, QTextEdit, QPlainTextEdit, QSpinBox, QDoubleSpinBox, QComboBox {{
    background-color: {SURFACE_CARD};
    border: 1px solid {BORDER_DEFAULT};
    border-radius: {RADIUS_CONTROL};
    padding: {SPACE_2} {SPACE_3};
    color: {TEXT_PRIMARY};
    font-size: {TEXT_BASE};
}}

QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus {{
    border: 1px solid {BRAND_TEAL};
    background-color: {DIALOG_BG};
}}

/* Spin boxes reserve space for their steppers; without this the arrows
   are drawn over the value and "20" reads as "2C". */
QSpinBox, QDoubleSpinBox {{
    padding-right: {SPACE_6};
    min-width: 78px;
}}

QSpinBox::up-button, QDoubleSpinBox::up-button,
QSpinBox::down-button, QDoubleSpinBox::down-button {{
    subcontrol-origin: border;
    width: 20px;
    background-color: {SURFACE_SAGE};
    border-left: 1px solid {BORDER_DEFAULT};
}}

QSpinBox::up-button, QDoubleSpinBox::up-button {{
    subcontrol-position: top right;
    border-top-right-radius: {RADIUS_CONTROL};
}}

QSpinBox::down-button, QDoubleSpinBox::down-button {{
    subcontrol-position: bottom right;
    border-bottom-right-radius: {RADIUS_CONTROL};
}}

QSpinBox::up-button:hover, QDoubleSpinBox::up-button:hover,
QSpinBox::down-button:hover, QDoubleSpinBox::down-button:hover {{
    background-color: {HOVER_SAGE};
}}

QComboBox::drop-down {{
    subcontrol-origin: padding;
    subcontrol-position: top right;
    width: 24px;
    border-left: 1px solid {BORDER_DEFAULT};
}}

/* === Group Boxes === */
QGroupBox {{
    border: 1px solid {BORDER_DEFAULT};
    border-radius: {RADIUS_CONTROL};
    margin-top: {SPACE_4};
    padding-top: {SPACE_4};
    background-color: {SURFACE_CARD};
    font-weight: {WEIGHT_MEDIUM};
    color: {TEXT_PRIMARY};
}}

QGroupBox::title {{
    subcontrol-origin: margin;
    subcontrol-position: top left;
    left: 14px;
    padding: 0 6px;
    background-color: {SURFACE_CARD};
    color: {TEXT_PRIMARY};
    font-size: {TEXT_BASE};
    font-weight: {WEIGHT_STRONG};
}}

/* === Progress Bar === */
QProgressBar {{
    border: 1px solid {BORDER_DEFAULT};
    border-radius: 6px;
    text-align: center;
    background-color: {SURFACE_SAGE};
    height: 18px;
    color: {TEXT_PRIMARY};
    font-weight: {WEIGHT_STRONG};
    font-size: {TEXT_XS};
}}

QProgressBar::chunk {{
    background-color: {BRAND_EMERALD};
    border-radius: 5px;
}}

/* === Scroll Bars === */
QScrollBar:vertical {{
    border: none;
    background: {SURFACE_SAGE};
    width: 8px;
    margin: 0px;
    border-radius: 4px;
}}

QScrollBar::handle:vertical {{
    background: {SCROLL_HANDLE};
    min-height: 24px;
    border-radius: 4px;
}}

QScrollBar::handle:vertical:hover {{
    background: {SCROLL_HANDLE_HOVER};
}}

QScrollBar:horizontal {{
    border: none;
    background: {SURFACE_SAGE};
    height: 8px;
    margin: 0px;
    border-radius: 4px;
}}

QScrollBar::handle:horizontal {{
    background: {SCROLL_HANDLE};
    min-width: 24px;
    border-radius: 4px;
}}

/* === Status Bar === */
QStatusBar {{
    background: {SURFACE_APP};
    border-top: 1px solid {BORDER_DEFAULT};
    color: {TEXT_SECONDARY};
    font-size: {TEXT_SM};
}}

/* === Dialogs & Message Boxes (Ensures light surface even under Windows Dark Mode) === */
QDialog, QMessageBox {{
    background-color: {DIALOG_BG};
    color: {DIALOG_TEXT};
}}

QMessageBox QLabel, QDialog QLabel {{
    background-color: transparent;
    color: {DIALOG_TEXT};
    font-size: {TEXT_BASE};
    font-weight: {WEIGHT_NORMAL};
}}

QMessageBox QTextEdit, QMessageBox QScrollArea, QDialog QTextEdit {{
    background-color: {DIALOG_FIELD_BG};
    color: {DIALOG_TEXT};
    border: 1px solid {DIALOG_FIELD_BORDER};
    border-radius: 6px;
}}

QDialog QPushButton, QMessageBox QPushButton {{
    background-color: {BRAND_FOREST};
    color: {DIALOG_BTN_TEXT};
    border: 1px solid {BRAND_FOREST};
    border-radius: 6px;
    padding: {SPACE_2} {SPACE_5};
    font-size: {TEXT_SM};
    font-weight: {WEIGHT_MEDIUM};
    min-height: 26px;
    min-width: 65px;
}}

QDialog QPushButton:hover, QMessageBox QPushButton:hover {{
    background-color: {PRIMARY_FILL};
    border: 1px solid {BRAND_TEAL};
}}

QDialog QPushButton:pressed, QMessageBox QPushButton:pressed {{
    background-color: {DIALOG_BTN_PRESSED};
}}

QPushButton#brandHomeBtn {{
    background: transparent;
    border: none;
    color: {TEXT_PRIMARY};
    font-size: {TEXT_LG};
    font-weight: {WEIGHT_STRONG};
    padding: 2px 10px 2px 2px;
}}

QPushButton#brandHomeBtn:hover {{
    color: {ACCENT_LIME};
}}

QLabel#topPageCredit {{
    color: {TEXT_MUTED};
    font-size: {TEXT_SM};
    background: transparent;
}}

QLabel#topPageTitle {{
    color: {TEXT_SECONDARY};
    font-size: {TEXT_BASE};
    font-weight: {WEIGHT_MEDIUM};
    background: transparent;
}}

/* === Application Shell (sidebar, top bar, alert banner) === */
QScrollArea#sidebarScroll {{
    background-color: {BRAND_FOREST};
    border: none;
    border-right: 1px solid {SIDEBAR_BORDER};
}}
QScrollArea#sidebarScroll > QWidget > QWidget {{
    background-color: {BRAND_FOREST};
}}

QLabel#brandTitle {{
    color: {TEXT_ON_DARK};
    font-size: {TEXT_LG};
    font-weight: {WEIGHT_STRONG};
    letter-spacing: -0.5px;
}}
QLabel#brandSubtitle {{
    color: {NAV_TEXT};
    font-size: {TEXT_2XS};
    font-weight: {WEIGHT_STRONG};
    letter-spacing: 0.3px;
}}

QFrame#sidebarBottomBox {{
    background-color: {SIDEBAR_BORDER};
    border: 1px solid {NAV_HOVER_BG};
    border-radius: 8px;
    padding: {SPACE_2};
}}
QLabel#sidebarBadge {{
    color: {TEXT_ON_DARK};
    background-color: {ACCENT_GREEN_FILL};
    font-size: {TEXT_XS};
    font-weight: {WEIGHT_STRONG};
    padding: {SPACE_1} {SPACE_2};
    border-radius: 6px;
}}
QLabel#sidebarBadge[state="offline"] {{
    background-color: {STATUS_WARNING};
}}
QLabel#sidebarProject {{
    color: {NAV_TEXT};
    font-size: {TEXT_XS};
    font-weight: {WEIGHT_NORMAL};
}}
QLabel#sidebarVersion {{
    color: {NAV_SECTION_TEXT};
    font-size: {TEXT_XS};
    font-weight: {WEIGHT_NORMAL};
}}
QPushButton#aboutBtn {{
    background-color: transparent;
    color: {NAV_TEXT};
    border: 1px solid {NAV_HOVER_BG};
    border-radius: 4px;
    padding: {SPACE_1} {SPACE_2};
    font-size: {TEXT_XS};
    font-weight: {WEIGHT_MEDIUM};
}}
QPushButton#aboutBtn:hover {{
    background-color: {NAV_HOVER_BG};
    color: {TEXT_ON_DARK};
}}

QFrame#topGlobalBar {{
    background-color: {SURFACE_CARD};
    border-bottom: 1px solid {BORDER_DEFAULT};
    min-height: 48px;
    max-height: 48px;
}}
QLineEdit#globalSearch {{
    background-color: {SURFACE_APP};
    border: 1px solid {BORDER_DEFAULT};
    border-radius: 8px;
    padding: {SPACE_1} {SPACE_3};
    font-size: {TEXT_SM};
    color: {TEXT_PRIMARY};
}}
QLineEdit#globalSearch:focus {{
    border: 1px solid {BRAND_TEAL};
    background-color: {FIELD_FOCUS_BG};
}}
QPushButton[class="topBarBtn"] {{
    background: transparent;
    border: 1px solid {BORDER_DEFAULT};
    border-radius: 6px;
    padding: {SPACE_1} {SPACE_3};
    color: {TEXT_SECONDARY};
    font-size: {TEXT_SM};
    font-weight: {WEIGHT_MEDIUM};
    min-height: 28px;
}}
QPushButton[class="topBarBtn"]:hover {{
    background: {SURFACE_SAGE};
    color: {TEXT_BRAND};
}}

QWidget#alertBanner {{
    background-color: {WARN_BANNER_BG};
    border-bottom: 1px solid {WARN_BANNER_BORDER};
}}
QWidget#alertBanner QLabel {{
    color: {WARN_BANNER_TEXT};
    background: transparent;
}}
QWidget#alertBanner QPushButton {{
    background: transparent;
    border: none;
    font-weight: {WEIGHT_STRONG};
    color: {WARN_BANNER_TEXT};
}}

QLabel#statusTasks {{
    color: {TEXT_SECONDARY};
    font-size: {TEXT_XS};
    padding-right: {SPACE_3};
}}
"""

LIGHT_STYLE = build_stylesheet(LIGHT_TOKENS)
DARK_STYLE = build_stylesheet(DARK_TOKENS)

USE_LIBRARY_BTN_STYLE = f"""
QPushButton#useLibraryBtn {{
    background-color: {BRAND_TEAL};
    color: {TEXT_ON_DARK};
    border: 1px solid #005644;
    border-radius: {RADIUS_CONTROL};
    padding: 8px 16px;
    font-size: 13px;
    font-weight: 600;
    min-height: 32px;
}}
QPushButton#useLibraryBtn:hover {{
    background-color: {BRAND_EMERALD};
    border-color: {BRAND_EMERALD};
}}
QPushButton#useLibraryBtn:pressed {{
    background-color: #004737;
}}

/* === Dialogs & Message Boxes (Dark Theme) === */
QDialog, QMessageBox {{
    background-color: #07241F;
    color: #E6F3EE;
    border: 1px solid #16463D;
}}

QMessageBox QLabel, QDialog QLabel {{
    background-color: transparent;
    color: #E6F3EE;
    font-size: 13px;
    font-weight: 500;
}}

QMessageBox QTextEdit, QMessageBox QScrollArea, QDialog QTextEdit {{
    background-color: #041411;
    color: #E6F3EE;
    border: 1px solid #16463D;
    border-radius: 6px;
}}

QDialog QPushButton, QMessageBox QPushButton {{
    background-color: #10B981;
    color: #061A17;
    border: none;
    border-radius: 6px;
    padding: 8px 20px;
    font-size: 12px;
    font-weight: 700;
    min-height: 26px;
    min-width: 65px;
}}

QDialog QPushButton:hover, QMessageBox QPushButton:hover {{
    background-color: #34D399;
}}

QDialog QPushButton:pressed, QMessageBox QPushButton:pressed {{
    background-color: #059669;
}}
"""


# ============================================================================
# APPLICATION PALETTE BUILDERS
# ============================================================================

def create_light_palette() -> QPalette:
    """Builds a light botanical QPalette from LIGHT_TOKENS."""
    t = LIGHT_TOKENS
    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window, QColor(t["SURFACE_APP"]))
    palette.setColor(QPalette.ColorRole.WindowText, QColor(t["TEXT_PRIMARY"]))
    palette.setColor(QPalette.ColorRole.Base, QColor(t["SURFACE_CARD"]))
    palette.setColor(QPalette.ColorRole.AlternateBase, QColor(t["ALT_ROW_BG"]))
    palette.setColor(QPalette.ColorRole.ToolTipBase, QColor(t["SURFACE_CARD"]))
    palette.setColor(QPalette.ColorRole.ToolTipText, QColor(t["TEXT_PRIMARY"]))
    palette.setColor(QPalette.ColorRole.Text, QColor(t["TEXT_PRIMARY"]))
    palette.setColor(QPalette.ColorRole.Button, QColor(t["SURFACE_SAGE"]))
    palette.setColor(QPalette.ColorRole.ButtonText, QColor(t["TEXT_PRIMARY"]))
    palette.setColor(QPalette.ColorRole.BrightText, QColor(t["STATUS_ERROR"]))
    palette.setColor(QPalette.ColorRole.Link, QColor(t["BRAND_TEAL"]))
    palette.setColor(QPalette.ColorRole.Highlight, QColor(t["SELECTION_BG"]))
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor(t["BRAND_FOREST"]))
    palette.setColor(QPalette.ColorRole.PlaceholderText, QColor(t["TEXT_SECONDARY"]))
    return palette


def create_dark_palette() -> QPalette:
    """Builds a dark botanical QPalette from DARK_TOKENS."""
    t = DARK_TOKENS
    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window, QColor(t["SURFACE_APP"]))
    palette.setColor(QPalette.ColorRole.WindowText, QColor(t["TEXT_PRIMARY"]))
    palette.setColor(QPalette.ColorRole.Base, QColor(t["SURFACE_CARD"]))
    palette.setColor(QPalette.ColorRole.AlternateBase, QColor(t["ALT_ROW_BG"]))
    palette.setColor(QPalette.ColorRole.ToolTipBase, QColor(t["SURFACE_CARD"]))
    palette.setColor(QPalette.ColorRole.ToolTipText, QColor(t["TEXT_PRIMARY"]))
    palette.setColor(QPalette.ColorRole.Text, QColor(t["TEXT_PRIMARY"]))
    palette.setColor(QPalette.ColorRole.Button, QColor(t["SURFACE_SAGE"]))
    palette.setColor(QPalette.ColorRole.ButtonText, QColor(t["TEXT_PRIMARY"]))
    palette.setColor(QPalette.ColorRole.BrightText, QColor(t["STATUS_ERROR"]))
    palette.setColor(QPalette.ColorRole.Link, QColor(t["BRAND_EMERALD"]))
    palette.setColor(QPalette.ColorRole.Highlight, QColor(t["SELECTION_BG"]))
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor(t["TEXT_PRIMARY"]))
    palette.setColor(QPalette.ColorRole.PlaceholderText, QColor(t["TEXT_SECONDARY"]))
    return palette


# ============================================================================
# HELPER FUNCTIONS & WIDGET UTILITIES
# ============================================================================

def get_status_color(status_str: str) -> str:
    """Returns hexadecimal color code for table cell badges."""
    s = status_str.lower()
    if s == "completed":
        return STATUS_SUCCESS
    elif s == "cached":
        return ACCENT_LIBRARY
    elif s == "fetching":
        return ACCENT_SEQUENCE
    elif s == "needs-choice":
        return STATUS_WARNING
    elif s == "failed":
        return STATUS_ERROR
    elif s == "cancelled":
        return TEXT_MUTED
    return TEXT_SECONDARY


class CircularGaugeWidget(QWidget):
    """Publication-quality Donut GC% gauge widget matching the biological UI mockup."""

    def __init__(self, gc_pct: float = 41.2, parent=None, size: int = 120):
        super().__init__(parent)
        self.gc_pct = max(0.0, min(100.0, gc_pct))
        self.setFixedSize(size, size)

    def set_gc(self, gc_pct: float) -> None:
        self.gc_pct = max(0.0, min(100.0, gc_pct))
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        w = self.width()
        h = self.height()
        margin = 10
        rect = QRectF(margin, margin, w - 2 * margin, h - 2 * margin)
        thickness = 12.0

        # Background circle (Sage track)
        bg_pen = QPen(QColor(active_tokens()['SURFACE_SAGE']), thickness, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        p.setPen(bg_pen)
        p.drawArc(rect, 0, 360 * 16)

        # Foreground arc (Deep Teal / Emerald)
        span_angle = int(-(self.gc_pct / 100.0) * 360 * 16)
        fg_pen = QPen(QColor(active_tokens()['BRAND_TEAL']), thickness, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        p.setPen(fg_pen)
        # Start at 12 o'clock (90 degrees in Qt 16ths of a degree)
        p.drawArc(rect, 90 * 16, span_angle)

        # Center text: "GC" and "41.2%"
        p.setPen(QColor(active_tokens()['TEXT_PRIMARY']))
        f_label = QFont("Segoe UI", 9, QFont.Weight.Bold)
        p.setFont(f_label)
        p.drawText(QRectF(0, h * 0.28, w, 18), Qt.AlignmentFlag.AlignCenter, "GC")

        f_val = QFont("Segoe UI", 12, QFont.Weight.Bold)
        p.setFont(f_val)
        p.drawText(QRectF(0, h * 0.46, w, 22), Qt.AlignmentFlag.AlignCenter, f"{self.gc_pct:.1f}%")
        p.end()


class ExonDiagramWidget(QWidget):
    """Visual schematic diagram showing exons as rounded green boxes connected by introns."""

    def __init__(self, exons: list[tuple[int, int]] = None, parent=None):
        super().__init__(parent)
        # List of (start, end)
        self.exons = exons or [(1, 140), (280, 410), (520, 680), (810, 990), (1100, 1182)]
        self.setFixedHeight(44)

    def set_exons(self, exons: list[tuple[int, int]]) -> None:
        if exons:
            self.exons = exons
            self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        w = self.width()
        h = self.height()
        mid_y = h / 2.0

        # Draw connecting line (intron backbone)
        intron_pen = QPen(QColor(active_tokens()['BORDER_DEFAULT']), 2, Qt.PenStyle.SolidLine)
        p.setPen(intron_pen)
        p.drawLine(15, int(mid_y), w - 15, int(mid_y))

        # Calculate proportional exon widths
        num_exons = len(self.exons)
        if num_exons == 0:
            p.end()
            return

        avail_w = w - 40
        step = avail_w / max(1, num_exons)
        box_h = 22
        top_y = mid_y - (box_h / 2.0)

        for i, (start, end) in enumerate(self.exons):
            x = 20 + i * step
            box_w = min(step * 0.75, 75.0)

            # Draw Exon box in Emerald Green (#0E8F72) with Mint border (#BCE8D7)
            rect = QRectF(x, top_y, box_w, box_h)
            p.setBrush(QBrush(QColor(active_tokens()['BRAND_EMERALD'])))
            p.setPen(QPen(QColor(active_tokens()['BRAND_MINT']), 1.5))
            p.drawRoundedRect(rect, 6, 6)

            # Exon label
            p.setPen(QColor("#FFFFFF"))
            p.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
            p.drawText(rect, Qt.AlignmentFlag.AlignCenter, f"Exon {i+1}")

        p.end()


# ============================================================================
# RUNTIME THEME STATE
# ----------------------------------------------------------------------------
# A view that needs a local stylesheet registers it with themed(widget, tmpl).
# The template uses {TOKEN} placeholders, so the widget restyles correctly when
# the user switches theme. View code must never hard-code a colour.
# ============================================================================

import weakref as _weakref

_ACTIVE_THEME = "light"
_THEMED = []


def active_theme() -> str:
    return _ACTIVE_THEME


def active_tokens() -> dict:
    return tokens_for(_ACTIVE_THEME)


def themed(widget, template: str):
    """Applies a {TOKEN}-templated stylesheet and re-applies it on theme change."""
    _THEMED.append((_weakref.ref(widget), template))
    try:
        widget.setStyleSheet(template.format(**active_tokens()))
    except (KeyError, IndexError):
        widget.setStyleSheet(template)
    return widget


_THEME_HOOKS: list = []


def add_theme_hook(callback) -> None:
    """Register a callable to run after every theme switch.

    For things a stylesheet cannot restyle, such as a QLabel holding a
    pixmap that differs between themes.
    """
    _THEME_HOOKS.append(_weakref.WeakMethod(callback) if hasattr(callback, "__self__")
                        else _weakref.ref(callback))


def set_active_theme(name: str) -> None:
    """Switches the active token set and restyles every registered widget."""
    global _ACTIVE_THEME, _THEMED
    _ACTIVE_THEME = "dark" if str(name).lower() == "dark" else "light"
    tok = active_tokens()
    alive = []
    for ref, template in _THEMED:
        w = ref()
        if w is None:
            continue
        alive.append((ref, template))
        try:
            w.setStyleSheet(template.format(**tok))
        except (KeyError, IndexError, RuntimeError):
            pass
    _THEMED = alive

    # Icons are rasterised, so they need re-rendering rather than restyling.
    from genetool.gui.icons import retint_all

    retint_all()

    global _THEME_HOOKS
    live = []
    for ref in _THEME_HOOKS:
        fn = ref()
        if fn is None:
            continue
        live.append(ref)
        try:
            fn()
        except RuntimeError:
            pass
    _THEME_HOOKS = live
