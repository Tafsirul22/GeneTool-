"""GeneTool Windows Setup Wizard (Installer).
Extracts application binaries with real-time granular progress,
creates Desktop and Start Menu shortcuts, registers file associations,
and launches GeneTool workstation.
"""

from __future__ import annotations
import argparse
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path


def get_payload_zip() -> Path:
    """Finds the embedded payload zip in PyInstaller _MEIPASS, next to exe, or in dist."""
    # 1. PyInstaller _MEIPASS directory
    if hasattr(sys, "_MEIPASS"):
        meipass = Path(sys._MEIPASS)
        cand = meipass / "GeneTool-v1.0.0-Windows-x64-Portable.zip"
        if cand.exists():
            return cand

    # 2. Executable directory (if placed next to installer)
    exe_dir = Path(sys.executable).resolve().parent
    cand2 = exe_dir / "GeneTool-v1.0.0-Windows-x64-Portable.zip"
    if cand2.exists():
        return cand2

    # 3. Current working directory / dist folder
    candidates = [
        Path("dist/GeneTool-v1.0.0-Windows-x64-Portable.zip"),
        Path("GeneTool-v1.0.0-Windows-x64-Portable.zip"),
        Path(__file__).resolve().parent.parent / "dist" / "GeneTool-v1.0.0-Windows-x64-Portable.zip",
    ]
    for c in candidates:
        if c.exists():
            return c.resolve()

    raise FileNotFoundError("Could not find GeneTool-v1.0.0-Windows-x64-Portable.zip payload.")


def get_default_install_dir() -> Path:
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        return Path(local_app_data) / "Programs" / "GeneTool"
    return Path.home() / "AppData" / "Local" / "Programs" / "GeneTool"


def create_windows_shortcut(target_exe: Path, shortcut_path: Path, description: str = "GeneTool Workstation") -> bool:
    """Creates a Windows .lnk shortcut using fast VBScript COM automation."""
    try:
        shortcut_path.parent.mkdir(parents=True, exist_ok=True)
        vbs_script = (
            f'Set ws = WScript.CreateObject("WScript.Shell")\r\n'
            f'Set s = ws.CreateShortcut("{shortcut_path}")\r\n'
            f's.TargetPath = "{target_exe}"\r\n'
            f's.WorkingDirectory = "{target_exe.parent}"\r\n'
            f's.Description = "{description}"\r\n'
            f's.Save\r\n'
        )
        temp_vbs = Path(os.environ.get("TEMP", ".")) / f"make_lnk_{os.getpid()}.vbs"
        temp_vbs.write_text(vbs_script, encoding="utf-8")
        subprocess.run(["cscript", "//nologo", str(temp_vbs)], capture_output=True, timeout=5)
        if temp_vbs.exists():
            temp_vbs.unlink(missing_ok=True)
        return shortcut_path.exists()
    except Exception:
        # Fallback to PowerShell if VBS is restricted
        try:
            ps_cmd = (
                f"$ws = New-Object -ComObject WScript.Shell; "
                f"$s = $ws.CreateShortcut('{shortcut_path}'); "
                f"$s.TargetPath = '{target_exe}'; "
                f"$s.WorkingDirectory = '{target_exe.parent}'; "
                f"$s.Description = '{description}'; "
                f"$s.Save()"
            )
            subprocess.run(["powershell", "-NoProfile", "-Command", ps_cmd], capture_output=True, timeout=8)
            return shortcut_path.exists()
        except Exception:
            return False


def register_file_association(target_exe: Path):
    """Registers .gtproj extension to open with GeneTool in Current User registry."""
    try:
        ps_cmd = (
            f"New-Item -Path 'HKCU:\\Software\\Classes\\.gtproj' -Value 'GeneTool.Project' -Force | Out-Null; "
            f"New-Item -Path 'HKCU:\\Software\\Classes\\GeneTool.Project\\shell\\open\\command' "
            f"-Value '\"{target_exe}\" \"%1\"' -Force | Out-Null"
        )
        subprocess.run(["powershell", "-NoProfile", "-Command", ps_cmd], capture_output=True, timeout=8)
    except Exception:
        pass


