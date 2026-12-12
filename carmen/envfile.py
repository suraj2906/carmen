"""Load a .env file into os.environ (real environment variables win). Used by the API and the voice worker
so both read the same settings, including CARMEN_DB, when started from the same folder."""
from __future__ import annotations

import os


def load_dotenv_file() -> None:
    path = os.environ.get("CARMEN_ENV_FILE", ".env")
    try:
        from dotenv import load_dotenv
        load_dotenv(path, override=False)
        return
    except ImportError:
        pass
    if os.path.exists(path):
        for line in open(path, encoding="utf-8-sig"):
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, _, v = line.partition("=")
                os.environ.setdefault(k.strip(), v.strip().strip("\"'"))
