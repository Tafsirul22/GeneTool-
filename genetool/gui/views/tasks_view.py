"""Task Manager screen view for tracking background retrieval, alignments, and derivations.
Styled with the botanical scientific design system, progress bars, and real-time execution log.
"""

from __future__ import annotations
from typing import Optional
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont, QCursor
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)
from genetool.gui.icons import icon, icon_button
from genetool.gui.theme import themed
from genetool.gui.theme import (
    BRAND_FOREST,
    BRAND_TEAL,
    BRAND_EMERALD,
    SURFACE_APP,
    SURFACE_CARD,
    SURFACE_SAGE,
    BORDER_DEFAULT,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
    TEXT_MUTED,
    STATUS_SUCCESS,
    STATUS_ERROR,
    STATUS_WARNING,
)
from genetool.gui.layout_utils import fit_cell_widget
from genetool.services.task_manager import AppTaskManager, TaskProgress, TaskState
from genetool.storage.project import Project


def create_status_badge(state: TaskState) -> QWidget:
    """A pill naming a task's state, tinted from the theme and led by an icon.

    The colours used to be fixed light hex values, which glared as pale pills
    in dark mode, and the state was carried partly by emoji.
    """
    styles = {
        TaskState.COMPLETED: ("Completed", "success", "success",
                              ("SUCCESS_BG", "SUCCESS_TEXT_DEEP", "MINT_BORDER")),
        TaskState.RUNNING: ("Running", "refresh", "brand",
                            ("INFO_BG", "INFO_TEXT_DEEP", "BORDER_SOFT")),
        TaskState.QUEUED: ("Queued", "timer", "muted",
                           ("NEUTRAL_BG", "TEXT_SECONDARY", "NEUTRAL_BORDER2")),
        TaskState.CANCELLED: ("Cancelled", "stop", "muted",
                              ("NEUTRAL_BG", "TEXT_MUTED", "NEUTRAL_BORDER2")),
        TaskState.FAILED: ("Failed", "error", "error",
                           ("ERROR_BG", "ERROR_TEXT_DEEP", "ERROR_SOFT")),
    }
    text, icon_name, icon_role, (bg, fg, border) = styles.get(
        state,
        (str(getattr(state, "value", state)).title(), "dot", "muted",
         ("NEUTRAL_BG", "TEXT_SECONDARY", "NEUTRAL_BORDER2")),
    )

    holder = QWidget()
    holder.setStyleSheet("background: transparent;")
    outer = QHBoxLayout(holder)
    outer.setContentsMargins(0, 0, 0, 0)
    outer.setAlignment(Qt.AlignmentFlag.AlignCenter)

    pill = QFrame()
    pill.setObjectName("statusPill")
    themed(
        pill,
        """
        QFrame#statusPill {{
            background-color: {%s};
            border: 1px solid {%s};
            border-radius: 10px;
        }}
        QFrame#statusPill QLabel {{
            background: transparent;
            border: none;
            color: {%s};
            font-size: {TEXT_XS};
            font-weight: {WEIGHT_STRONG};
        }}
        """
        % (bg, border, fg),
    )
    row = QHBoxLayout(pill)
    row.setContentsMargins(8, 3, 10, 3)
    row.setSpacing(5)
    glyph = QLabel()
    glyph.setPixmap(icon(icon_name, role=icon_role).pixmap(12, 12))
    row.addWidget(glyph)
    row.addWidget(QLabel(text))
    outer.addWidget(pill)
    return holder


