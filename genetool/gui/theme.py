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

LIGHT_STYLE = f"""
/* === Global Window & Typography === */
QMainWindow {{
    background-color: {SURFACE_APP};
    color: {TEXT_PRIMARY};
    font-family: 'Segoe UI Variable Text', 'Segoe UI', system-ui, -apple-system, sans-serif;
    font-size: 13px;
}}

QWidget {{
    font-family: 'Segoe UI Variable Text', 'Segoe UI', system-ui, -apple-system, sans-serif;
    color: {TEXT_PRIMARY};
}}

/* === Sidebar Navigation (Deep Forest Green) === */
QWidget#sidebarContainer {{
    background-color: {BRAND_FOREST};
    border-right: 1px solid #052B26;
}}

QWidget#sidebarContainer QLabel {{
    color: {TEXT_ON_DARK};
    background: transparent;
}}

QPushButton.navBtn {{
    background-color: transparent;
    border: none;
    border-radius: {RADIUS_CONTROL};
    color: #A2CDC1;
    text-align: left;
    padding: 10px 14px;
    font-size: 13px;
    font-weight: 500;
}}

QPushButton.navBtn:hover {{
    background-color: #0B4F47;
    color: {TEXT_ON_DARK};
}}

QPushButton.navBtn#activeNav {{
    background-color: {BRAND_EMERALD};
    color: {TEXT_ON_DARK};
    font-weight: 600;
}}

QLabel#navSectionHeader {{
    color: #6C9E93;
    font-size: 11px;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.6px;
    padding: 10px 14px 4px 14px;
    background: transparent;
}}

/* === Cards and Surfaces === */
QFrame.dashboardCard, QFrame.contentCard, QFrame#projectCard {{
    background-color: {SURFACE_CARD};
    border: {BORDER_WIDTH} solid {BORDER_DEFAULT};
    border-radius: {RADIUS_CARD};
    padding: 16px;
}}

QFrame.dashboardCard:hover {{
    border: {BORDER_WIDTH} solid {BRAND_TEAL};
    background-color: #FDFFFD;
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
    padding: 8px 18px;
    margin-right: 4px;
    border-top-left-radius: 8px;
    border-top-right-radius: 8px;
    font-weight: 600;
    font-size: 12px;
}}

QTabBar::tab:hover {{
    background: #DCEDE4;
    color: {BRAND_FOREST};
}}

QTabBar::tab:selected {{
    background: {SURFACE_CARD};
    color: {BRAND_FOREST};
    border: {BORDER_WIDTH} solid {BORDER_DEFAULT};
    border-bottom: 3px solid {BRAND_TEAL};
    font-weight: 700;
}}

/* === Data Tables & Lists === */
QTableView, QTableWidget, QListView, QTreeView {{
    background-color: {SURFACE_CARD};
    border: {BORDER_WIDTH} solid {BORDER_DEFAULT};
    border-radius: {RADIUS_CONTROL};
    gridline-color: #EDF3F0;
    selection-background-color: #E1F3EA;
    selection-color: {BRAND_FOREST};
    alternate-background-color: #FAFCFA;
    outline: none;
}}

QTableView::item {{
    padding: 6px 10px;
    border-bottom: 1px solid #EDF3F0;
}}

QTableView::item:selected {{
    background-color: #E1F3EA;
    color: {BRAND_FOREST};
    font-weight: 600;
}}

QHeaderView::section {{
    background-color: {SURFACE_SAGE};
    color: {TEXT_PRIMARY};
    padding: 6px 8px;
    min-height: 28px;
    border: none;
    border-bottom: 2px solid {BORDER_DEFAULT};
    font-size: 11px;
    font-weight: 700;
    text-transform: uppercase;
}}

/* === Buttons === */
QPushButton {{
    background-color: {BRAND_TEAL};
    color: {TEXT_ON_DARK};
    border: 1px solid #005644;
    border-radius: {RADIUS_CONTROL};
    padding: 8px 16px;
    font-size: 13px;
    font-weight: 600;
    min-height: 32px;
}}

QPushButton:hover {{
    background-color: #005644;
}}

QPushButton:pressed {{
    background-color: #004737;
}}

QPushButton:disabled {{
    background-color: #AEC2B8;
    border-color: #AEC2B8;
    color: #E7F2EC;
}}

QPushButton#secondaryBtn {{
    background-color: {SURFACE_SAGE};
    border: 1px solid {BORDER_DEFAULT};
    color: {TEXT_PRIMARY};
    font-weight: 500;
    min-height: 32px;
}}

QPushButton#secondaryBtn:hover {{
    background-color: #DDEBE3;
    color: {BRAND_FOREST};
    border-color: #C0D3C9;
}}

QPushButton#successBtn {{
    background-color: {STATUS_SUCCESS};
    border: 1px solid #10663E;
    color: {TEXT_ON_DARK};
    min-height: 32px;
}}

QPushButton#successBtn:hover {{
    background-color: #10663E;
}}

QPushButton#dangerBtn {{
    background-color: {STATUS_ERROR};
    border: 1px solid #A8333F;
    color: {TEXT_ON_DARK};
    min-height: 32px;
}}

QPushButton#dangerBtn:hover {{
    background-color: #A8333F;
}}

QPushButton#warningBtn {{
    background-color: {STATUS_WARNING};
    border: 1px solid #9A6214;
    color: {TEXT_ON_DARK};
    min-height: 32px;
}}

QPushButton#warningBtn:hover {{
    background-color: #9A6214;
}}

QPushButton#useLibraryBtn {{
    background-color: {BRAND_TEAL};
    color: {TEXT_ON_DARK};
    border: 1px solid #005644;
    border-radius: {RADIUS_CONTROL};
    padding: 6px 14px;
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

/* === Form Inputs === */
QLineEdit, QTextEdit, QPlainTextEdit, QSpinBox, QComboBox {{
    background-color: {SURFACE_CARD};
    border: 1px solid {BORDER_DEFAULT};
    border-radius: {RADIUS_CONTROL};
    padding: 7px 10px;
    color: {TEXT_PRIMARY};
    font-size: 13px;
}}

QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QSpinBox:focus, QComboBox:focus {{
    border: 1px solid {BRAND_TEAL};
    background-color: #FFFFFF;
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
    margin-top: 14px;
    padding-top: 16px;
    background-color: {SURFACE_CARD};
    font-weight: 600;
    color: {TEXT_PRIMARY};
}}

QGroupBox::title {{
    subcontrol-origin: margin;
    subcontrol-position: top left;
    left: 14px;
    padding: 0 6px;
    background-color: {SURFACE_CARD};
    color: {TEXT_PRIMARY};
    font-size: 13px;
    font-weight: 700;
}}

/* === Progress Bar === */
QProgressBar {{
    border: 1px solid {BORDER_DEFAULT};
    border-radius: 6px;
    text-align: center;
    background-color: {SURFACE_SAGE};
    height: 18px;
    color: {TEXT_PRIMARY};
    font-weight: bold;
    font-size: 11px;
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
    background: #BDD1C6;
    min-height: 24px;
    border-radius: 4px;
}}

QScrollBar::handle:vertical:hover {{
    background: #9FB8AC;
}}

QScrollBar:horizontal {{
    border: none;
    background: {SURFACE_SAGE};
    height: 8px;
    margin: 0px;
    border-radius: 4px;
}}

QScrollBar::handle:horizontal {{
    background: #BDD1C6;
    min-width: 24px;
    border-radius: 4px;
}}

/* === Status Bar === */
QStatusBar {{
    background: {SURFACE_APP};
    border-top: 1px solid {BORDER_DEFAULT};
    color: {TEXT_SECONDARY};
    font-size: 12px;
}}

/* === Dialogs & Message Boxes (Ensures light surface even under Windows Dark Mode) === */
QDialog, QMessageBox {{
    background-color: #FFFFFF;
    color: #0F172A;
}}

QMessageBox QLabel, QDialog QLabel {{
    background-color: transparent;
    color: #0F172A;
    font-size: 13px;
    font-weight: 500;
}}

QMessageBox QTextEdit, QMessageBox QScrollArea, QDialog QTextEdit {{
    background-color: #F8FBF7;
    color: #0F172A;
    border: 1px solid #D7E6DD;
    border-radius: 6px;
}}

QDialog QPushButton, QMessageBox QPushButton {{
    background-color: {BRAND_FOREST};
    color: #FFFFFF;
    border: 1px solid {BRAND_FOREST};
    border-radius: 6px;
    padding: 6px 18px;
    font-size: 12px;
    font-weight: 600;
    min-height: 26px;
    min-width: 65px;
}}

QDialog QPushButton:hover, QMessageBox QPushButton:hover {{
    background-color: {BRAND_TEAL};
    border: 1px solid {BRAND_TEAL};
}}

QDialog QPushButton:pressed, QMessageBox QPushButton:pressed {{
    background-color: #083E32;
}}
"""


