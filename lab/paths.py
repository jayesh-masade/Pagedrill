import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP_SOURCE = ROOT / "app"          # pristine service code; never edited during an incident
WORKSPACE = ROOT / "workspace"     # the copy you patch
SCENARIOS = ROOT / "scenarios"
DATA = ROOT / "data"
STATE_DIR = ROOT / ".lab"
STATE_FILE = STATE_DIR / "state.json"
APP_ENV_FILE = STATE_DIR / "app.env"
BASE_SNAPSHOT = STATE_DIR / "base"  # workspace as it was when the incident started
SHIP_LOG = STATE_DIR / "last_ship.log"
REPORTS = Path(os.environ.get("LAB_REPORTS_DIR", ROOT / "reports"))
