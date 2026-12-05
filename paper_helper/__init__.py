"""Web editions, public sources and companion sites for academic papers written in Typst."""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("paper-helper")
except PackageNotFoundError:  # a checkout that was never installed
    __version__ = "unknown"
