"""Capture screenshots of the updated GeneTool workstation with Primer Design & In-Silico PCR."""

import os
import sys
import time
from pathlib import Path

from PySide6.QtCore import QPoint, Qt, QTimer
from PySide6.QtWidgets import QApplication

from genetool.gui.main_window import MainWindow


def main():
    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv)

    window = MainWindow()
    window.resize(1366, 820)
    window.show()

    app.processEvents()
    time.sleep(1)

    artifact_dir = Path(r"C:\Users\ASUS BANGLADESH\.gemini\antigravity\brain\dbde2587-4450-4622-8185-4fe1a82047d7")
    artifact_dir.mkdir(parents=True, exist_ok=True)

    # 1. Capture Home view with new card and sidebar
    window.navigate_to("home")
    app.processEvents()
    time.sleep(0.5)
    pix_home = window.grab()
    pix_home.save(str(artifact_dir / "ui_primer_home_view.png"))
    print("Saved ui_primer_home_view.png")

    # 2. Navigate to Primer Design View
    window.navigate_to("primer_design")
    app.processEvents()
    time.sleep(0.5)

    pview = window.view_primer_design
    pview._on_load_demo_sequence()
    app.processEvents()
    time.sleep(0.5)

    # Run design synchronously for screenshot
    pview.btn_design.click()
    # Wait for QThread
    for _ in range(50):
        app.processEvents()
        time.sleep(0.1)
        if pview.table_candidates.rowCount() > 0:
            break

    pix_design = window.grab()
    pix_design.save(str(artifact_dir / "ui_primer_design_tab1.png"))
    print("Saved ui_primer_design_tab1.png")

    # 3. Test sending pair to In-Silico PCR and running simulation
    pview.table_candidates.selectRow(0)
    app.processEvents()
    pview.btn_send_pcr.click()
    app.processEvents()
    time.sleep(0.5)

    pview.btn_run_pcr.click()
    for _ in range(50):
        app.processEvents()
        time.sleep(0.1)
        if pview.table_pcr_hits.rowCount() > 0:
            break

    pix_pcr = window.grab()
    pix_pcr.save(str(artifact_dir / "ui_primer_insilico_tab3.png"))
    print("Saved ui_primer_insilico_tab3.png")

    # 4. View Scientific Guidance tab
    pview.tabs.setCurrentWidget(pview.tab_science)
    app.processEvents()
    time.sleep(0.5)

    pix_science = window.grab()
    pix_science.save(str(artifact_dir / "ui_primer_science_guidance.png"))
    print("Saved ui_primer_science_guidance.png")

    window.close()
    print("All screenshots captured successfully.")


if __name__ == "__main__":
    main()
