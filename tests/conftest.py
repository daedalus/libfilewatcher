import pytest


@pytest.fixture
def reset_watcher_manager():
    """Reset the global watcher manager after each test."""
    import libfilewatcher.core as core

    yield

    core._watcher_manager = None
