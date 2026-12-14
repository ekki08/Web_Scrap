import logging
import os
from datetime import datetime

from core import PROJECT_ROOT


class LoggerManager:
    """Logger that writes to the console and to a timestamped file in logs/."""

    def __init__(self, name="web_scrap", base_dir=None, log_level=logging.INFO):
        self.base_dir = base_dir or os.path.join(PROJECT_ROOT, "logs")
        os.makedirs(self.base_dir, exist_ok=True)

        log_filename = datetime.now().strftime("%Y-%m-%d_%H-%M-%S.log")
        self.log_path = os.path.join(self.base_dir, log_filename)

        # A named logger (instead of reconfiguring the root logger) so several
        # spiders/tests can each have their own handlers without clashing.
        self.logger = logging.getLogger(name)
        self.logger.setLevel(log_level)
        self.logger.propagate = False
        for handler in list(self.logger.handlers):
            handler.close()
            self.logger.removeHandler(handler)

        formatter = logging.Formatter("%(asctime)s | %(levelname)s | %(message)s")
        file_handler = logging.FileHandler(self.log_path, encoding="utf-8")
        stream_handler = logging.StreamHandler()
        for handler in (file_handler, stream_handler):
            handler.setFormatter(formatter)
            self.logger.addHandler(handler)

        self.logger.info(f"Logger initialized -> {self.log_path}")

    def info(self, msg):
        self.logger.info(msg)

    def warning(self, msg):
        self.logger.warning(msg)

    def error(self, msg):
        self.logger.error(msg)

    def debug(self, msg):
        self.logger.debug(msg)

    def close(self):
        """Release file handles (useful in tests and on Windows)."""
        for handler in list(self.logger.handlers):
            handler.close()
            self.logger.removeHandler(handler)
