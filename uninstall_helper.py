"""Whisper Speak — uninstall helper. Removes shortcuts, launcher, and cached models."""

import subprocess
import os
import shutil


def step(n, total, msg):
    print(f"\n[{n}/{total}] {msg}")


def main():
    total = 4

    print("This will remove Whisper Speak from your computer.")
    print()
    print("  - Stop the running app")
    print("  - Remove Start Menu shortcut")
    print("  - Remove launcher executable")
    print("  - Delete cached AI models")
    print()
    print("It will NOT remove Python or Python packages.")
    print()
    choice = input("Continue? (y/n): ").strip().lower()
    if choice != "y":
        print("Cancelled.")
        return

    DIR = os.path.dirname(os.path.abspath(__file__))

    # ── Step 1: Kill running instance ─────────────────────────────────────
    step(1, total, "Stopping Whisper Speak...")
    # Kill by exe name (our named copy)
    subprocess.run(["taskkill", "/IM", "Whisper Speak.exe", "/F"], capture_output=True)
    # Also kill any pythonw instances running our script
    ps_cmd = (
        "Get-CimInstance Win32_Process "
        "| Where-Object { $_.Name -eq 'pythonw.exe' -and $_.CommandLine -like '*whisper_speak*' } "
        "| ForEach-Object { Stop-Process -Id $_.ProcessId -Force }"
    )
    subprocess.run(
        ["powershell", "-ExecutionPolicy", "Bypass", "-Command", ps_cmd],
        capture_output=True, text=True
    )
    print("     Stopped.")

    # ── Step 2: Remove shortcuts ─────────────────────────────────────────
    step(2, total, "Removing shortcuts...")
    programs_dir = os.path.join(
        os.environ["APPDATA"],
        "Microsoft", "Windows", "Start Menu", "Programs"
    )
    removed = False
    for shortcut in [
        os.path.join(programs_dir, "Whisper Speak.lnk"),
        os.path.join(programs_dir, "Startup", "Whisper Speak.lnk"),
    ]:
        if os.path.exists(shortcut):
            os.remove(shortcut)
            removed = True
    print("     Removed." if removed else "     No shortcuts found.")

    # ── Step 3: Remove launcher and settings ─────────────────────────────
    step(3, total, "Removing launcher and settings...")
    for fname in ["Whisper Speak.exe", "settings.json", ".lock"]:
        fpath = os.path.join(DIR, fname)
        if os.path.exists(fpath):
            os.remove(fpath)
    print("     Removed.")

    # ── Step 4: Remove Whisper model cache ────────────────────────────────
    step(4, total, "Removing cached Whisper models...")
    cache_dir = os.path.join(os.path.expanduser("~"), ".cache", "whisper")
    if os.path.exists(cache_dir):
        shutil.rmtree(cache_dir)
        print("     Removed.")
    else:
        print("     No cache found.")

    print()
    print("============================================")
    print("  Uninstall complete.")
    print()
    print("  You can now delete this folder.")
    print()

    # Offer optional package removal
    print("  Would you also like to remove the Python")
    print("  packages installed by Whisper Speak?")
    print("  (Only do this if no other programs use them)")
    print()
    pkg_choice = input("  Remove packages? (y/n): ").strip().lower()
    if pkg_choice == "y":
        print()
        print("  Removing packages...")
        subprocess.run(
            ["pip", "uninstall", "-y",
             "openai-whisper", "torch", "numpy", "sounddevice",
             "keyboard", "pyperclip", "Pillow", "pystray"],
            capture_output=True
        )
        print("  Done.")
    else:
        print()
        print("  Packages were kept. To remove them later,")
        print("  run: pip uninstall openai-whisper torch")
        print("       numpy sounddevice keyboard pyperclip")
        print("       Pillow pystray")

    print()
    print("  Python was left installed in case other")
    print("  programs use it. To remove Python, use")
    print("  Windows Settings > Apps > Installed apps.")
    print("============================================")


if __name__ == "__main__":
    main()
