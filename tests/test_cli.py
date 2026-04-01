import sys
from unittest.mock import patch

import pytest

from libfilewatcher.cli.commands import main, watch_directory


class TestCLI:
    """Tests for CLI functionality."""

    def test_main_help(self):
        """Test main function with --help argument."""
        with patch.object(sys, "argv", ["libfilewatcher", "--help"]):
            with pytest.raises(SystemExit) as exc_info:
                main()
            assert exc_info.value.code == 0

    def test_main_watch_nonexistent_directory(self):
        """Test watching a nonexistent directory returns error."""
        with patch.object(
            sys, "argv", ["libfilewatcher", "watch", "/nonexistent/path"]
        ):
            result = main()
            assert result == 1

    def test_watch_directory_nonexistent(self):
        """Test watch_directory with nonexistent path."""
        result = watch_directory("/nonexistent/path/that/does/not/exist", [])
        assert result == 1

    def test_watch_directory_is_file(self, tmp_path):
        """Test watch_directory with a file instead of directory."""
        test_file = tmp_path / "test.txt"
        test_file.write_text("content")
        result = watch_directory(str(test_file), [])
        assert result == 1

    def test_watch_directory_valid(self, tmp_path):
        """Test watch_directory with valid directory."""
        with patch.object(sys, "argv", ["libfilewatcher", "watch", str(tmp_path)]):
            with patch("asyncio.run", side_effect=KeyboardInterrupt):
                with patch("libfilewatcher.cli.commands.FileWatcher") as mock_watcher:
                    mock_instance = mock_watcher.return_value
                    result = watch_directory(str(tmp_path), [])
                    assert result == 0
                    mock_instance.start.assert_called_once()
                    mock_instance.stop.assert_called_once()

    def test_watch_directory_with_ignore_patterns(self, tmp_path):
        """Test watch_directory with ignore patterns."""
        with patch.object(sys, "argv", ["libfilewatcher", "watch", str(tmp_path)]):
            with patch("asyncio.run"):
                with patch("libfilewatcher.cli.commands.FileWatcher") as mock_watcher:
                    result = watch_directory(str(tmp_path), ["*.log", "*.tmp"])
                    assert result == 0
                    mock_watcher.assert_called_once()
                    call_kwargs = mock_watcher.call_args[1]
                    assert call_kwargs["ignore_patterns"] == ["*.log", "*.tmp"]
