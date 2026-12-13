"""Packaging automation script: runs PyInstaller and builds portable zip distribution."""

from __future__ import annotations
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path


def build():
    root_dir = Path(__file__).resolve().parent.parent
    os.chdir(root_dir)

    print("Building GeneTool standalone distribution via PyInstaller...")
    spec_file = root_dir / "packaging" / "genetool.spec"

    cmd = [sys.executable, "-m", "PyInstaller", "--clean", "-y", str(spec_file)]
    res = subprocess.run(cmd)
    if res.returncode != 0:
        print(f"PyInstaller build failed with exit code {res.returncode}")
        return res.returncode

    dist_dir = root_dir / "dist" / "GeneTool"
    if not dist_dir.exists():
        print(f"Expected output directory {dist_dir} does not exist.")
        return 1

    # Create portable zip distribution
    zip_path = root_dir / "dist" / "GeneTool-v1.0.0-Windows-x64-Portable.zip"
    print(f"Creating portable zip distribution at {zip_path}...")
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for foldername, subfolders, filenames in os.walk(dist_dir):
            for filename in filenames:
                filepath = Path(foldername) / filename
                arcname = filepath.relative_to(dist_dir.parent)
                zf.write(filepath, arcname)

    print("Portable distribution created successfully!")
    print(f"Zip file size: {zip_path.stat().st_size / (1024*1024):.2f} MB")
    return 0


if __name__ == "__main__":
    sys.exit(build())
