"""Root pytest configuration wiring repository paths cleanly."""

from pathlib import Path
import sys

ROOT_DIR = Path(__file__).resolve().parent.parent
API_SERVICE_DIR = ROOT_DIR / "api-service"

for path_str in (str(ROOT_DIR), str(API_SERVICE_DIR)):
    if path_str not in sys.path:
        sys.path.insert(0, path_str)
