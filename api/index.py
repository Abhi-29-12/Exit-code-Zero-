import os
import sys

os.environ.setdefault("PAPERTRAIL_DB", "/tmp/papertrail.db")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import app  # noqa: E402,F401
