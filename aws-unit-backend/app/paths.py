from pathlib import Path
import sys

FROZEN = getattr(sys, "frozen", False)
BASE = Path(sys.executable).parent if FROZEN else Path(__file__).resolve().parents[1]
FRONT = Path(sys._MEIPASS) / "front" if FROZEN else BASE.parent / "aws-unit-front/dist"
RUNTIME = BASE / "runtime" if FROZEN else BASE.parent / "build/runtime"
