"""
install_shortcut.py
-------------------
Creates a "Trove" shortcut on your Windows Desktop that points to
Trove.vbs (the silent launcher).

Run once:
    python install_shortcut.py
"""

import os
import sys
import subprocess

def create_shortcut():
    # Resolve paths
    script_dir  = os.path.dirname(os.path.abspath(__file__))
    vbs_path    = os.path.join(script_dir, "Trove.vbs")
    icon_path   = os.path.join(script_dir, "static", "favicon.ico")  # optional icon
    desktop     = os.path.join(os.path.expanduser("~"), "Desktop")
    lnk_path    = os.path.join(desktop, "Trove.lnk")

    if not os.path.exists(vbs_path):
        print(f"[ERROR] Trove.vbs not found at: {vbs_path}")
        sys.exit(1)

    # Use PowerShell to create the .lnk shortcut
    # wscript.exe is used so double-clicking the shortcut runs the VBS silently
    icon_line = ""
    if os.path.exists(icon_path):
        icon_line = f'$shortcut.IconLocation = "{icon_path}, 0"'

    ps_script = f"""
$shell     = New-Object -ComObject WScript.Shell
$shortcut  = $shell.CreateShortcut("{lnk_path}")
$shortcut.TargetPath   = "wscript.exe"
$shortcut.Arguments    = '"{vbs_path}"'
$shortcut.WorkingDirectory = "{script_dir}"
$shortcut.Description  = "Open Trove"
{icon_line}
$shortcut.Save()
Write-Host "Shortcut created: {lnk_path}"
""".strip()

    result = subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_script],
        capture_output=True, text=True
    )

    if result.returncode == 0:
        print(f"[OK] Desktop shortcut created: {lnk_path}")
        print("     Double-click 'Trove' on your Desktop to launch the app.")
    else:
        print("[ERROR] PowerShell failed:")
        print(result.stderr)
        sys.exit(1)

if __name__ == "__main__":
    create_shortcut()
