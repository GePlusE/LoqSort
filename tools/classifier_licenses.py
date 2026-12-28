"""Check pinned classifier wheels and include their license notices in the app."""

from importlib.metadata import distribution
from pathlib import Path
import shutil
import sys

REQUIREMENTS = Path(__file__).resolve().parents[1] / "engine/requirements-dev.txt"


def main():
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    pins = REQUIREMENTS.read_text().split("# Offline CPU classifier", 1)[1].splitlines()[1:]
    for line in pins:
        if not line or line.startswith("#"):
            continue
        name, version = line.split("==", 1)
        dist = distribution(name)
        if dist.version != version:
            raise SystemExit(f"Expected {name}=={version}, found {dist.version}")
        files = [
            f
            for f in (dist.files or [])
            if ".dist-info/" in str(f)
            and (
                "/licenses/" in str(f)
                or f.name.upper().startswith(("LICENSE", "COPYING", "NOTICE"))
            )
        ]
        if not files:
            raise SystemExit(f"Missing license notices for {name}")
        if out is not None:
            for f in files:
                relative = str(f).split(".dist-info/", 1)[1]
                target = out / name / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(dist.locate_file(f), target)


if __name__ == "__main__":
    main()
