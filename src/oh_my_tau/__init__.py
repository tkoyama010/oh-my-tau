"""Batteries-included distribution of Tau, the readable coding agent, for Pythonistas."""

from __future__ import annotations

from importlib.metadata import PackageNotFoundError, version

__all__ = ["__version__"]

try:
    __version__ = version("oh-my-tau")
except PackageNotFoundError:  # running from a source tree
    __version__ = "0.0.0+unknown"
