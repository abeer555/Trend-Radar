"""tools/personal/research_snapshot.py helpers: the entry session of an off-cycle snapshot is the first regular open AFTER its creation (never backdated),
and the protected-journal fingerprint detects any change to a registered journal (the run fails if one changes)."""
from __future__ import annotations

import datetime as dt
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

from app.forecast import tradingcal as TC

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools/personal"))
import research_snapshot as RS   # noqa: E402

IST = ZoneInfo("Asia/Kolkata")
CAL = TC.from_rows([{"date": "2026-11-24"}, {"date": "2026-12-25"}])


def test_entry_is_the_first_open_after_creation():
    assert RS.entry_after(dt.datetime(2026, 12, 2, 2, 0, tzinfo=IST), CAL) == dt.date(2026, 12, 2)        # before Wednesday's open
    assert RS.entry_after(dt.datetime(2026, 12, 2, 9, 15, tzinfo=IST), CAL) == dt.date(2026, 12, 3)       # at the open: too late for it
    assert RS.entry_after(dt.datetime(2026, 12, 4, 20, 0, tzinfo=IST), CAL) == dt.date(2026, 12, 7)       # Friday evening -> Monday
    assert RS.entry_after(dt.datetime(2026, 11, 23, 16, 0, tzinfo=IST), CAL) == dt.date(2026, 11, 25)     # the 24 Nov holiday is skipped


def test_the_fingerprint_detects_a_change_in_any_registered_journal(tmp_path):
    for d in RS.PROTECTED:
        (tmp_path / d).mkdir()
        (tmp_path / d / "predictions.ndjson").write_text("{}\n")
    a = RS.journal_fingerprint(tmp_path)
    assert a == RS.journal_fingerprint(tmp_path)
    (tmp_path / "stack-fwd" / "predictions.ndjson").write_text("{}\n{}\n")
    b = RS.journal_fingerprint(tmp_path)
    assert a != b and a["stack-fwd"] != b["stack-fwd"] and a["shadow"] == b["shadow"]
    (tmp_path / "stack-fwd" / "work").mkdir()
    (tmp_path / "stack-fwd" / "work" / "scratch.bin").write_text("x")                                    # the registered tool's own work folder is not a record
    assert RS.journal_fingerprint(tmp_path) == b
