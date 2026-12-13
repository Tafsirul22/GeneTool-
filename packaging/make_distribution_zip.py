"""Builds the single comprehensive distribution ZIP package for GeneTool Workstation."""

import os
import sys
import zipfile
from pathlib import Path


def create_distribution_zip():
    root_dir = Path(__file__).resolve().parent.parent
    dist_dir = root_dir / "dist"
    dist_dir.mkdir(parents=True, exist_ok=True)

    zip_path = dist_dir / "GeneTool-v1.2-Windows-x64-Distribution.zip"
    zip_path_v11 = dist_dir / "GeneTool-v1.1-Windows-x64-Distribution.zip"
    print(f"Creating master distribution archive at: {zip_path}...")

    # Files to include in master distribution zip:
    installer_exe = dist_dir / "GeneTool-Setup-1.0.0.exe"
    portable_zip = dist_dir / "GeneTool-v1.0.0-Windows-x64-Portable.zip"
    readme_file = root_dir / "packaging" / "README_DISTRIBUTION.txt"
    install_bat = root_dir / "install.bat"
    run_bat = root_dir / "run.bat"

    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        if installer_exe.exists():
            print(f"  Adding {installer_exe.name} ({installer_exe.stat().st_size / (1024*1024):.2f} MB)...")
            zf.write(installer_exe, arcname=installer_exe.name)
        else:
            print(f"  Warning: {installer_exe.name} does not exist yet.")

        if portable_zip.exists():
            print(f"  Adding {portable_zip.name} ({portable_zip.stat().st_size / (1024*1024):.2f} MB)...")
            zf.write(portable_zip, arcname=portable_zip.name)
        else:
            print(f"  Warning: {portable_zip.name} does not exist yet.")

        if readme_file.exists():
            zf.write(readme_file, arcname="README.txt")

        if install_bat.exists():
            zf.write(install_bat, arcname="install.bat")

        if run_bat.exists():
            zf.write(run_bat, arcname="run.bat")

    size_mb = zip_path.stat().st_size / (1024 * 1024)
    print(f"Distribution archive created successfully! File size: {size_mb:.2f} MB")
    try:
        import shutil
        shutil.copy2(zip_path, zip_path_v11)
    except Exception:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(create_distribution_zip())
