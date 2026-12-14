"""Core package for web_scrap.

Shared building blocks used by every spider: logging, HTTP requests,
parsing, URL scheduling and storage.
"""
import os

# Absolute path of the project root (parent of this `core/` folder).
# Logs and outputs are anchored here so they land in the same place no matter
# which folder the spider is launched from.
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

__all__ = [
    "PROJECT_ROOT",
    "Logger_manager",
    "parser",
    "request_manager",
    "scheduler",
    "storage",
]
