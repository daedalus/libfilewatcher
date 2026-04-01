# SPEC.md — file-watcher

## Purpose

Cross-platform file system watcher library that monitors directories for file changes (create, modify, delete, move) and emits events via callbacks or async queue. Built on top of the watchdog library.

## Scope

### In Scope
- File system watching for create, modify, delete, and move events
- Recursive directory monitoring
- Configurable ignore patterns for common patterns (.git, __pycache__, etc.)
- Sync callback-based event handling
- Async queue-based event polling
- Global watcher manager for multiple watchers
- CLI entry point for simple usage

### Not In Scope
- Debouncing/throttling of events
- Specific file type filtering beyond ignore patterns
- Network file system support (NFS, SMB)
- Windows-specific optimization

## Public API / Interface

### `FileWatcherEvent` (dataclass)
- `file: str` — Absolute path to the file that changed
- `event_type: str` — One of: "add", "change", "unlink"

### `FileWatcher` (class)
```python
def __init__(
    self,
    root_dir: Optional[str] = None,
    ignore_patterns: Optional[list[str]] = None,
    enabled: bool = True,
) -> None
```
- `root_dir`: Directory to watch (defaults to cwd)
- `ignore_patterns`: Patterns to ignore (defaults to DEFAULT_IGNORE_PATTERNS)
- `enabled`: Whether watcher is active

```python
def start(self) -> None
```
- Start the file watcher. Idempotent if already running.

```python
def stop(self) -> None
```
- Stop the file watcher. Idempotent if not running.

```python
def add_callback(self, callback: Callable[[FileWatcherEvent], None]) -> None
```
- Add a callback to be invoked on file events.

```python
def remove_callback(self, callback: Callable[[FileWatcherEvent], None]) -> None
```
- Remove a previously added callback.

```python
async def get_event(self, timeout: Optional[float] = None) -> Optional[FileWatcherEvent]
```
- Async event retrieval from internal queue.
- `timeout`: Seconds to wait (None = forever)
- Returns: Next event or None on timeout.

```python
@property
def is_running(self) -> bool
```
- Check if watcher is currently active.

### `FileWatcherManager` (class)
```python
def create_watcher(
    self,
    name: str,
    root_dir: Optional[str] = None,
    ignore_patterns: Optional[list[str]] = None,
    enabled: bool = True,
) -> FileWatcher
```
- Create and register a named watcher.

```python
def get_watcher(self, name: str) -> Optional[FileWatcher]
```
- Retrieve a watcher by name.

```python
def remove_watcher(self, name: str) -> None
```
- Remove and stop a named watcher.

```python
def start_all(self) -> None
```
- Start all registered watchers.

```python
def stop_all(self) -> None
```
- Stop all registered watchers.

### Module-level functions
```python
def get_watcher_manager() -> FileWatcherManager
```
- Get the global watcher manager singleton.

```python
def create_file_watcher(
    name: str = "default",
    root_dir: Optional[str] = None,
    ignore_patterns: Optional[list[str]] = None,
    enabled: bool = True,
    auto_start: bool = False,
) -> FileWatcher
```
- Convenience function to create a watcher with auto-start option.

### CLI
```bash
file-watcher --help
file-watcher watch <directory>
```
- Watch a directory and print events to stdout.

## Data Formats

- Event callback receives `FileWatcherEvent` dataclass
- Event types are string literals: "add", "change", "unlink"
- Ignore patterns support glob-style matching via `pathlib.Path.match()`

## Edge Cases

1. **Watch non-existent directory** — Create if doesn't exist, or error? Error: `ValueError` if path not valid.
2. **Start already-running watcher** — Silently return, no-op.
3. **Stop non-running watcher** — Silently return, no-op.
4. **Remove non-existent watcher** — Silently return, no-op.
5. **Callback raises exception** — Log error, continue processing other callbacks.
6. **Queue full / timeout in get_event** — Return None, don't raise.
7. **Move event with missing dest_path** — Handle gracefully, emit only unlink.
8. **File created in ignored directory** — Skip event, don't emit.
9. **Root dir is a file instead of directory** — Raise `ValueError`.

## Performance & Constraints

- O(n) where n = number of files in watched tree
- Memory: O(1) per event, no buffering of file contents
- Thread safety: Observer runs in background thread, callbacks invoked from that thread
- Default ignore patterns cover common development artifacts