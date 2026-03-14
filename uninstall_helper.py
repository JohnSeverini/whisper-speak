"""Whisper Speak — uninstall helper with simple GUI."""

import subprocess
import os
import shutil
import tkinter as tk
from tkinter import ttk, messagebox


def get_cache_size():
    """Get the size of the whisper model cache in MB."""
    cache_dir = os.path.join(os.path.expanduser("~"), ".cache", "whisper")
    if not os.path.exists(cache_dir):
        return 0
    total = sum(
        os.path.getsize(os.path.join(dp, f))
        for dp, _, fnames in os.walk(cache_dir)
        for f in fnames
    )
    return total / (1024 * 1024)


def do_uninstall(delete_models, delete_packages, status_label, root):
    """Run the uninstall steps."""
    DIR = os.path.dirname(os.path.abspath(__file__))

    status_label.config(text="Stopping Whisper Speak...")
    root.update()
    subprocess.run(["taskkill", "/IM", "Whisper Speak.exe", "/F"], capture_output=True)
    ps_cmd = (
        "Get-CimInstance Win32_Process "
        "| Where-Object { $_.Name -eq 'pythonw.exe' -and $_.CommandLine -like '*whisper_speak*' } "
        "| ForEach-Object { Stop-Process -Id $_.ProcessId -Force }"
    )
    subprocess.run(
        ["powershell", "-ExecutionPolicy", "Bypass", "-Command", ps_cmd],
        capture_output=True, text=True
    )

    status_label.config(text="Removing shortcuts...")
    root.update()
    programs_dir = os.path.join(
        os.environ["APPDATA"],
        "Microsoft", "Windows", "Start Menu", "Programs"
    )
    for shortcut in [
        os.path.join(programs_dir, "Whisper Speak.lnk"),
        os.path.join(programs_dir, "Startup", "Whisper Speak.lnk"),
    ]:
        if os.path.exists(shortcut):
            os.remove(shortcut)

    status_label.config(text="Removing launcher and settings...")
    root.update()
    for fname in ["Whisper Speak.exe", "settings.json", ".lock"]:
        fpath = os.path.join(DIR, fname)
        if os.path.exists(fpath):
            os.remove(fpath)

    if delete_models:
        status_label.config(text="Deleting cached AI models...")
        root.update()
        cache_dir = os.path.join(os.path.expanduser("~"), ".cache", "whisper")
        if os.path.exists(cache_dir):
            shutil.rmtree(cache_dir)

    if delete_packages:
        status_label.config(text="Removing Python packages (this may take a moment)...")
        root.update()
        subprocess.run(
            ["pip", "uninstall", "-y",
             "openai-whisper", "torch", "numpy", "sounddevice",
             "keyboard", "pyperclip", "Pillow", "pystray"],
            capture_output=True
        )

    status_label.config(text="")
    root.update()
    messagebox.showinfo(
        "Whisper Speak",
        "Uninstall complete.\n\n"
        "You can now delete this folder.\n\n"
        "Python was left installed in case other\n"
        "programs use it. To remove Python, use\n"
        "Windows Settings > Apps > Installed apps."
    )
    root.destroy()


def main():
    root = tk.Tk()
    root.title("Whisper Speak — Uninstall")
    root.resizable(False, False)
    root.attributes("-topmost", True)

    frame = ttk.Frame(root, padding=20)
    frame.pack()

    ttk.Label(frame, text="Uninstall Whisper Speak", font=("Segoe UI", 12, "bold")).pack(anchor="w")
    ttk.Label(frame, text=(
        "This will remove the Start Menu shortcut,\n"
        "launcher executable, and settings."
    ), foreground="gray").pack(anchor="w", pady=(5, 15))

    # Optional: delete models
    cache_mb = get_cache_size()
    model_var = tk.BooleanVar(value=False)
    if cache_mb > 0:
        ttk.Checkbutton(
            frame,
            text=f"Also delete cached AI models (~{cache_mb:.0f} MB)",
            variable=model_var
        ).pack(anchor="w", pady=2)
    else:
        ttk.Label(frame, text="No cached AI models found.", foreground="gray").pack(anchor="w", pady=2)

    # Optional: delete packages
    pkg_var = tk.BooleanVar(value=False)
    ttk.Checkbutton(
        frame,
        text="Also remove Python packages installed by Whisper Speak",
        variable=pkg_var
    ).pack(anchor="w", pady=2)
    ttk.Label(frame, text="(Only check this if no other programs use them)",
              foreground="gray").pack(anchor="w", padx=(20, 0))

    # Status label
    status_label = ttk.Label(frame, text="", foreground="blue")
    status_label.pack(anchor="w", pady=(15, 0))

    # Buttons
    btn_frame = ttk.Frame(frame)
    btn_frame.pack(fill="x", pady=(15, 0))

    def on_uninstall():
        uninstall_btn.config(state="disabled")
        cancel_btn.config(state="disabled")
        do_uninstall(model_var.get(), pkg_var.get(), status_label, root)

    cancel_btn = ttk.Button(btn_frame, text="Cancel", command=root.destroy)
    cancel_btn.pack(side="right", padx=(5, 0))
    uninstall_btn = ttk.Button(btn_frame, text="Uninstall", command=on_uninstall)
    uninstall_btn.pack(side="right")

    # Center window
    root.update_idletasks()
    w = root.winfo_width()
    h = root.winfo_height()
    x = (root.winfo_screenwidth() - w) // 2
    y = (root.winfo_screenheight() - h) // 2
    root.geometry(f"+{x}+{y}")

    root.mainloop()


if __name__ == "__main__":
    main()
