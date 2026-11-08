"""Tests read the fictional examples/data, never the teacher's data/.

Imported by every test module before the scripts: lessons.DATA is fixed at import, and
scripts run as subprocesses inherit the variable.
"""
import os
from pathlib import Path

EXAMPLES = Path(__file__).resolve().parent.parent / "examples" / "data"
os.environ["ATA_DATA"] = str(EXAMPLES)
