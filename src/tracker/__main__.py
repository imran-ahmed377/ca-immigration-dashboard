"""Command-line entry point: parse arguments, set up logging, and run the pipeline."""

import argparse
import datetime as dt
import logging
import os
from collections.abc import Sequence
from enum import IntEnum
from pathlib import Path

from tracker.config import load_config
from tracker.errors import ConfigError, ValidationError
from tracker.http import HttpClient
from tracker.models import Status
from tracker.pipeline import run
from tracker.storage import Storage

# Paths are relative to the current folder, so run the pipeline from the repository root.
CONFIG_PATH = Path("config/sources.yaml")
DATA_DIR = Path("site/data")
SCHEMAS_DIR = Path("schemas")

# GitHub Actions sets this variable. Anywhere else the run is called "local".
RUN_ID_VARIABLE = "GITHUB_RUN_ID"
LOCAL_RUN_ID = "local"

LOG_LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR")
LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"

logger = logging.getLogger("tracker")


class ExitCode(IntEnum):
    """Process exit codes (SPEC P8)."""

    OK = 0
    FAILED = 1
    USAGE = 2


def main(argv: Sequence[str] | None = None, *, now: dt.datetime | None = None) -> int:
    """Run the pipeline from the command line and return its exit code.

    Args:
        argv: Arguments after the program name. Defaults to the real command line.
        now: The time of this run. Defaults to the current time. Tests set it.
    """
    args = _parser().parse_args(argv)
    logging.basicConfig(format=LOG_FORMAT)
    logging.getLogger().setLevel(args.log_level)

    try:
        config = load_config(CONFIG_PATH)
    except ConfigError as err:
        logger.error("Invalid config: %s", err)
        return ExitCode.USAGE
    known = {source.id for source in config.sources}
    if unknown := set(args.source or ()) - known:
        logger.error(
            "Unknown --source: %s. Known: %s", ", ".join(sorted(unknown)), ", ".join(sorted(known))
        )
        return ExitCode.USAGE

    try:
        statuses = run(
            config,
            Storage(DATA_DIR, SCHEMAS_DIR),
            HttpClient(config.user_agent),
            now=now or dt.datetime.now(dt.UTC),
            run_id=os.environ.get(RUN_ID_VARIABLE) or LOCAL_RUN_ID,
            only=args.source,
            dry_run=args.dry_run,
        )
    except ValidationError as err:
        logger.error("Nothing was written: %s", err)
        return ExitCode.FAILED

    # A run in which every selected source was skipped also has nothing to show for itself.
    succeeded = sum(status.status is Status.OK for status in statuses)
    logger.info("Finished: %d of %d sources succeeded", succeeded, len(statuses))
    return ExitCode.OK if succeeded else ExitCode.FAILED


def _parser() -> argparse.ArgumentParser:
    """Describe the command-line options (SPEC P1)."""
    parser = argparse.ArgumentParser(
        prog="python -m tracker",
        description="Fetch the configured sources and update the JSON files in site/data/.",
    )
    parser.add_argument(
        "--source",
        action="append",
        metavar="ID",
        help="run only this source; repeat to run several (others keep their data)",
    )
    parser.add_argument(
        "--dry-run", action="store_true", help="fetch, parse, and validate, but write nothing"
    )
    parser.add_argument("--log-level", choices=LOG_LEVELS, default="INFO", help="default: INFO")
    return parser


if __name__ == "__main__":
    raise SystemExit(main())
