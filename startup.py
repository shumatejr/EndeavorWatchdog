import sys

from config import log

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_VALUE = "EndeavorWatchdog"


def _is_frozen() -> bool:
    return getattr(sys, "frozen", False)


def _winreg():
    import winreg
    return winreg


def startup_entry_exists() -> bool:
    winreg = _winreg()
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_READ) as key:
            winreg.QueryValueEx(key, RUN_VALUE)
        return True
    except FileNotFoundError:
        return False
    except OSError as e:
        log.error("Reading Run key failed: %s", e)
        return False


def create_startup_entry() -> bool:
    winreg = _winreg()
    exe = sys.executable
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            winreg.SetValueEx(key, RUN_VALUE, 0, winreg.REG_SZ, f'"{exe}"')
        log.info("Startup entry created for %s", exe)
        return True
    except OSError as e:
        log.error("Creating Run entry failed: %s", e)
        return False


def delete_startup_entry() -> bool:
    winreg = _winreg()
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            winreg.DeleteValue(key, RUN_VALUE)
        log.info("Startup entry deleted")
        return True
    except FileNotFoundError:
        return True
    except OSError as e:
        log.error("Deleting Run entry failed: %s", e)
        return False


def toggle_startup(icon, item) -> None:
    if startup_entry_exists():
        delete_startup_entry()
    else:
        create_startup_entry()
    icon.update_menu()


def startup_checked(item) -> bool:
    return startup_entry_exists()


def startup_enabled(item) -> bool:
    return _is_frozen()
