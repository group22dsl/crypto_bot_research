import fcntl
import shutil
import sqlite3
import sys
from pathlib import Path

from core import ROOT


def copy_state(source, target):
    if not (source / "lab.sqlite").is_file():
        raise ValueError("No experiment database")
    with (source / "worker.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        target.mkdir(parents=True, exist_ok=False)
        src = sqlite3.connect(source / "lab.sqlite")
        dest = sqlite3.connect(target / "lab.sqlite")
        src.backup(dest)
        if dest.execute("pragma integrity_check").fetchone()[0] != "ok":
            raise ValueError("Corrupt backup")
        src.close()
        dest.close()
        for p in source.glob("nfix8*.json"):
            shutil.copy2(p, target / p.name)
        shutil.copy2(
            source / "settings.json"
            if (source / "settings.json").exists()
            else "settings.json",
            target / "settings.json",
        )


if __name__ == "__main__":
    if sys.argv[1] == "backup":
        copy_state(ROOT, Path(sys.argv[2]))
    elif sys.argv[1] == "restore":
        copy_state(Path(sys.argv[2]), ROOT)
    else:
        raise ValueError("backup or restore")
