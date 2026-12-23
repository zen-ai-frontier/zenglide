"""A small local list of crashes, so a problem can be found later. Never what was said, typed or shown."""
from pathlib import Path
import time
import traceback

FILE = Path.home()/".zenglide"/"errors.txt"


def note(exc):
    try:
        FILE.parent.mkdir(exist_ok=True)
        if FILE.exists() and FILE.stat().st_size>60_000:
            FILE.unlink()
        where = " < ".join(f"{Path(f.filename).name}:{f.lineno} {f.name}" for f in reversed(traceback.extract_tb(exc.__traceback__)[-6:]))
        with FILE.open("a",encoding="utf-8") as out:
            out.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')}  {type(exc).__name__}  {where}\n")
    except OSError:
        pass
