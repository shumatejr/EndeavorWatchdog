# EndeavorWatchdog

A Windows system-tray application that watches a folder for plate-reader
`summary_results_*.csv` exports, reformats each one into the Clairvoyance `.txt`
layout, and copies the result to a configured output root.

## What it does

1. Watches `config["input_folder"]` (default `C:\AutoExport\`) recursively.
2. On creation of a file matching `summary_results_*.csv` whose parent directory
   also contains a `settings.json`, parses the CSV according to that
   `settings.json` (`plate_format`, `data_columns`).
3. Pivots the per-well rows into one 2D block per data column sized for the
   plate (96 → 8×12, 384 → 16×24, 1536 → 32×48).
4. Writes `<plate_barcode> <YYYY-JJJ-HH-MM>.txt` alongside the CSV, with a
   header `;HTS Barcode ...` / `;<clairvoyance_pc>` and each block labeled.
5. Copies the `.txt` to `<output_root>/<parent_folder_name>/`.

The user controls everything from the tray menu: pause/resume, open log,
set input folder, set output folder, set Clairvoyance PC identifier, toggle
run-at-login.

## Module layout

| File | Responsibility |
| --- | --- |
| [main.py](main.py) | Tray icon, menu, Tk dialogs, app entry point. Wires the rest together. |
| [config.py](config.py) | Defaults, load/save of `%APPDATA%\EndeavorWatchdog\config.json`, rotating logger, `notify()` helper + shared `tray_icon` handle. |
| [processor.py](processor.py) | `FileProcessor` (CSV → txt transform), timestamp parsing, collision-safe output path, plate-shape table. Pure logic — no threads, no UI. |
| [watcher.py](watcher.py) | `watchdog` observer, `WatcherService` lifecycle, event queue, worker thread, health-check thread, `paused` flag. |
| [startup.py](startup.py) | `HKCU\...\Run` registry helpers and the tray menu predicates for "Start at Login". |
| [EndeavorWatchdog.spec](EndeavorWatchdog.spec) | PyInstaller spec (onefile, `console=False`, bundles `icon.ico`). |
| [icon.ico](icon.ico) | Tray icon (running state); paused state is derived by desaturating this at runtime. |

## Runtime threads

- **Main thread** — `pystray` event loop. Owns the tray icon and menu.
- **Observer thread** (watchdog-managed) — detects file-system events, filters
  them, and pushes qualifying `(change_path, parent_path, settings_path)`
  tuples onto `work_queue`. Never blocks on processing.
- **`processor` worker thread** — daemon. Drains `work_queue` serially and
  runs `FileProcessor.process`. Exceptions go to the log and surface a tray
  toast via `notify()`.
- **`health` thread** — daemon. Every 60 s, if not paused and the observer is
  dead, logs a warning, fires a tray notification, and calls `watcher.start()`.
- **Short-lived Tk threads** — created per dialog by `_tk_dialog()`; each spins
  up a hidden `Tk()` root for a `filedialog`/`simpledialog` call and tears it
  down. Keeps Tk off the pystray main loop.

## Data / config locations

- **Config JSON** — `%APPDATA%\EndeavorWatchdog\config.json`. Keys: `input_folder`,
  `output_root`, `clairvoyance_pc`. Defaults fill in any missing key at load.
- **Log** — `%APPDATA%\EndeavorWatchdog\watchdog.log`, rotated at 1 MB × 3
  backups.
- **Startup registration** — `HKCU\Software\Microsoft\Windows\CurrentVersion\Run`,
  value name `EndeavorWatchdog`, data `"<path to EndeavorWatchdog.exe>"`.
  Toggled from the tray menu. Only enabled when running as the frozen exe.

## Pause semantics

`paused` is a `threading.Event`. When set:
- `MyEventHandler.on_any_event` returns immediately (events are discarded, not
  queued).
- The health-check loop skips its restart check.
- The tray icon swaps to a grayscale variant and the tooltip becomes
  `EndeavorWatchdog (paused)`.

Items already in `work_queue` before pausing still get processed — pause is a
front-door gate, not a worker stop.

## Output collision handling

`_next_available_path` in `processor.py` checks if the target `.txt` exists and,
if so, appends `.1`, `.2`, … before the extension. Logs a warning with both
names. Prevents `FileExistsError` from the `'x'`-mode open when a CSV is
reprocessed.

## Error handling philosophy

- Processing errors never kill the worker thread: caught, logged with full
  traceback, surfaced as a tray notification, queue task marked done, loop
  continues.
- Observer failures are detected passively by the health thread rather than
  bubbled up.
- Config read failures fall back to `DEFAULTS` silently (first-run case).
- Registry/startup errors are logged but don't raise.

---

## Build instructions

### Prerequisites

- Windows 10/11
- Python 3.11+ (tested on 3.14)
- Git (optional, for cloning)

### One-time setup

From the project root:

```cmd
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
pip install pyinstaller
```

`requirements.txt` pins the runtime deps (`numpy`, `watchdog`, `pystray`,
`Pillow`). PyInstaller is only needed for building, not for running from
source.

### Run from source

```cmd
.venv\Scripts\python main.py
```

The tray icon appears immediately. The **Start at Login** menu item is grayed
out in this mode — it only makes sense against the frozen exe.

### Build the standalone exe

```cmd
.venv\Scripts\pyinstaller --noconfirm EndeavorWatchdog.spec
```

Output: `dist\EndeavorWatchdog.exe` (roughly 30 MB, onefile, no console
window). `icon.ico` is bundled into the exe via the spec's `datas=` entry and
used as both the tray icon and the file icon.

Double-click to run. Config and log are created on first launch under
`%APPDATA%\EndeavorWatchdog\`.

### Clean rebuild

```cmd
rmdir /s /q build dist
.venv\Scripts\pyinstaller --noconfirm EndeavorWatchdog.spec
```

If a build fails with `PermissionError` on `dist\EndeavorWatchdog.exe`, the
previous build is still running — quit it from the tray first.

### Replacing the icon

Drop a new `icon.ico` into the project root (square, multi-resolution ICO
recommended — 16, 32, 48, 256 px). No code changes needed; rebuild.
