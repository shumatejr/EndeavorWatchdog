import json
import logging
import logging.handlers
import os
from json.decoder import JSONDecodeError
from pathlib import Path

APP_NAME = "EndeavorWatchdog"

DEFAULTS = {
    "input_folder": "C:/AutoExport/",
    "output_root": "Y:/",
    "clairvoyance_pc": "CLAIRVOYANCE_S",
}

CONFIG_DIR = Path(os.environ.get("APPDATA", str(Path.home()))) / APP_NAME
CONFIG_PATH = CONFIG_DIR / "config.json"
LOG_PATH = CONFIG_DIR / "watchdog.log"


def load_config() -> dict:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    if CONFIG_PATH.is_file():
        try:
            with open(CONFIG_PATH, "r") as f:
                return {**DEFAULTS, **json.load(f)}
        except (JSONDecodeError, OSError):
            pass
    return dict(DEFAULTS)


def save_config(cfg: dict) -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    with open(CONFIG_PATH, "w") as f:
        json.dump(cfg, f, indent=2)


config = load_config()

log = logging.getLogger(APP_NAME)
log.setLevel(logging.INFO)
_log_handler = logging.handlers.RotatingFileHandler(
    LOG_PATH, maxBytes=1_000_000, backupCount=3, encoding="utf-8"
)
_log_handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
log.addHandler(_log_handler)

tray_icon = None


def notify(title: str, message: str) -> None:
    if tray_icon is None:
        return
    try:
        tray_icon.notify(message, title)
    except Exception:
        log.exception("Tray notification failed")
