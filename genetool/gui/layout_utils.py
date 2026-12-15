"""Shared layout helpers for GeneTool views.

Several screens stack dense cards taller than the window. Without a scroll
area Qt compresses the children below their minimum size, which makes fixed
height widgets draw on top of one another. Wrapping a panel with
``scrollable()`` lets it keep its natural height and scroll instead.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLayout, QScrollArea, QSizePolicy, QWidget

__all__ = ["compact_combos", "fit_cell_widget", "pill_strip", "scrollable", "select_tab"]


def compact_combos(root: QWidget, *, chars: int = 16) -> None:
    """Stops every combo under root from sizing itself to its longest entry.

    By default a combo is as wide as its longest item, so one long option
    ("4: Mold, Protozoan, Coelenterate Mitochondrial") sets the minimum width
    of its whole column and pushes the panel beside it off-screen. Compact
    combos still grow when there is room and show every item in full in the
    drop-down; they just no longer demand that width.
    """
    from PySide6.QtWidgets import QComboBox

    for combo in root.findChildren(QComboBox):
        combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        combo.setMinimumContentsLength(chars)
        view = combo.view()
        if view is not None:
            # The open list is still as wide as its longest item.
            view.setMinimumWidth(view.sizeHintForColumn(0) + 24)


def scrollable(content: QWidget, *, object_name: str = "panelScroll") -> QScrollArea:
    """Wraps a panel in a vertical scroll area that never compresses its children.

    The scroll area is transparent so the view's own background shows through,
    Horizontal scrolling appears only when a panel truly cannot fit.
    """
    area = QScrollArea()
    area.setObjectName(object_name)
    area.setWidgetResizable(True)
    area.setFrameShape(QScrollArea.Shape.NoFrame)
    # As-needed rather than always-off: a panel that genuinely cannot fit
    # should scroll, not have its right-hand controls cut off.
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
    area.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
    area.viewport().setAutoFillBackground(False)
    content.setAutoFillBackground(False)
    area.setWidget(content)
    return area


def select_tab(tabs, content: QWidget) -> bool:
    """Selects the tab holding ``content``, looking through scrollable() wrappers.

    ``QTabWidget.setCurrentWidget`` matches on identity, so it silently does
    nothing once a page has been wrapped in a scroll area.
    """
    for index in range(tabs.count()):
        page = tabs.widget(index)
        if page is content or (isinstance(page, QScrollArea) and page.widget() is content):
            tabs.setCurrentIndex(index)
            return True
    return False


def pill_strip(row: QLayout, *, height: int = 62) -> QScrollArea:
    """Packs a row of metadata pills into a fixed-height, scrollable strip.

    A row of six pills is wider than the panel that holds it, and because each
    pill is as wide as its own text the whole panel inherits that minimum
    width and pushes its other controls off-screen. Letting the strip scroll
    on its own keeps the panel free to shrink.
    """
    holder = QWidget()
    holder.setLayout(row)
    row.setContentsMargins(0, 0, 0, 0)

    area = QScrollArea()
    area.setObjectName("pillStrip")
    area.setWidgetResizable(True)
    area.setFrameShape(QScrollArea.Shape.NoFrame)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
    area.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    area.setFixedHeight(height)
    area.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
    area.viewport().setAutoFillBackground(False)
    holder.setAutoFillBackground(False)
    area.setWidget(holder)
    return area


# QTableView::item carries {SPACE_2} (8px) of padding above and below and
# {SPACE_3} (12px) at each side. Qt applies that padding to widgets embedded in
# cells too, so a badge in a 28px row is handed 12px and drawn crushed. Rows
# and columns that hold widgets have to be sized for the widget plus this.
CELL_PADDING_Y = 2 * 8 + 2
CELL_PADDING_X = 2 * 12 + 2


def fit_cell_widget(table, column: int, widget) -> None:
    """Grows a table's rows, and one column, so an embedded widget fits whole."""
    hint = widget.sizeHint()
    header = table.verticalHeader()
    need_h = hint.height() + CELL_PADDING_Y
    if header.defaultSectionSize() < need_h:
        header.setDefaultSectionSize(need_h)
    need_w = hint.width() + CELL_PADDING_X
    if table.columnWidth(column) < need_w:
        table.setColumnWidth(column, need_w)