def write_uninstaller(install_dir: Path, desktop_lnk: Path, start_lnk: Path):
    """Creates an uninstall script in the installation directory."""
    uninst_bat = install_dir / "uninstall.bat"
    content = f"""@echo off
echo Uninstalling GeneTool Workstation...
if exist "{desktop_lnk}" del /f /q "{desktop_lnk}"
if exist "{start_lnk}" del /f /q "{start_lnk}"
echo Removing application files...
cd /d "%TEMP%"
rd /s /q "{install_dir}"
echo GeneTool has been successfully uninstalled.
pause
"""
    try:
        uninst_bat.write_text(content, encoding="utf-8")
    except Exception:
        pass


def perform_install(install_dir: Path, create_desktop: bool, create_start: bool, register_ext: bool, progress_callback=None) -> Path:
    """Extracts files file-by-file with progress reporting and sets up shortcuts."""
    # Close any existing GeneTool instances that might hold locks on files
    try:
        subprocess.run(["taskkill", "/F", "/IM", "GeneTool.exe"], capture_output=True, timeout=3)
    except Exception:
        pass

    zip_path = get_payload_zip()
    install_dir.mkdir(parents=True, exist_ok=True)

    with zipfile.ZipFile(zip_path, "r") as zf:
        members = zf.infolist()
        total = len(members)

        for i, member in enumerate(members):
            zf.extract(member, install_dir)
            if progress_callback and (i % 20 == 0 or i == total - 1):
                pct = int(5 + (i + 1) / total * 80)
                fname = Path(member.filename).name or member.filename
                progress_callback(pct, f"Extracting ({i+1}/{total}): {fname}")

    # In portable zip, files may be in install_dir/GeneTool/... or root
    exe_candidate_1 = install_dir / "GeneTool" / "GeneTool.exe"
    exe_candidate_2 = install_dir / "GeneTool.exe"
    target_exe = exe_candidate_1 if exe_candidate_1.exists() else exe_candidate_2

    if not target_exe.exists():
        raise FileNotFoundError(f"GeneTool.exe could not be found after extraction in {install_dir}")

    desktop_lnk = Path.home() / "Desktop" / "GeneTool.lnk"
    start_menu = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming")) / "Microsoft" / "Windows" / "Start Menu" / "Programs"
    start_lnk = start_menu / "GeneTool.lnk"

    if progress_callback:
        progress_callback(90, "Creating shortcuts...")

    if create_desktop:
        create_windows_shortcut(target_exe, desktop_lnk)
    if create_start:
        create_windows_shortcut(target_exe, start_lnk)
    if register_ext:
        if progress_callback:
            progress_callback(95, "Registering .gtproj file associations...")
        register_file_association(target_exe)

    write_uninstaller(install_dir, desktop_lnk, start_lnk)
    return target_exe


# ============================================================================
# MODULE-LEVEL PYQT/PYSIDE6 THREAD & GUI COMPONENTS
# Defining at module level is mandatory in PySide6 to allow C++ virtual methods
# like QThread::run() to resolve correctly!
# ============================================================================

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QFont, QIcon, QCursor
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QFileDialog, QFormLayout, QFrame,
    QHBoxLayout, QLabel, QLineEdit, QMessageBox, QProgressBar,
    QPushButton, QStackedWidget, QVBoxLayout, QWidget
)


