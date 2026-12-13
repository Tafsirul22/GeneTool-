"""GUI smoke test suite using pytest-qt (Tier B)."""

import tempfile
from pathlib import Path
import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication
from genetool.core.models import JobStatus
from genetool.gui.main_window import MainWindow
from genetool.storage.project import Project


@pytest.mark.gui
def test_gui_smoke_launch_and_navigation(qtbot):
    with tempfile.TemporaryDirectory() as tmp_dir:
        proj_dir = Path(tmp_dir) / "GuiTestProject"
        proj = Project(proj_dir)

        window = MainWindow(proj.project_dir)
        qtbot.addWidget(window)
        window.show()

        # Check title and minimum size
        assert "GeneTool" in window.windowTitle()
        assert window.width() >= 1366
        assert window.height() >= 768

        # Navigate through tabs
        for view_name in ["fetcher", "library", "workspace", "tools", "tasks", "settings", "home"]:
            window.navigate_to(view_name)
            assert window.stack.currentWidget() is not None

        # Test loading accessions in fetcher view
        window.navigate_to("fetcher")
        window.view_fetcher.txt_input.setPlainText("NM_000546.6\nNP_000537.3")
        window.view_fetcher._on_parse_input()
        assert len(window.view_fetcher.items) == 2
        assert window.view_fetcher.table_model.rowCount() == 2

        # Verify offline mode toggle in settings
        window.navigate_to("settings")
        window.view_settings.chk_offline.setChecked(True)
        assert window.fetch_pipeline.offline_mode is True
        assert window.alert_frame.isVisible() is True

        window.close()