# ============================================================================
# DARK THEME STYLESHEET (Deep Botanical Slate)
# ============================================================================

DARK_STYLE = f"""
/* === Global Window & Typography === */
QMainWindow {{
    background-color: #061A17;
    color: #E6F3EE;
    font-family: 'Segoe UI Variable Text', 'Segoe UI', system-ui, -apple-system, sans-serif;
    font-size: 13px;
}}

QWidget {{
    font-family: 'Segoe UI Variable Text', 'Segoe UI', system-ui, -apple-system, sans-serif;
    color: #D2E7DF;
}}

/* === Sidebar Navigation === */
QWidget#sidebarContainer {{
    background-color: #031310;
    border-right: 1px solid #0C2B25;
}}

QWidget#sidebarContainer QLabel {{
    color: #FFFFFF;
    background: transparent;
}}

QPushButton.navBtn {{
    background-color: transparent;
    border: none;
    border-radius: {RADIUS_CONTROL};
    color: #7AA89B;
    text-align: left;
    padding: 10px 14px;
    font-size: 13px;
    font-weight: 500;
}}

QPushButton.navBtn:hover {{
    background-color: #0B2E27;
    color: #FFFFFF;
}}

QPushButton.navBtn#activeNav {{
    background-color: {BRAND_EMERALD};
    color: #FFFFFF;
    font-weight: 600;
}}

QLabel#navSectionHeader {{
    color: #4B786D;
    font-size: 11px;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.6px;
    padding: 10px 14px 4px 14px;
    background: transparent;
}}

/* === Dashboard & Action Cards === */
QFrame.dashboardCard, QFrame.contentCard, QFrame#projectCard {{
    background-color: #0A2420;
    border: 1px solid #143C35;
    border-radius: {RADIUS_CARD};
    padding: 16px;
}}

QFrame.dashboardCard:hover {{
    border: 1px solid {BRAND_EMERALD};
    background-color: #0E2E29;
}}

QFrame.dashboardCard QLabel, QFrame.contentCard QLabel, QFrame#projectCard QLabel {{
    background: transparent;
    border: none;
    padding: 0px;
}}

/* === Tab Widget === */
QTabWidget::pane {{
    border: 1px solid #143C35;
    background: #0A2420;
    border-radius: {RADIUS_CONTROL};
    top: -1px;
}}

QTabBar::tab {{
    background: #081D1A;
    border: 1px solid #143C35;
    color: #8EB7AB;
    padding: 8px 18px;
    margin-right: 4px;
    border-top-left-radius: 6px;
    border-top-right-radius: 6px;
    font-weight: 500;
}}

QTabBar::tab:hover {{
    background: #0E2E29;
    color: #FFFFFF;
}}

QTabBar::tab:selected {{
    background: #0A2420;
    color: #34D399;
    border-bottom: 2px solid #34D399;
    font-weight: 600;
}}

/* === Tables & Tree Views === */
QTableView, QTableWidget, QListView, QTreeView {{
    background-color: #0A2420;
    border: 1px solid #143C35;
    border-radius: {RADIUS_CONTROL};
    gridline-color: #0F332C;
    selection-background-color: #0F453A;
    selection-color: #A7F3D0;
    alternate-background-color: #071D1A;
    outline: none;
}}

QTableView::item {{
    padding: 6px 10px;
    border-bottom: 1px solid #0F332C;
}}

QTableView::item:selected {{
    background-color: #0F453A;
    color: #A7F3D0;
    font-weight: 600;
}}

QHeaderView::section {{
    background-color: #081D1A;
    color: #A3CCC0;
    padding: 6px 8px;
    min-height: 28px;
    border: none;
    border-bottom: 2px solid #143C35;
    font-size: 11px;
    font-weight: 700;
    text-transform: uppercase;
}}

/* === Buttons === */
QPushButton {{
    background-color: {BRAND_TEAL};
    color: #FFFFFF;
    border: 1px solid #0E8F72;
    border-radius: {RADIUS_CONTROL};
    padding: 8px 16px;
    font-size: 13px;
    font-weight: 600;
    min-height: 32px;
}}

QPushButton:hover {{
    background-color: #0E8F72;
}}

QPushButton:pressed {{
    background-color: #004737;
}}

QPushButton:disabled {{
    background-color: #1A3831;
    border-color: #1A3831;
    color: #4C6F66;
}}

QPushButton#secondaryBtn {{
    background-color: #0E2924;
    border: 1px solid #1B453D;
    color: #CBE3DC;
    font-weight: 500;
    min-height: 32px;
}}

QPushButton#secondaryBtn:hover {{
    background-color: #163B34;
    color: #FFFFFF;
    border-color: #265B50;
}}

QPushButton#useLibraryBtn {{
    background-color: {BRAND_TEAL};
    color: #FFFFFF;
    border: 1px solid #0E8F72;
    border-radius: {RADIUS_CONTROL};
    padding: 6px 14px;
    font-size: 13px;
    font-weight: 600;
    min-height: 32px;
}}

QPushButton#useLibraryBtn:hover {{
    background-color: #0E8F72;
}}

QPushButton#useLibraryBtn:pressed {{
    background-color: #004737;
}}

/* === Form Inputs === */
QLineEdit, QTextEdit, QPlainTextEdit, QSpinBox, QComboBox {{
    background-color: #081D1A;
    border: 1px solid #143C35;
    border-radius: {RADIUS_CONTROL};
    padding: 7px 10px;
    color: #E6F3EE;
    font-size: 13px;
}}

QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QSpinBox:focus, QComboBox:focus {{
    border: 1px solid #34D399;
    background-color: #0A2420;
}}

QComboBox::drop-down {{
    subcontrol-origin: padding;
    subcontrol-position: top right;
    width: 24px;
    border-left: 1px solid #143C35;
}}

/* === Group Boxes === */
QGroupBox {{
    border: 1px solid #143C35;
    border-radius: {RADIUS_CONTROL};
    margin-top: 14px;
    padding-top: 16px;
    background-color: #0A2420;
    font-weight: 600;
    color: #E6F3EE;
}}

QGroupBox::title {{
    subcontrol-origin: margin;
    subcontrol-position: top left;
    left: 14px;
    padding: 0 6px;
    background-color: #0A2420;
    color: #A3CCC0;
    font-size: 13px;
    font-weight: 700;
}}

/* === Progress Bar === */
QProgressBar {{
    border: 1px solid #143C35;
    border-radius: 6px;
    text-align: center;
    background-color: #081D1A;
    height: 18px;
    color: #E6F3EE;
    font-weight: bold;
    font-size: 11px;
}}

QProgressBar::chunk {{
    background-color: {BRAND_EMERALD};
    border-radius: 5px;
}}

/* === Scroll Bars === */
QScrollBar:vertical {{
    border: none;
    background: #081D1A;
    width: 8px;
    margin: 0px;
    border-radius: 4px;
}}

QScrollBar::handle:vertical {{
    background: #1B453D;
    min-height: 24px;
    border-radius: 4px;
}}

QScrollBar::handle:vertical:hover {{
    background: #265B50;
}}

/* === Status Bar === */
QStatusBar {{
    background: #031310;
    border-top: 1px solid #0C2B25;
    color: #7AA89B;
    font-size: 12px;
}}
"""

