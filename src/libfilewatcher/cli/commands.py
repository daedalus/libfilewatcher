import argparse
import asyncio
import sys
from pathlib import Path

from libfilewatcher import FileWatcher, FileWatcherEvent


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="libfilewatcher",
        description="Cross-platform file system watcher for real-time monitoring.",
    )
    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    watch_parser = subparsers.add_parser(
        "watch", help="Watch a directory for file changes"
    )
    watch_parser.add_argument(
        "directory",
        nargs="?",
        default=".",
        help="Directory to watch (default: current directory)",
    )
    watch_parser.add_argument(
        "--ignore",
        "-i",
        action="append",
        default=[],
        help="Patterns to ignore",
    )

    args = parser.parse_args()

    if args.command is None or args.command == "watch":
        return watch_directory(args.directory, args.ignore)

    return 0


def watch_directory(directory: str, ignore_patterns: list[str]) -> int:
    root_dir = Path(directory).resolve()

    if not root_dir.exists():
        print(f"Error: Directory does not exist: {root_dir}", file=sys.stderr)
        return 1

    if not root_dir.is_dir():
        print(f"Error: Not a directory: {root_dir}", file=sys.stderr)
        return 1

    print(f"Watching: {root_dir}")
    if ignore_patterns:
        print(f"Ignoring: {', '.join(ignore_patterns)}")
    print("Press Ctrl+C to stop...\n")

    watcher = FileWatcher(
        root_dir=str(root_dir),
        ignore_patterns=ignore_patterns if ignore_patterns else None,
    )

    def print_event(event: FileWatcherEvent) -> None:
        event_type_symbol = {"add": "+", "change": "~", "unlink": "-"}.get(
            event.event_type, "?"
        )
        print(f"  {event_type_symbol} {event.event_type:7} {event.file}")

    watcher.add_callback(print_event)
    watcher.start()

    try:
        asyncio.run(asyncio.Event().wait())
    except KeyboardInterrupt:
        print("\n\nStopping watcher...")
        watcher.stop()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
