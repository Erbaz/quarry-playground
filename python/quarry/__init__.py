"""Quarry worker package.

Workers are invoked as ``python -m quarry.cli <subcommand>`` with
``PYTHONPATH=<repo>/python``. Nothing in this package is imported by the
Bash layer directly; all cross-language communication happens through
environment variables, files, receipts and SQLite.
"""

__version__ = "0.4.1-dev"
DEFAULT_ENCODING = "utf-8"
