"""Progress lines and saved reports of the GEO RĪGA 3D import."""

import json
from datetime import UTC, datetime

from ..cache import write_atomic
from . import models_3d as g


def log(**fields):
    print(json.dumps(fields, ensure_ascii=False, default=str), flush=True)


def now():
    return datetime.now(UTC).replace(microsecond=0).isoformat()


def human(size):
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size:.1f} {unit}" if unit != "B" else f"{size} B"
        size /= 1024
    return str(size)


def report_path(dataset):
    return g.STORE / f"{dataset}.report.json"


def save_report(report):
    write_atomic(
        report_path(report["dataset"]),
        json.dumps(report, ensure_ascii=False, indent=1, allow_nan=False),
    )
