import os
import sys
import threading
from pathlib import Path

import pystray
from PIL import Image, ImageOps

import config as config_mod
from config import APP_NAME, LOG_PATH, config, log, save_config
from startup import startup_checked, startup_enabled, toggle_startup
from watcher import paused, start_background_threads, watcher


def resource_path(name: str) -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).parent))
    return base / name


def _load_base_icon() -> Image.Image:
    return Image.open(resource_path("icon.ico")).convert("RGBA")


def make_icon_image(is_paused: bool = False) -> Image.Image:
    img = _load_base_icon()
    if not is_paused:
        return img
    gray = ImageOps.grayscale(img).convert("RGBA")
    gray.putalpha(img.split()[-1])
    return gray


def _tk_dialog(func):
    """Run a tkinter dialog from a short-lived thread-local root."""
    import tkinter as tk
    result: dict = {}

    def target():
        root = tk.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        try:
            result["value"] = func(root)
        finally:
            root.destroy()

    t = threading.Thread(target=target)
    t.start()
    t.join()
    return result.get("value")


def set_input_folder(icon, item) -> None:
    from tkinter import filedialog

    def ask(root):
        return filedialog.askdirectory(
            title="Select input folder",
            initialdir=config["input_folder"],
            parent=root,
        )

    folder = _tk_dialog(ask)
    if folder:
        config["input_folder"] = folder
        save_config(config)
        watcher.start()


def set_output_folder(icon, item) -> None:
    from tkinter import filedialog

    def ask(root):
        return filedialog.askdirectory(
            title="Select output root",
            initialdir=config["output_root"],
            parent=root,
        )

    folder = _tk_dialog(ask)
    if folder:
        config["output_root"] = folder
        save_config(config)


def set_clairvoyance_pc(icon, item) -> None:
    from tkinter import simpledialog

    def ask(root):
        return simpledialog.askstring(
            "Clairvoyance PC",
            "Clairvoyance PC identifier:",
            initialvalue=config["clairvoyance_pc"],
            parent=root,
        )

    value = _tk_dialog(ask)
    if value and value.strip():
        config["clairvoyance_pc"] = value.strip()
        save_config(config)


def open_log(icon, item) -> None:
    LOG_PATH.touch(exist_ok=True)
    os.startfile(LOG_PATH)


def toggle_pause(icon, item) -> None:
    if paused.is_set():
        paused.clear()
        log.info("Resumed")
    else:
        paused.set()
        log.info("Paused")
    icon.icon = make_icon_image(is_paused=paused.is_set())
    icon.title = f"{APP_NAME} (paused)" if paused.is_set() else APP_NAME
    icon.update_menu()


def quit_app(icon, item) -> None:
    watcher.stop()
    icon.stop()


def build_menu() -> pystray.Menu:
    return pystray.Menu(
        pystray.MenuItem(lambda item: "Resume" if paused.is_set() else "Pause", toggle_pause),
        pystray.MenuItem("Open Log", open_log),
        pystray.MenuItem("Set Input Folder...", set_input_folder),
        pystray.MenuItem("Set Output Folder...", set_output_folder),
        pystray.MenuItem("Set Clairvoyance PC...", set_clairvoyance_pc),
        pystray.MenuItem(
            "Start at Login",
            toggle_startup,
            checked=startup_checked,
            enabled=startup_enabled,
        ),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Quit", quit_app),
    )


def main() -> None:
    start_background_threads()
    watcher.start()
    icon = pystray.Icon(APP_NAME, make_icon_image(is_paused=paused.is_set()), APP_NAME, build_menu())
    config_mod.tray_icon = icon
    icon.run()


if __name__ == "__main__":
    main()
