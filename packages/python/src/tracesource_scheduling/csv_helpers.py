from __future__ import annotations

import csv
import io
from pathlib import Path
from typing import Any, Iterable, Mapping


def records_to_csv(records: Iterable[Mapping[str, Any]]) -> str:
    """Serializes an iterable of dicts (e.g. staff, shifts, or absences) into RFC-4180 CSV."""
    rows = list(records)
    if not rows:
        return ""
    headers: list[str] = []
    seen: set[str] = set()
    for row in rows:
        for key in row.keys():
            if key not in seen:
                seen.add(key)
                headers.append(str(key))

    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=headers, extrasaction="ignore", lineterminator="\n")
    writer.writeheader()
    for row in rows:
        formatted = {}
        for h in headers:
            val = row.get(h)
            if isinstance(val, (list, tuple, set)):
                formatted[h] = ";".join(str(v) for v in val)
            elif isinstance(val, bool):
                formatted[h] = "true" if val else "false"
            elif val is None:
                formatted[h] = ""
            else:
                formatted[h] = str(val)
        writer.writerow(formatted)
    return buf.getvalue()


def load_csv_file(path: str | Path) -> str:
    """Reads a UTF-8 CSV file from disk for dataset validation or sandbox import."""
    return Path(path).read_text(encoding="utf-8")


def dataframe_to_csv(frame: Any) -> str:
    """Converts a Pandas or Polars DataFrame (duck-typed, zero hard dependency) into CSV."""
    if hasattr(frame, "to_csv"):
        try:
            return frame.to_csv(index=False)
        except TypeError:
            return frame.to_csv()
    if hasattr(frame, "write_csv"):
        return frame.write_csv()
    raise TypeError("Expected a DataFrame supporting to_csv() or write_csv().")
