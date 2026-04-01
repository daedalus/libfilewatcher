"""File watcher for real-time file system monitoring.

This module provides cross-platform file system watching using the watchdog library,
similar to how opencode uses @parcel/watcher. It publishes events when files are
created, modified, or deleted.
"""

import asyncio
import logging
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from watchdog.events import FileSystemEvent, FileSystemEventHandler
from watchdog.observers import Observer

logger = logging.getLogger(__name__)


@dataclass
class FileWatcherEvent:
    """Event emitted when a file changes.

    Attributes:
        file: Absolute path to the file that changed.
        event_type: One of "add", "change", "unlink".
    """

    file: str
    event_type: str


class FileEventHandler(FileSystemEventHandler):
    """Handler for file system events.

    Attributes:
        callback: Function to call when file events occur.
        ignore_patterns: List of patterns to ignore.
    """

    def __init__(
        self,
        callback: Callable[[FileWatcherEvent], None],
        ignore_patterns: list[str] | None = None,
    ) -> None:
        self.callback = callback
        self.ignore_patterns = ignore_patterns or []

    def should_ignore(self, path: str) -> bool:
        """Check if the path should be ignored.

        Args:
            path: The file path to check.

        Returns:
            True if the path matches any ignore pattern, False otherwise.
        """
        path_obj = Path(path)
        for pattern in self.ignore_patterns:
            if pattern in str(path_obj):
                return True
            if path_obj.match(pattern):
                return True
        return False

    def _to_str(self, path: str | bytes) -> str:
        return path.decode("utf-8") if isinstance(path, bytes) else path

    def on_created(self, event: FileSystemEvent) -> None:
        """Handle file creation.

        Args:
            event: The file system event.
        """
        if event.is_directory:
            return
        src = self._to_str(event.src_path)
        if self.should_ignore(src):
            return
        self.callback(FileWatcherEvent(file=src, event_type="add"))
        logger.debug(f"File created: {src}")

    def on_modified(self, event: FileSystemEvent) -> None:
        """Handle file modification.

        Args:
            event: The file system event.
        """
        if event.is_directory:
            return
        src = self._to_str(event.src_path)
        if self.should_ignore(src):
            return
        self.callback(FileWatcherEvent(file=src, event_type="change"))
        logger.debug(f"File modified: {src}")

    def on_deleted(self, event: FileSystemEvent) -> None:
        """Handle file deletion.

        Args:
            event: The file system event.
        """
        if event.is_directory:
            return
        src = self._to_str(event.src_path)
        if self.should_ignore(src):
            return
        self.callback(FileWatcherEvent(file=src, event_type="unlink"))
        logger.debug(f"File deleted: {src}")

    def on_moved(self, event: FileSystemEvent) -> None:
        """Handle file move.

        Args:
            event: The file system event.
        """
        if event.is_directory:
            return
        src = self._to_str(event.src_path)
        if self.should_ignore(src):
            return
        if hasattr(event, "dest_path") and event.dest_path:
            dest = self._to_str(event.dest_path)
            self.callback(FileWatcherEvent(file=dest, event_type="add"))
            dest_str = dest
        else:
            dest_str = ""
        self.callback(FileWatcherEvent(file=src, event_type="unlink"))
        logger.debug(f"File moved: {src} -> {dest_str}")


