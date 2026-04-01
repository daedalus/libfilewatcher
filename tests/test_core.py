import asyncio
import tempfile
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from libfilewatcher import (
    FileWatcher,
    FileWatcherEvent,
    FileWatcherManager,
    create_file_watcher,
    get_watcher_manager,
)


class TestFileWatcherEvent:
    """Tests for FileWatcherEvent dataclass."""

    def test_event_creation(self):
        """Test creating a FileWatcherEvent."""
        event = FileWatcherEvent(file="/path/to/file.txt", event_type="add")
        assert event.file == "/path/to/file.txt"
        assert event.event_type == "add"

    def test_event_types(self):
        """Test all valid event types."""
        for event_type in ["add", "change", "unlink"]:
            event = FileWatcherEvent(file="/test.txt", event_type=event_type)
            assert event.event_type == event_type


class TestFileWatcherInit:
    """Tests for FileWatcher initialization."""

    def test_default_root_dir(self):
        """Test default root directory is current working directory."""
        watcher = FileWatcher()
        assert watcher.root_dir == Path.cwd()

    def test_custom_root_dir(self):
        """Test custom root directory."""
        with tempfile.TemporaryDirectory() as tmpdir:
            watcher = FileWatcher(root_dir=tmpdir)
            assert watcher.root_dir == Path(tmpdir)

    def test_custom_ignore_patterns(self):
        """Test custom ignore patterns."""
        patterns = ["*.log", "*.tmp"]
        watcher = FileWatcher(ignore_patterns=patterns)
        assert watcher.ignore_patterns == patterns

    def test_default_ignore_patterns(self):
        """Test default ignore patterns."""
        watcher = FileWatcher()
        assert ".git" in watcher.ignore_patterns
        assert "__pycache__" in watcher.ignore_patterns
        assert "*.pyc" in watcher.ignore_patterns

    def test_enabled_parameter(self):
        """Test enabled parameter."""
        watcher_enabled = FileWatcher(enabled=True)
        watcher_disabled = FileWatcher(enabled=False)
        assert watcher_enabled.enabled is True
        assert watcher_disabled.enabled is False


class TestFileWatcherStartStop:
    """Tests for FileWatcher start/stop functionality."""

    def test_start_observer(self):
        """Test starting the watcher creates observer."""
        with tempfile.TemporaryDirectory() as tmpdir:
            watcher = FileWatcher(root_dir=tmpdir)
            watcher.start()
            try:
                assert watcher.is_running is True
                assert watcher._observer is not None
            finally:
                watcher.stop()

    def test_start_disabled_watcher(self):
        """Test starting a disabled watcher logs info and does not start."""
        with tempfile.TemporaryDirectory() as tmpdir:
            watcher = FileWatcher(root_dir=tmpdir, enabled=False)
            watcher.start()
            assert watcher.is_running is False

    def test_start_already_running(self):
        """Test starting an already running watcher is idempotent."""
        with tempfile.TemporaryDirectory() as tmpdir:
            watcher = FileWatcher(root_dir=tmpdir)
            watcher.start()
            try:
                watcher.start()  # Should not raise
                assert watcher.is_running is True
            finally:
                watcher.stop()

    def test_stop_observer(self):
        """Test stopping the watcher stops observer."""
        with tempfile.TemporaryDirectory() as tmpdir:
            watcher = FileWatcher(root_dir=tmpdir)
            watcher.start()
            assert watcher.is_running is True
            watcher.stop()
            assert watcher.is_running is False

    def test_stop_not_running(self):
        """Test stopping a non-running watcher is idempotent."""
        with tempfile.TemporaryDirectory() as tmpdir:
            watcher = FileWatcher(root_dir=tmpdir)
            watcher.stop()  # Should not raise
            assert watcher.is_running is False


class TestFileWatcherCallbacks:
    """Tests for FileWatcher callback functionality."""

    def test_add_callback(self):
        """Test adding a callback."""
        with tempfile.TemporaryDirectory() as tmpdir:
            watcher = FileWatcher(root_dir=tmpdir)
            callback = MagicMock()
            watcher.add_callback(callback)
            assert callback in watcher._callbacks

    def test_remove_callback(self):
        """Test removing a callback."""
        with tempfile.TemporaryDirectory() as tmpdir:
            watcher = FileWatcher(root_dir=tmpdir)
            callback = MagicMock()
            watcher.add_callback(callback)
            watcher.remove_callback(callback)
            assert callback not in watcher._callbacks

    def test_remove_nonexistent_callback_raises(self):
        """Test removing a non-existent callback raises ValueError."""
        with tempfile.TemporaryDirectory() as tmpdir:
            watcher = FileWatcher(root_dir=tmpdir)
            callback = MagicMock()
            with pytest.raises(ValueError):
                watcher.remove_callback(callback)

    def test_callback_exception_handled(self):
        """Test callback exceptions are logged and don't break other callbacks."""
        with tempfile.TemporaryDirectory() as tmpdir:
            watcher = FileWatcher(root_dir=tmpdir)
            callback1 = MagicMock(side_effect=RuntimeError("error"))
            callback2 = MagicMock()
            watcher.add_callback(callback1)
            watcher.add_callback(callback2)

            event = FileWatcherEvent(file="/test.txt", event_type="add")
            watcher._on_event(event)

            callback1.assert_called_once()
            callback2.assert_called_once()


