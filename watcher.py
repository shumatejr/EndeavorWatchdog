import os
import queue
import threading
import time
from pathlib import Path

from watchdog.events import FileSystemEvent, FileSystemEventHandler
from watchdog.observers import Observer

from config import APP_NAME, config, log, notify
from processor import FileProcessor

paused = threading.Event()
work_queue: "queue.Queue[tuple[Path, Path, Path]]" = queue.Queue()


class MyEventHandler(FileSystemEventHandler):

    def on_any_event(self, event: FileSystemEvent) -> None:
        if paused.is_set():
            return

        change_path = Path(str(event.src_path)).resolve()
        parent_path = change_path.parent

        if not (
            event.event_type == "created"
            and event.is_directory is False
            and change_path.match("*.csv")
            and change_path.name.startswith("summary_results_")
            and (settings_path := parent_path / "settings.json").is_file()
        ):
            return

        work_queue.put((change_path, parent_path, settings_path))


def _worker_loop() -> None:
    processor = FileProcessor()
    while True:
        change_path, parent_path, settings_path = work_queue.get()
        try:
            processor.process(change_path, parent_path, settings_path)
        except Exception:
            log.exception("Failed processing %s", change_path)
            notify(APP_NAME, f"Processing failed: {change_path.name} — see log")
        finally:
            work_queue.task_done()


class WatcherService:
    def __init__(self) -> None:
        self.observer: "Observer | None" = None
        self._lock = threading.Lock()

    def start(self) -> None:
        with self._lock:
            self._stop_locked()
            folder = config["input_folder"]
            try:
                os.makedirs(folder, exist_ok=True)
            except OSError as e:
                log.error("Could not create/access input folder %s: %s", folder, e)
                return
            self.observer = Observer()
            self.observer.schedule(MyEventHandler(), folder, recursive=True)
            self.observer.start()
            log.info("Observer started on %s", folder)

    def stop(self) -> None:
        with self._lock:
            self._stop_locked()

    def _stop_locked(self) -> None:
        if self.observer is not None:
            self.observer.stop()
            self.observer.join()
            self.observer = None
            log.info("Observer stopped")

    def is_healthy(self) -> bool:
        obs = self.observer
        return obs is not None and obs.is_alive()


watcher = WatcherService()


def _health_check_loop() -> None:
    while True:
        time.sleep(60)
        if paused.is_set():
            continue
        if not watcher.is_healthy():
            log.warning("Observer not running; restarting")
            notify(APP_NAME, "File watcher restarted after failure — see log")
            watcher.start()


def start_background_threads() -> None:
    threading.Thread(target=_worker_loop, name="processor", daemon=True).start()
    threading.Thread(target=_health_check_loop, name="health", daemon=True).start()
