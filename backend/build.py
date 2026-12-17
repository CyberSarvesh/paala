"""Stage the Lambda code into backend/.build/ so `sam build` can package it.

The Lambdas need code from three owners: backend/paala_api, planner/, science/frost.py, plus
config/assumptions.yaml (planner.config reads it from ../config next to planner/) and the live
village's fields. SAM can only package one folder per function, so this copies them into one.
Pure Python, so it runs the same on Windows, macOS and Linux.

Run from the repo root:  .venv/Scripts/python backend/build.py
"""
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
DEFAULT_OUT = BACKEND / ".build"
REQUIREMENTS = "PyYAML==6.0.2\nnumpy==2.2.6\n"   # boto3 and botocore come with the Lambda runtime
_SKIP = shutil.ignore_patterns("__pycache__", "*.pyc", ".gitkeep")


def stage(out=DEFAULT_OUT):
    out = Path(out)
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    shutil.copytree(BACKEND / "paala_api", out / "paala_api", ignore=_SKIP)
    shutil.copytree(ROOT / "planner", out / "planner", ignore=_SKIP)
    (out / "science").mkdir()
    shutil.copy2(ROOT / "science" / "__init__.py", out / "science" / "__init__.py")
    shutil.copy2(ROOT / "science" / "frost.py", out / "science" / "frost.py")
    (out / "config").mkdir()
    shutil.copy2(ROOT / "config" / "assumptions.yaml", out / "config" / "assumptions.yaml")
    (out / "paala_api" / "village_data").mkdir()
    shutil.copy2(ROOT / "data" / "village" / "fields.geojson",
                 out / "paala_api" / "village_data" / "kotputli.geojson")
    (out / "requirements.txt").write_text(REQUIREMENTS, encoding="utf-8")
    return out


if __name__ == "__main__":
    print(f"staged Lambda code in {stage(Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_OUT)}")