class TestFileWatcherGetEvent:
    """Tests for async get_event method."""

    @pytest.mark.asyncio
    async def test_get_event_returns_event(self):
        """Test get_event returns an event from the queue."""
        with tempfile.TemporaryDirectory() as tmpdir:
            watcher = FileWatcher(root_dir=tmpdir)
            event = FileWatcherEvent(file="/test.txt", event_type="add")
            watcher._event_queue.put_nowait(event)

            result = await watcher.get_event(timeout=0.1)
            assert result == event

    @pytest.mark.asyncio
    async def test_get_event_timeout_returns_none(self):
        """Test get_event returns None on timeout."""
        with tempfile.TemporaryDirectory() as tmpdir:
            watcher = FileWatcher(root_dir=tmpdir)

            result = await watcher.get_event(timeout=0.1)
            assert result is None

    @pytest.mark.asyncio
    async def test_get_event_no_timeout(self):
        """Test get_event waits forever when timeout is None."""
        with tempfile.TemporaryDirectory() as tmpdir:
            watcher = FileWatcher(root_dir=tmpdir)
            event = FileWatcherEvent(file="/test.txt", event_type="add")

            async def put_event():
                await asyncio.sleep(0.1)
                watcher._event_queue.put_nowait(event)

            task = asyncio.create_task(put_event())
            result = await watcher.get_event()
            await task

            assert result == event


class TestFileWatcherIsRunning:
    """Tests for is_running property."""

    def test_is_running_when_started(self):
        """Test is_running returns True when watcher is started."""
        with tempfile.TemporaryDirectory() as tmpdir:
            watcher = FileWatcher(root_dir=tmpdir)
            watcher.start()
            try:
                assert watcher.is_running is True
            finally:
                watcher.stop()

    def test_is_running_when_stopped(self):
        """Test is_running returns False when watcher is stopped."""
        with tempfile.TemporaryDirectory() as tmpdir:
            watcher = FileWatcher(root_dir=tmpdir)
            watcher.start()
            watcher.stop()
            assert watcher.is_running is False


class TestFileWatcherIgnorePatterns:
    """Tests for ignore pattern functionality."""

    def test_should_ignore_pattern_in_path(self):
        """Test ignoring patterns that appear in the path."""
        from libfilewatcher import FileEventHandler

        handler = FileEventHandler(lambda e: None, ignore_patterns=[".git"])
        assert handler.should_ignore("/tmp/.git/config") is True

    def test_should_ignore_glob_pattern(self):
        """Test ignoring patterns that match glob."""
        from libfilewatcher import FileEventHandler

        handler = FileEventHandler(lambda e: None, ignore_patterns=["*.pyc"])
        assert handler.should_ignore("/tmp/file.pyc") is True

    def test_should_not_ignore_non_matching(self):
        """Test not ignoring files that don't match patterns."""
        from libfilewatcher import FileEventHandler

        handler = FileEventHandler(lambda e: None, ignore_patterns=["*.pyc"])
        assert handler.should_ignore("/tmp/file.txt") is False


class TestFileWatcherManager:
    """Tests for FileWatcherManager."""

    def test_create_watcher(self):
        """Test creating a watcher."""
        manager = FileWatcherManager()
        watcher = manager.create_watcher("test", root_dir="/tmp")
        assert watcher is not None
        assert manager.get_watcher("test") is watcher

    def test_get_nonexistent_watcher(self):
        """Test getting a non-existent watcher returns None."""
        manager = FileWatcherManager()
        assert manager.get_watcher("nonexistent") is None

    def test_remove_watcher(self):
        """Test removing a watcher."""
        manager = FileWatcherManager()
        watcher = manager.create_watcher("test")
        watcher.start()
        try:
            manager.remove_watcher("test")
            assert manager.get_watcher("test") is None
            assert watcher.is_running is False
        finally:
            watcher.stop()

    def test_remove_nonexistent_watcher(self):
        """Test removing a non-existent watcher is idempotent."""
        manager = FileWatcherManager()
        manager.remove_watcher("nonexistent")  # Should not raise

    def test_start_all(self):
        """Test starting all watchers."""
        manager = FileWatcherManager()
        with tempfile.TemporaryDirectory() as tmpdir:
            w1 = manager.create_watcher("w1", root_dir=tmpdir)
            w2 = manager.create_watcher("w2", root_dir=tmpdir)
            manager.start_all()
            try:
                assert w1.is_running is True
                assert w2.is_running is True
            finally:
                manager.stop_all()

    def test_stop_all(self):
        """Test stopping all watchers."""
        manager = FileWatcherManager()
        with tempfile.TemporaryDirectory() as tmpdir:
            w1 = manager.create_watcher("w1", root_dir=tmpdir)
            w2 = manager.create_watcher("w2", root_dir=tmpdir)
            manager.start_all()
            manager.stop_all()
            assert w1.is_running is False
            assert w2.is_running is False


