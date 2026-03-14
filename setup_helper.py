"""Whisper Speak — setup helper. Installs packages, creates Start Menu shortcut, launches app."""

import subprocess
import sys
import os
import shutil
import urllib.request

DIR = os.path.dirname(os.path.abspath(__file__))


def step(n, total, msg):
    print(f"\n[{n}/{total}] {msg}")


def main():
    total = 5

    # ── Step 1: Packages ──────────────────────────────────────────────────
    step(1, total, "Installing Python packages (this is the slow part)...")
    result = subprocess.run(
        [sys.executable, "-m", "pip", "install",
         "openai-whisper", "torch", "numpy", "sounddevice",
         "keyboard", "pyperclip", "Pillow", "pystray"],
    )
    if result.returncode != 0:
        print("\n[ERROR] Package install failed. Check the output above.")
        return

    # ── Step 2: Create named exe ──────────────────────────────────────────
    step(2, total, "Creating Whisper Speak launcher...")
    pythonw_path = shutil.which("pythonw") or os.path.join(sys.prefix, "pythonw.exe")
    exe_path = os.path.join(DIR, "Whisper Speak.exe")
    ico_path = os.path.join(DIR, "whisper_speak.ico")
    shutil.copy2(pythonw_path, exe_path)

    # Patch the exe with our icon and version info using rcedit
    rcedit_path = os.path.join(DIR, "rcedit-x64.exe")
    if not os.path.exists(rcedit_path):
        print("     Downloading rcedit...")
        rcedit_url = "https://github.com/electron/rcedit/releases/download/v2.0.0/rcedit-x64.exe"
        try:
            urllib.request.urlretrieve(rcedit_url, rcedit_path)
        except Exception as e:
            print(f"     [WARNING] Could not download rcedit: {e}")
            print("     Continuing without custom icon/name in Task Manager.")

    if os.path.exists(rcedit_path):
        subprocess.run([rcedit_path, exe_path, "--set-icon", ico_path], capture_output=True)
        subprocess.run([rcedit_path, exe_path, "--set-version-string", "FileDescription", "Whisper Speak"], capture_output=True)
        subprocess.run([rcedit_path, exe_path, "--set-version-string", "ProductName", "Whisper Speak"], capture_output=True)
        subprocess.run([rcedit_path, exe_path, "--set-version-string", "OriginalFilename", "Whisper Speak.exe"], capture_output=True)
        subprocess.run([rcedit_path, exe_path, "--set-version-string", "CompanyName", "Whisper Speak"], capture_output=True)
        subprocess.run([rcedit_path, exe_path, "--set-version-string", "InternalName", "Whisper Speak"], capture_output=True)
        subprocess.run([rcedit_path, exe_path, "--set-version-string", "LegalCopyright", "Whisper Speak"], capture_output=True)
        subprocess.run([rcedit_path, exe_path, "--set-version-string", "FileVersion", "1.0.0"], capture_output=True)
        subprocess.run([rcedit_path, exe_path, "--set-version-string", "ProductVersion", "1.0.0"], capture_output=True)

    print("     Done.")

    # ── Step 3: Download AI model ──────────────────────────────────────────
    step(3, total, "Downloading AI model (~140 MB)...")
    print("     This only needs to happen once.")
    result = subprocess.run(
        [sys.executable, "-c", "import whisper; whisper.load_model('base.en')"],
    )
    if result.returncode == 0:
        print("     Done.")
    else:
        print("     [WARNING] Model download failed. It will retry on first launch.")

    # ── Step 4: Start Menu shortcut ──────────────────────────────────────
    step(4, total, "Adding to Start Menu...")
    script_path = os.path.join(DIR, "whisper_speak.py")

    shortcut_path = os.path.join(
        os.environ["APPDATA"],
        "Microsoft", "Windows", "Start Menu", "Programs",
        "Whisper Speak.lnk"
    )
    ps_script = (
        f'$ws = New-Object -ComObject WScript.Shell; '
        f'$sc = $ws.CreateShortcut("{shortcut_path}"); '
        f'$sc.TargetPath = "{exe_path}"; '
        f'$sc.Arguments = "`"{script_path}`""; '
        f'$sc.WorkingDirectory = "{DIR}"; '
        f'$sc.Description = "Whisper Speak"; '
        f'$sc.IconLocation = "{ico_path}"; '
        f'$sc.Save()'
    )
    subprocess.run(["powershell", "-ExecutionPolicy", "Bypass", "-Command", ps_script],
                   capture_output=True)
    if os.path.exists(shortcut_path):
        print("     Done — search 'Whisper Speak' in Start to find it.")
    else:
        print("     [WARNING] Could not create shortcut.")

    # ── Step 5: Launch ────────────────────────────────────────────────────
    step(5, total, "Launching Whisper Speak...")
    subprocess.Popen([exe_path, os.path.join(DIR, "whisper_speak.py")])

    print()
    print("============================================")
    print("  Setup complete! Whisper Speak is")
    print("  running in your system tray.")
    print()
    print("  Press F8 to record, F8 again to")
    print("  transcribe and paste.")
    print()
    print("  To uninstall, double-click uninstall.bat")
    print("============================================")


if __name__ == "__main__":
    main()
