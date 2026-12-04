import contextlib
import logging
import os
import pathlib
from datetime import datetime

KEEP_LOGS = 14


def setup_logging(
    log_dir: str = "logs",
    log_level: int = logging.INFO,
) -> logging.Logger:
    pathlib.Path(log_dir).mkdir(mode=0o700, exist_ok=True, parents=True)
    with contextlib.suppress(OSError):
        os.chmod(log_dir, 0o700)

    _prune_logs(log_dir)
    log_filename = datetime.now().strftime("cloutfox_%Y%m%d.log")
    log_path = os.path.join(log_dir, log_filename)

    logger = logging.getLogger("cloutfox")
    logger.setLevel(log_level)

    if logger.handlers:
        return logger

    file_handler = logging.FileHandler(log_path, encoding="utf-8")
    file_handler.setLevel(log_level)
    with contextlib.suppress(OSError):
        os.chmod(log_path, 0o600)

    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.WARNING)

    formatter = logging.Formatter(
        "%(asctime)s - %(levelname)s - %(name)s - %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    file_handler.setFormatter(formatter)
    console_handler.setFormatter(formatter)

    logger.addHandler(file_handler)
    logger.addHandler(console_handler)

    return logger


def _prune_logs(log_dir: str, keep: int = KEEP_LOGS) -> None:
    """Keep the newest daily logs; an install left running for months must not fill the disk."""
    try:
        files = sorted(
            pathlib.Path(log_dir).glob("cloutfox_*.log"),
            key=lambda path: path.stat().st_mtime,
            reverse=True,
        )
    except OSError:
        return
    for old in files[keep:]:
        with contextlib.suppress(OSError):
            old.unlink()


def get_logger(name: str | None = None) -> logging.Logger:
    if name:
        return logging.getLogger(f"cloutfox.{name}")
    return logging.getLogger("cloutfox")