class FileWatcher:
    """Cross-platform file system watcher.

    Watches directories for file changes and emits events that can be
    used to invalidate caches or trigger other actions.

    Attributes:
        root_dir: The directory being watched.
        ignore_patterns: Patterns to ignore.
        enabled: Whether the watcher is active.

    Example:
        >>> watcher = FileWatcher(root_dir="/tmp/myproject")
        >>> watcher.start()
        >>> event = await watcher.get_event(timeout=5.0)
        >>> print(event)
        >>> watcher.stop()
    """

    DEFAULT_IGNORE_PATTERNS: list[str] = [
        ".git",
        "__pycache__",
        "*.pyc",
        ".pytest_cache",
        "node_modules",
        ".DS_Store",
        "*.swp",
        "*.tmp",
        ".venv",
        "venv",
    ]

    def __init__(
        self,
        root_dir: str | None = None,
        ignore_patterns: list[str] | None = None,
        enabled: bool = True,
    ) -> None:
        """Initialize the file watcher.

        Args:
            root_dir: Directory to watch. Defaults to current working directory.
            ignore_patterns: List of patterns to ignore. Defaults to DEFAULT_IGNORE_PATTERNS.
            enabled: Whether the watcher is active. Can be toggled later.

        Raises:
            ValueError: If root_dir is a file instead of a directory.
        """
        self.root_dir = Path(root_dir) if root_dir else Path.cwd()
        if self.root_dir.is_file():
            raise ValueError(f"root_dir must be a directory, got file: {self.root_dir}")
        self.ignore_patterns = ignore_patterns or self.DEFAULT_IGNORE_PATTERNS
        self.enabled = enabled

        self._observer: Observer | None = None  # type: ignore[valid-type]
        self._handler: FileEventHandler | None = None
        self._event_queue: asyncio.Queue[FileWatcherEvent] = asyncio.Queue()
        self._callbacks: list[Callable[[FileWatcherEvent], None]] = []

    def start(self) -> None:
        """Start watching the file system.

        Idempotent: if already running, this is a no-op.
        """
        if not self.enabled:
            logger.info("File watcher is disabled")
            return

        if self._observer is not None:
            logger.warning("File watcher already running")
            return

        self._handler = FileEventHandler(self._on_event, self.ignore_patterns)

        self._observer = Observer()
        self._observer.schedule(
            self._handler,
            str(self.root_dir),
            recursive=True,
        )
        self._observer.start()
        logger.info(f"File watcher started for: {self.root_dir}")

    def stop(self) -> None:
        """Stop watching the file system.

        Idempotent: if not running, this is a no-op.
        """
        if self._observer is not None:
            self._observer.stop()
            self._observer.join()
            self._observer = None
            logger.info("File watcher stopped")

    def _on_event(self, event: FileWatcherEvent) -> None:
        """Internal callback for file events.

        Args:
            event: The file event to process.
        """
        self._event_queue.put_nowait(event)
        for callback in self._callbacks:
            try:
                callback(event)
            except Exception as e:
                logger.error(f"Error in file watcher callback: {e}")

    def add_callback(self, callback: Callable[[FileWatcherEvent], None]) -> None:
        """Add a callback to be called when files change.

        Args:
            callback: A callable that takes a FileWatcherEvent.
        """
        self._callbacks.append(callback)

    def remove_callback(self, callback: Callable[[FileWatcherEvent], None]) -> None:
        """Remove a callback.

        Args:
            callback: The callback to remove.

        Raises:
            ValueError: If the callback is not registered.
        """
        self._callbacks.remove(callback)

    async def get_event(self, timeout: float | None = None) -> FileWatcherEvent | None:
        """Get the next file event.

        Args:
            timeout: Maximum time to wait for an event in seconds. None = wait forever.

        Returns:
            The next file event, or None if timeout occurred.
        """
        try:
            if timeout is not None:
                return await asyncio.wait_for(self._event_queue.get(), timeout)
            return await self._event_queue.get()
        except TimeoutError:
            return None

    @property
    def is_running(self) -> bool:
        """Check if the watcher is currently running.

        Returns:
            True if the watcher is active, False otherwise.
        """
        return self._observer is not None and self._observer.is_alive()


class FileWatcherManager:
    """Manages multiple file watchers for different directories.

    Example:
        >>> manager = FileWatcherManager()
        >>> watcher = manager.create_watcher("logs", root_dir="/var/log")
        >>> watcher.start()
        >>> manager.start_all()
    """

    def __init__(self) -> None:
        self._watchers: dict[str, FileWatcher] = {}

    def create_watcher(
        self,
        name: str,
        root_dir: str | None = None,
        ignore_patterns: list[str] | None = None,
        enabled: bool = True,
    ) -> FileWatcher:
        """Create and register a new file watcher.

        Args:
            name: Unique name for this watcher.
            root_dir: Directory to watch.
            ignore_patterns: Patterns to ignore.
            enabled: Whether the watcher is active.

        Returns:
            The created FileWatcher instance.
        """
        watcher = FileWatcher(
            root_dir=root_dir,
            ignore_patterns=ignore_patterns,
            enabled=enabled,
        )
        self._watchers[name] = watcher
        return watcher

    def get_watcher(self, name: str) -> FileWatcher | None:
        """Get a watcher by name.

        Args:
            name: The name of the watcher.

        Returns:
            The FileWatcher instance, or None if not found.
        """
        return self._watchers.get(name)

    def remove_watcher(self, name: str) -> None:
        """Remove and stop a watcher.

        Idempotent: if watcher doesn't exist, this is a no-op.

        Args:
            name: The name of the watcher to remove.
        """
        watcher = self._watchers.pop(name, None)
        if watcher:
            watcher.stop()

    def start_all(self) -> None:
        """Start all registered watchers."""
        for watcher in self._watchers.values():
            watcher.start()

    def stop_all(self) -> None:
        """Stop all registered watchers."""
        for watcher in self._watchers.values():
            watcher.stop()


_watcher_manager: FileWatcherManager | None = None


def get_watcher_manager() -> FileWatcherManager:
    """Get the global watcher manager instance.

    Returns:
        The global FileWatcherManager singleton.
    """
    global _watcher_manager
    if _watcher_manager is None:
        _watcher_manager = FileWatcherManager()
    return _watcher_manager


def create_file_watcher(
    name: str = "default",
    root_dir: str | None = None,
    ignore_patterns: list[str] | None = None,
    enabled: bool = True,
    auto_start: bool = False,
) -> FileWatcher:
    """Convenience function to create a file watcher.

    Args:
        name: Unique name for this watcher.
        root_dir: Directory to watch.
        ignore_patterns: Patterns to ignore.
        enabled: Whether the watcher is active.
        auto_start: Whether to automatically start the watcher.

    Returns:
        The created FileWatcher instance.

    Example:
        >>> watcher = create_file_watcher("myapp", root_dir=".")
        >>> watcher.start()
    """
    manager = get_watcher_manager()
    watcher = manager.create_watcher(
        name=name,
        root_dir=root_dir,
        ignore_patterns=ignore_patterns,
        enabled=enabled,
    )
    if auto_start:
        watcher.start()
    return watcher