class InstallWorker(QThread):
    """Module-level thread executing file extraction and system registration."""
    progress = Signal(int, str)
    finished = Signal(bool, str, str)

    def __init__(self, dest_dir: Path, desktop: bool, create_start: bool, assoc: bool, parent=None):
        super().__init__(parent)
        self.dest_dir = dest_dir
        self.desktop = desktop
        self.create_start = create_start
        self.assoc = assoc

    def run(self):
        try:
            self.progress.emit(2, "Initializing installation environment...")
            exe = perform_install(
                self.dest_dir,
                self.desktop,
                self.create_start,
                self.assoc,
                progress_callback=lambda p, msg: self.progress.emit(p, msg)
            )
            self.progress.emit(100, "Installation complete.")
            self.finished.emit(True, "", str(exe))
        except Exception as e:
            import traceback
            self.finished.emit(False, str(e), traceback.format_exc())


class InstallerWindow(QWidget):
    """Botanical Scientific Styled Windows Setup Wizard."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("GeneTool Setup Wizard — v1.2")
        self.resize(580, 420)

        # Set official icon
        icon_path = Path(__file__).resolve().parent.parent / "genetool" / "gui" / "assets" / "icon.ico"
        if not icon_path.exists():
            icon_path = Path(__file__).resolve().parent / "icon.ico"
        if icon_path.exists():
            self.setWindowIcon(QIcon(str(icon_path)))
        self.setStyleSheet("""
            QWidget {
                background-color: #F7F9F5;
                color: #18332E;
                font-family: 'Segoe UI Variable Text', 'Segoe UI', Arial, sans-serif;
                font-size: 13px;
            }
            QLineEdit {
                background-color: #FFFFFF;
                border: 1px solid #D8E4DD;
                border-radius: 6px;
                padding: 8px 10px;
                color: #18332E;
                font-size: 13px;
            }
            QLineEdit:focus {
                border: 1px solid #006B55;
            }
            QPushButton {
                background-color: #006B55;
                color: #FFFFFF;
                border: none;
                border-radius: 6px;
                padding: 9px 20px;
                font-weight: 700;
                font-size: 13px;
            }
            QPushButton:hover {
                background-color: #005644;
            }
            QPushButton:pressed {
                background-color: #004737;
            }
            QPushButton:disabled {
                background-color: #BDD1C6;
                color: #FFFFFF;
            }
            QPushButton#secondaryBtn {
                background-color: #E7F2EC;
                border: 1px solid #D8E4DD;
                color: #18332E;
                font-weight: 600;
            }
            QPushButton#secondaryBtn:hover {
                background-color: #DDEBE3;
            }
            QCheckBox {
                spacing: 8px;
                color: #18332E;
                font-size: 13px;
            }
            QProgressBar {
                border: 1px solid #D8E4DD;
                border-radius: 6px;
                text-align: center;
                background-color: #E7F2EC;
                color: #18332E;
                font-weight: bold;
                height: 22px;
            }
            QProgressBar::chunk {
                background-color: #0E8F72;
                border-radius: 5px;
            }
        """)
        self.installed_exe = ""
        self.worker = None
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # Header with Botanical Forest Green background
        header = QFrame()
        header.setStyleSheet("""
            background-color: #073B35;
            border-bottom: 2px solid #0E8F72;
            padding: 18px 24px;
        """)
        h_layout = QVBoxLayout(header)
        h_layout.setSpacing(4)

        title_row = QHBoxLayout()
        title = QLabel("🧬 GeneTool v1.2 Setup Wizard")
        title.setStyleSheet("font-size: 20px; font-weight: 800; color: #FFFFFF; letter-spacing: -0.5px;")
        title_row.addWidget(title)

        badge = QLabel("Windows 11 (64-bit)")
        badge.setStyleSheet("""
            background-color: #006B55;
            color: #BCE8D7;
            font-size: 10px;
            font-weight: 700;
            padding: 3px 8px;
            border-radius: 4px;
            border: 1px solid #0E8F72;
        """)
        title_row.addWidget(badge)
        title_row.addStretch()
        h_layout.addLayout(title_row)

        subtitle = QLabel("Sequence Fetcher, Feature Derivation, Alignment & Phylogenetic Workstation")
        subtitle.setStyleSheet("font-size: 12px; color: #A2CDC1; font-weight: 500;")
        h_layout.addWidget(subtitle)
        layout.addWidget(header)

        # Body area
        body_container = QWidget()
        body_layout = QVBoxLayout(body_container)
        body_layout.setContentsMargins(28, 20, 28, 20)
        body_layout.setSpacing(14)

        self.stack = QStackedWidget()
        body_layout.addWidget(self.stack, stretch=1)

        # Page 1: Configuration
        page1 = QWidget()
        p1_layout = QVBoxLayout(page1)
        p1_layout.setContentsMargins(0, 0, 0, 0)
        p1_layout.setSpacing(12)

        lbl_dest = QLabel("Destination Folder (No Administrative Rights Required):")
        lbl_dest.setStyleSheet("font-weight: 700; font-size: 13px; color: #18332E;")
        p1_layout.addWidget(lbl_dest)

        dest_box = QHBoxLayout()
        dest_box.setSpacing(8)
        self.dir_input = QLineEdit(str(get_default_install_dir()))
        browse_btn = QPushButton("Browse...")
        browse_btn.setObjectName("secondaryBtn")
        browse_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        browse_btn.clicked.connect(self.browse_dir)
        dest_box.addWidget(self.dir_input)
        dest_box.addWidget(browse_btn)
        p1_layout.addLayout(dest_box)

        lbl_desc = QLabel("GeneTool will be installed into your local user profile without prompting for UAC administrator privileges.")
        lbl_desc.setStyleSheet("color: #61766D; font-size: 12px;")
        p1_layout.addWidget(lbl_desc)

        p1_layout.addSpacing(8)
        lbl_opts = QLabel("Installation Options:")
        lbl_opts.setStyleSheet("font-weight: 700; font-size: 13px; color: #18332E;")
        p1_layout.addWidget(lbl_opts)

        self.chk_desktop = QCheckBox("Create a Desktop Shortcut")
        self.chk_desktop.setChecked(True)
        self.chk_start = QCheckBox("Create a Start Menu Shortcut")
        self.chk_start.setChecked(True)
        self.chk_assoc = QCheckBox("Associate .gtproj project files with GeneTool")
        self.chk_assoc.setChecked(True)

        p1_layout.addWidget(self.chk_desktop)
        p1_layout.addWidget(self.chk_start)
        p1_layout.addWidget(self.chk_assoc)
        p1_layout.addStretch()

        self.stack.addWidget(page1)

        # Page 2: Progress & Completion
        page2 = QWidget()
        p2_layout = QVBoxLayout(page2)
        p2_layout.setContentsMargins(0, 0, 0, 0)
        p2_layout.setSpacing(12)

        self.status_lbl = QLabel("Ready to install...")
        self.status_lbl.setStyleSheet("font-size: 14px; font-weight: 700; color: #18332E;")
        p2_layout.addWidget(self.status_lbl)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        p2_layout.addWidget(self.progress_bar)

        self.detail_lbl = QLabel("Extracting application payload...")
        self.detail_lbl.setStyleSheet("font-size: 12px; color: #61766D; font-family: 'Consolas', monospace;")
        p2_layout.addWidget(self.detail_lbl)

        self.chk_launch = QCheckBox("Launch GeneTool Workstation now")
        self.chk_launch.setChecked(True)
        self.chk_launch.setVisible(False)
        p2_layout.addWidget(self.chk_launch)

        p2_layout.addStretch()
        self.stack.addWidget(page2)

        # Bottom Action Bar
        bot_bar = QFrame()
        bot_bar.setStyleSheet("border-top: 1px solid #D8E4DD; padding-top: 12px;")
        btn_layout = QHBoxLayout(bot_bar)
        btn_layout.setContentsMargins(0, 0, 0, 0)
        btn_layout.addStretch()

        self.cancel_btn = QPushButton("Cancel")
        self.cancel_btn.setObjectName("secondaryBtn")
        self.cancel_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.cancel_btn.clicked.connect(self.close)

        self.action_btn = QPushButton("Install Now →")
        self.action_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.action_btn.clicked.connect(self.on_action)

        btn_layout.addWidget(self.cancel_btn)
        btn_layout.addWidget(self.action_btn)
        body_layout.addWidget(bot_bar)

        layout.addWidget(body_container, stretch=1)

    def browse_dir(self):
        chosen = QFileDialog.getExistingDirectory(self, "Select Install Directory", self.dir_input.text())
        if chosen:
            self.dir_input.setText(chosen)

    def on_action(self):
        if self.action_btn.text().startswith("Install"):
            dest = Path(self.dir_input.text().strip())
            self.stack.setCurrentIndex(1)
            self.cancel_btn.setEnabled(False)
            self.action_btn.setEnabled(False)
            self.status_lbl.setText("Installing GeneTool Workstation...")
            self.detail_lbl.setText("Starting extraction engine...")

            self.worker = InstallWorker(
                dest,
                self.chk_desktop.isChecked(),
                self.chk_start.isChecked(),
                self.chk_assoc.isChecked(),
                parent=self
            )
            self.worker.progress.connect(self.on_progress)
            self.worker.finished.connect(self.on_finished)
            self.worker.start()

        elif self.action_btn.text() == "Finish":
            if self.chk_launch.isChecked() and self.installed_exe:
                try:
                    subprocess.Popen([self.installed_exe], cwd=Path(self.installed_exe).parent)
                except Exception as e:
                    print("Could not launch executable:", e)
            self.close()

    def on_progress(self, val: int, msg: str):
        self.progress_bar.setValue(val)
        self.detail_lbl.setText(msg)

    def on_finished(self, success: bool, err: str, exe_path: str):
        if success:
            self.installed_exe = exe_path
            self.progress_bar.setValue(100)
            self.status_lbl.setText("✓ GeneTool has been successfully installed!")
            self.status_lbl.setStyleSheet("font-size: 15px; font-weight: 800; color: #168653;")
            self.detail_lbl.setText(f"Installation directory: {Path(exe_path).parent}")
            self.chk_launch.setVisible(True)
            self.action_btn.setText("Finish")
            self.action_btn.setEnabled(True)
            self.cancel_btn.setEnabled(False)
        else:
            self.status_lbl.setText("Installation Failed")
            self.status_lbl.setStyleSheet("font-size: 15px; font-weight: 800; color: #C43D4B;")
            self.detail_lbl.setText(f"Error details: {err}")
            self.cancel_btn.setEnabled(True)


def run_gui_installer():
    app = QApplication.instance() or QApplication(sys.argv)
    win = InstallerWindow()
    win.show()
    return app.exec()


def main():
    normalized_argv = []
    for arg in sys.argv[1:]:
        if arg.upper() in ("/S", "/SILENT"):
            normalized_argv.append("--silent")
        elif arg.upper().startswith("/DIR="):
            normalized_argv.append("--dir")
            normalized_argv.append(arg.split("=", 1)[1].strip('"'))
        else:
            normalized_argv.append(arg)

    parser = argparse.ArgumentParser(description="GeneTool Windows Installer")
    parser.add_argument("-s", "-S", "--silent", action="store_true", help="Silent/unattended installation")
    parser.add_argument("--dir", type=str, default=None, help="Target install directory")
    args = parser.parse_args(normalized_argv)

    if args.silent:
        dest = Path(args.dir) if args.dir else get_default_install_dir()
        exe = perform_install(dest, create_desktop=True, create_start=True, register_ext=True)
        print(f"Successfully installed GeneTool to: {dest}")
        print(f"Executable: {exe}")
        return 0

    return run_gui_installer()


if __name__ == "__main__":
    sys.exit(main())