USE_LIBRARY_BTN_STYLE = f"""
QPushButton#useLibraryBtn {{
    background-color: {BRAND_TEAL};
    color: {TEXT_ON_DARK};
    border: 1px solid #005644;
    border-radius: {RADIUS_CONTROL};
    padding: 6px 14px;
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
    padding: 6px 18px;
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
    """Builds a clean, consistent light QPalette that overrides OS-level dark mode."""
    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window, QColor("#F8FBF7"))
    palette.setColor(QPalette.ColorRole.WindowText, QColor("#0F172A"))
    palette.setColor(QPalette.ColorRole.Base, QColor("#FFFFFF"))
    palette.setColor(QPalette.ColorRole.AlternateBase, QColor("#F0F7F4"))
    palette.setColor(QPalette.ColorRole.ToolTipBase, QColor("#FFFFFF"))
    palette.setColor(QPalette.ColorRole.ToolTipText, QColor("#0F172A"))
    palette.setColor(QPalette.ColorRole.Text, QColor("#0F172A"))
    palette.setColor(QPalette.ColorRole.Button, QColor("#FFFFFF"))
    palette.setColor(QPalette.ColorRole.ButtonText, QColor("#0F172A"))
    palette.setColor(QPalette.ColorRole.BrightText, QColor("#EF4444"))
    palette.setColor(QPalette.ColorRole.Link, QColor("#0F766E"))
    palette.setColor(QPalette.ColorRole.Highlight, QColor("#0B5D4B"))
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor("#FFFFFF"))
    return palette


def create_dark_palette() -> QPalette:
    """Builds a dark botanical QPalette."""
    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window, QColor("#061A17"))
    palette.setColor(QPalette.ColorRole.WindowText, QColor("#E6F3EE"))
    palette.setColor(QPalette.ColorRole.Base, QColor("#07241F"))
    palette.setColor(QPalette.ColorRole.AlternateBase, QColor("#0A3029"))
    palette.setColor(QPalette.ColorRole.ToolTipBase, QColor("#07241F"))
    palette.setColor(QPalette.ColorRole.ToolTipText, QColor("#E6F3EE"))
    palette.setColor(QPalette.ColorRole.Text, QColor("#E6F3EE"))
    palette.setColor(QPalette.ColorRole.Button, QColor("#0F2D27"))
    palette.setColor(QPalette.ColorRole.ButtonText, QColor("#E6F3EE"))
    palette.setColor(QPalette.ColorRole.BrightText, QColor("#F87171"))
    palette.setColor(QPalette.ColorRole.Link, QColor("#10B981"))
    palette.setColor(QPalette.ColorRole.Highlight, QColor("#10B981"))
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor("#061A17"))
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
        bg_pen = QPen(QColor(SURFACE_SAGE), thickness, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        p.setPen(bg_pen)
        p.drawArc(rect, 0, 360 * 16)

        # Foreground arc (Deep Teal / Emerald)
        span_angle = int(-(self.gc_pct / 100.0) * 360 * 16)
        fg_pen = QPen(QColor(BRAND_TEAL), thickness, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        p.setPen(fg_pen)
        # Start at 12 o'clock (90 degrees in Qt 16ths of a degree)
        p.drawArc(rect, 90 * 16, span_angle)

        # Center text: "GC" and "41.2%"
        p.setPen(QColor(TEXT_PRIMARY))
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
        intron_pen = QPen(QColor(BORDER_DEFAULT), 2, Qt.PenStyle.SolidLine)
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
            p.setBrush(QBrush(QColor(BRAND_EMERALD)))
            p.setPen(QPen(QColor(BRAND_MINT), 1.5))
            p.drawRoundedRect(rect, 6, 6)

            # Exon label
            p.setPen(QColor("#FFFFFF"))
            p.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
            p.drawText(rect, Qt.AlignmentFlag.AlignCenter, f"Exon {i+1}")

        p.end()
