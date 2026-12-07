"""Parse an exchange corporate-action ex-date. The NSE PR Bc files switched EX_DT from dd/mm/yyyy to ISO yyyy-mm-dd from the 13 Oct 2025 file on
(279 files, 79,615 rows by 2 Dec 2026); every parser that accepted only dd/mm/yyyy silently saw no corporate action after that date (independent
data-integrity review, 2 Dec 2026). Returns the ISO date string, or raises ValueError for anything else (callers skip such rows as before)."""
from __future__ import annotations

import datetime as dt

FORMATS = ("%d/%m/%Y", "%Y-%m-%d", "%d-%b-%Y", "%d-%m-%Y")      # numeric dd-mm-yyyy: 46 old Bc rows (data re-review, 7 Dec 2026)


def parse_ex_date(value) -> str:
    s = str(value).strip()
    for f in FORMATS:
        try:
            return dt.datetime.strptime(s, f).date().isoformat()
        except ValueError:
            continue
    raise ValueError(f"unrecognised ex-date {s!r}")
