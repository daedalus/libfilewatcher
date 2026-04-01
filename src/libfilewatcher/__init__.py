__version__ = "0.1.0"
__all__ = [
    "FileWatcherEvent",
    "FileWatcher",
    "FileWatcherManager",
    "FileEventHandler",
    "get_watcher_manager",
    "create_file_watcher",
]

from typing import TYPE_CHECKING

from .core import (
    FileEventHandler,
    FileWatcher,
    FileWatcherEvent,
    FileWatcherManager,
    create_file_watcher,
    get_watcher_manager,
)

if TYPE_CHECKING:
    from .cli import main as cli_main
