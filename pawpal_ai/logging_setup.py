"""One place to configure logging for the app and the evaluator."""

import logging
from pathlib import Path

LOG_DIR = Path(__file__).resolve().parent.parent / "logs"
LOG_FILE = LOG_DIR / "pawpal_ai.log"
LOG_FORMAT = "%(asctime)s %(levelname)-7s %(name)s: %(message)s"


def setup_logging(level: int = logging.INFO, to_console: bool = False) -> None:
    """Log the pawpal_ai package to logs/pawpal_ai.log (and the console if asked). Safe to call twice."""
    logger = logging.getLogger("pawpal_ai")
    if logger.handlers:  # Streamlit reruns the script on every click
        return
    LOG_DIR.mkdir(exist_ok=True)
    handlers: list[logging.Handler] = [logging.FileHandler(LOG_FILE, encoding="utf-8")]
    if to_console:
        handlers.append(logging.StreamHandler())
    for handler in handlers:
        handler.setFormatter(logging.Formatter(LOG_FORMAT))
        logger.addHandler(handler)
    logger.setLevel(level)
