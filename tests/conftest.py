from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[1]
NATIVE_RELEASE = ROOT / "target" / "release"
if str(NATIVE_RELEASE) not in sys.path:
    sys.path.insert(0, str(NATIVE_RELEASE))