class TestModuleLevelFunctions:
    """Tests for module-level convenience functions."""

    def test_get_watcher_manager_singleton(self):
        """Test get_watcher_manager returns singleton."""
        m1 = get_watcher_manager()
        m2 = get_watcher_manager()
        assert m1 is m2

    def test_create_file_watcher(self):
        """Test create_file_watcher convenience function."""
        watcher = create_file_watcher("test")
        assert watcher is not None
        manager = get_watcher_manager()
        assert manager.get_watcher("test") is watcher


@pytest.fixture
def temp_watch_dir():
    """Create a temporary directory for watching."""
    with tempfile.TemporaryDirectory() as tmpdir:
        yield tmpdir


class TestIntegration:
    """Integration tests for real file system events."""

    def test_create_file_emits_event(self, temp_watch_dir):
        """Test that creating a file emits an add event."""
        watcher = FileWatcher(root_dir=temp_watch_dir)
        events = []

        def collect_event(event: FileWatcherEvent) -> None:
            events.append(event)

        watcher.add_callback(collect_event)
        watcher.start()

        try:
            test_file = Path(temp_watch_dir) / "test.txt"
            test_file.write_text("content")

            import time

            time.sleep(0.2)

            add_events = [e for e in events if e.event_type == "add"]
            assert len(add_events) >= 1
            assert "test.txt" in add_events[0].file
        finally:
            watcher.stop()

    def test_modify_file_emits_event(self, temp_watch_dir):
        """Test that modifying a file emits a change event."""
        test_file = Path(temp_watch_dir) / "test.txt"
        test_file.write_text("initial")

        watcher = FileWatcher(root_dir=temp_watch_dir)
        events = []

        def collect_event(event: FileWatcherEvent) -> None:
            events.append(event)

        watcher.add_callback(collect_event)
        watcher.start()

        try:
            test_file.write_text("modified")

            import time

            time.sleep(0.2)

            change_events = [e for e in events if e.event_type == "change"]
            assert len(change_events) >= 1
        finally:
            watcher.stop()

    def test_delete_file_emits_event(self, temp_watch_dir):
        """Test that deleting a file emits an unlink event."""
        test_file = Path(temp_watch_dir) / "test.txt"
        test_file.write_text("content")

        watcher = FileWatcher(root_dir=temp_watch_dir)
        events = []

        def collect_event(event: FileWatcherEvent) -> None:
            events.append(event)

        watcher.add_callback(collect_event)
        watcher.start()

        try:
            test_file.unlink()

            import time

            time.sleep(0.2)

            unlink_events = [e for e in events if e.event_type == "unlink"]
            assert len(unlink_events) >= 1
        finally:
            watcher.stop()

    def test_ignored_directory_no_event(self, temp_watch_dir):
        """Test that files in ignored directories don't emit events."""
        ignored_dir = Path(temp_watch_dir) / ".git"
        ignored_dir.mkdir()

        watcher = FileWatcher(root_dir=temp_watch_dir)
        events = []

        def collect_event(event: FileWatcherEvent) -> None:
            events.append(event)

        watcher.add_callback(collect_event)
        watcher.start()

        try:
            test_file = ignored_dir / "config"
            test_file.write_text("content")

            import time

            time.sleep(0.2)

            assert len(events) == 0
        finally:
            watcher.stop()

    def test_move_file_emits_events(self, temp_watch_dir):
        """Test that moving a file emits add and unlink events."""
        test_file = Path(temp_watch_dir) / "old.txt"
        test_file.write_text("content")

        watcher = FileWatcher(root_dir=temp_watch_dir)
        events = []

        def collect_event(event: FileWatcherEvent) -> None:
            events.append(event)

        watcher.add_callback(collect_event)
        watcher.start()

        try:
            test_file.rename(Path(temp_watch_dir) / "new.txt")

            import time

            time.sleep(0.2)

            event_types = [e.event_type for e in events]
            assert "add" in event_types
            assert "unlink" in event_types
        finally:
            watcher.stop()
