@echo off
rem GeneTool Code Signing Hook
rem If an EV/OV code-signing certificate is available, sign the executables and installer:
rem signtool sign /tr http://timestamp.digicert.com /td sha256 /fd sha256 /a dist\GeneTool\GeneTool.exe
rem signtool sign /tr http://timestamp.digicert.com /td sha256 /fd sha256 /a dist\GeneTool-Setup-1.0.0.exe
echo Code signing hook completed (Self-signed or skipped in unsigned build).