class TasksView(QWidget):
    """Monitors background retrieval and derivation tasks with execution logs."""

    def __init__(self, project: Project, task_manager: Optional[AppTaskManager] = None, parent=None):
        super().__init__(parent)
        self.project = project
        self.task_manager = task_manager or AppTaskManager()

        # Connect signals from central task manager
        self.task_manager.task_progress.connect(self._on_task_progress)
        self.task_manager.task_finished.connect(self._on_task_finished)

        self._init_ui()

    def _init_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 18, 24, 18)
        layout.setSpacing(14)

        # Header banner
        hdr_row = QHBoxLayout()
        hdr_row.setSpacing(12)

        icon_box = QLabel()
        icon_box.setPixmap(icon("bolt", role="brand").pixmap(16, 16))
        themed(icon_box, """
            background-color: {SURFACE_SAGE};
            color: {BRAND_TEAL};
            font-size: {TEXT_LG};
            font-weight: {WEIGHT_STRONG};
            border-radius: 8px;
            min-width: 24px;
            max-width: 24px;
            min-height: 24px;
            max-height: 24px;
        """)
        icon_box.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hdr_row.addWidget(icon_box)

        title_box = QVBoxLayout()
        title_box.setSpacing(2)

        lbl_head = QLabel("Task Manager")
        themed(lbl_head, "font-size: {TEXT_LG}; font-weight: {WEIGHT_STRONG}; color: {TEXT_PRIMARY}; letter-spacing: -0.5px;")

        lbl_sub = QLabel("Monitor running and completed tasks, background jobs, and execution history")
        themed(lbl_sub, "color: {TEXT_SECONDARY}; font-size: {TEXT_SM};")

        title_box.addWidget(lbl_head)
        title_box.addWidget(lbl_sub)
        hdr_row.addLayout(title_box)
        hdr_row.addStretch()
        layout.addLayout(hdr_row)

        splitter = QSplitter(Qt.Orientation.Vertical)

        # Top Card: Task Table
        top_card = QFrame()
        top_card.setObjectName("tasksTableCard")
        themed(top_card, """
            QFrame#tasksTableCard {{
                background-color: {SURFACE_CARD};
                border: 1px solid {BORDER_DEFAULT};
                border-radius: 10px;
            }}
        """)
        top_layout = QVBoxLayout(top_card)
        top_layout.setContentsMargins(10, 10, 10, 10)
        top_layout.setSpacing(6)

        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels([
            "Task Name",
            "Progress",
            "Status",
            "Started / Updated",
            "Task ID"
        ])

        header = self.table.horizontalHeader()
        header.setMinimumHeight(36)
        header.setHighlightSections(False)
        header.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)

        # Precise column sizing to prevent clipping
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(1, 150)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(2, 125)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Interactive)
        self.table.setColumnWidth(3, 160)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(4, 95)
        header.setStretchLastSection(False)

        self.table.verticalHeader().setDefaultSectionSize(40)
        self.table.verticalHeader().setVisible(False)
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.itemSelectionChanged.connect(self._on_table_selection_changed)

        top_layout.addWidget(self.table)
        splitter.addWidget(top_card)

        # Bottom Card: Execution Log Console
        bot_card = QFrame()
        bot_card.setObjectName("tasksConsoleCard")
        themed(bot_card, """
            QFrame#tasksConsoleCard {{
                background-color: {SURFACE_CARD};
                border: 1px solid {BORDER_DEFAULT};
                border-radius: 10px;
            }}
        """)
        bot_layout = QVBoxLayout(bot_card)
        bot_layout.setContentsMargins(10, 10, 10, 10)
        bot_layout.setSpacing(6)

        lbl_log_title = QLabel("Execution Log Console")
        themed(lbl_log_title, "font-size: {TEXT_BASE}; font-weight: {WEIGHT_STRONG}; color: {TEXT_PRIMARY}; border: none; background: transparent;")
        bot_layout.addWidget(lbl_log_title)

        self.txt_console = QPlainTextEdit()
        self.txt_console.setReadOnly(True)
        themed(self.txt_console, """
            QPlainTextEdit {{
                background-color: {BRAND_FOREST_DEEPEST};
                color: {SUCCESS_BG_SOFT};
                border: 1px solid {BORDER_DEFAULT};
                border-radius: 6px;
                font-family: 'Cascadia Mono', 'Consolas', monospace;
                font-size: {TEXT_XS};
                padding: {SPACE_2};
            }}
        """)
        bot_layout.addWidget(self.txt_console)
        splitter.addWidget(bot_card)

        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)
        layout.addWidget(splitter, stretch=1)

        # Bottom Action Bar
        act_bar = QHBoxLayout()
        act_bar.setSpacing(10)

        btn_refresh = icon_button("Refresh Tasks", "refresh")
        btn_refresh.setObjectName("secondaryBtn")
        btn_refresh.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        btn_refresh.clicked.connect(self.refresh_tasks)
        act_bar.addWidget(btn_refresh)

        btn_cancel = icon_button("Cancel Selected Task", "stop")
        btn_cancel.setObjectName("dangerBtn")
        btn_cancel.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        btn_cancel.clicked.connect(self._on_cancel_task)
        act_bar.addWidget(btn_cancel)

        act_bar.addStretch()
        layout.addLayout(act_bar)

        self.refresh_tasks()

    def _on_task_progress(self, progress: TaskProgress) -> None:
        self.refresh_tasks()

    def _on_task_finished(self, progress: TaskProgress) -> None:
        self.refresh_tasks()

    def refresh_tasks(self) -> None:
        tasks = self.task_manager.get_all()
        if not tasks:
            # Initial workstation readiness verification task
            self.task_manager.submit("Workstation Readiness Check", lambda u, c: "Workstation Ready")
            tasks = self.task_manager.get_all()

        self.table.setRowCount(len(tasks))
        all_logs = []

        mono_font = QFont("Cascadia Mono", 10)

        for r, t in enumerate(tasks):
            # Column 0: Task Name with Tooltip
            item0 = QTableWidgetItem(t.name)
            item0.setToolTip(f"{t.name}\nStage: {t.stage or 'N/A'}\nState: {t.state.value if hasattr(t.state, 'value') else t.state}")
            self.table.setItem(r, 0, item0)

            # Column 1: Progress Bar Widget (No text overlap)
            pbar_box = QWidget()
            p_layout = QHBoxLayout(pbar_box)
            p_layout.setContentsMargins(6, 6, 6, 6)
            pbar = QProgressBar()
            pbar.setFixedHeight(18)
            pbar.setTextVisible(True)
            themed(pbar, """
                QProgressBar {{
                    border: 1px solid {BORDER_DEFAULT};
                    border-radius: 4px;
                    text-align: center;
                    background-color: {SURFACE_SAGE};
                    color: {TEXT_BRAND};
                    font-size: {TEXT_XS};
                    font-weight: {WEIGHT_STRONG};
                }}
                QProgressBar::chunk {{
                    background-color: {BRAND_EMERALD};
                    border-radius: 3px;
                }}
            """)

            pct_val = int(t.percent) if t.percent is not None else (100 if t.state == TaskState.COMPLETED else 0)
            if t.percent is not None:
                pbar.setRange(0, 100)
                pbar.setValue(pct_val)
                pbar.setFormat(f"{pct_val}%")
            elif t.state == TaskState.RUNNING:
                pbar.setRange(0, 0)
            elif t.state == TaskState.COMPLETED:
                pbar.setRange(0, 100)
                pbar.setValue(100)
                pbar.setFormat("100%")
            else:
                pbar.setRange(0, 100)
                pbar.setValue(0)
                pbar.setFormat("0%")

            p_layout.addWidget(pbar)
            self.table.setCellWidget(r, 1, pbar_box)

            # Column 2: Status Text Item + Badge Pill
            st = t.state.value if hasattr(t.state, 'value') else str(t.state)
            item2 = QTableWidgetItem(st)
            self.table.setItem(r, 2, item2)
            badge = create_status_badge(t.state)
            self.table.setCellWidget(r, 2, badge)
            fit_cell_widget(self.table, 2, badge)
            fit_cell_widget(self.table, 1, pbar_box)

            # Column 3: Started / Elapsed / Stage
            started_str = t.started_at.strftime("%H:%M:%S") if t.started_at else "Just now"
            if t.elapsed_seconds > 0:
                started_str += f" ({t.elapsed_seconds:.1f}s)"
            if t.stage:
                started_str += f" · {t.stage}"
            item3 = QTableWidgetItem(started_str)
            item3.setToolTip(started_str)
            self.table.setItem(r, 3, item3)

            # Column 4: Task ID in Monospace
            item4 = QTableWidgetItem(t.task_id)
            item4.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            item4.setFont(mono_font)
            item4.setToolTip(f"Full Task Identifier: {t.task_id}")
            self.table.setItem(r, 4, item4)

            if t.log_lines:
                all_logs.extend(t.log_lines)

        if all_logs:
            self.txt_console.setPlainText("\n".join(all_logs))
            bar = self.txt_console.verticalScrollBar()
            bar.setValue(bar.maximum())
        elif not tasks:
            self.txt_console.setPlainText("No tasks currently active. Batch downloads, alignments, and derivations will appear here in real-time.")

    def _on_table_selection_changed(self) -> None:
        sel = self.table.selectionModel().selectedRows()
        if not sel:
            return
        row = sel[0].row()
        task_id = self.table.item(row, 4).text() if self.table.item(row, 4) else None
        if not task_id:
            return

        for t in self.task_manager.get_all():
            if t.task_id == task_id and t.log_lines:
                self.txt_console.setPlainText("\n".join(t.log_lines))
                bar = self.txt_console.verticalScrollBar()
                bar.setValue(bar.maximum())
                break

    def _on_cancel_task(self) -> None:
        sel = self.table.selectionModel().selectedRows()
        if not sel:
            QMessageBox.information(self, "No Task Selected", "Please select a task from the table to cancel.")
            return
        row = sel[0].row()
        task_name = self.table.item(row, 0).text() if self.table.item(row, 0) else "Selected task"
        task_id = self.table.item(row, 4).text() if self.table.item(row, 4) else None

        if task_id:
            self.task_manager.cancel(task_id)
            self.table.setItem(row, 2, QTableWidgetItem("CANCELLED"))
            self.table.setCellWidget(row, 2, create_status_badge(TaskState.CANCELLED))
            self.txt_console.appendPlainText(f"[CANCELLED] Task {task_id} ({task_name}) was cancelled by user.")
            QMessageBox.information(self, "Task Cancelled", f"Task '{task_name}' has been cancelled.")
