"""A1R_20261208 (historically reconstructed A1 features): invariance requirements of the scientific rehabilitation directive, at the feature level.
Panel-level checks (post-cutoff truncation on real data, reproduction of the frozen A1 families) are a1r_features.py / a1r_invariance.py receipts."""
from __future__ import annotations

import datetime as dt
import gzip
import json
import random
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/personal"))
import a1r_features as AR  # noqa: E402

IST = ZoneInfo("Asia/Kolkata")
PROMO = {"Promoters", "Promoter Group"}


def put(d: Path, sym: str, recs, wrap=False):
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{sym}.json.gz").write_bytes(gzip.compress(json.dumps({"data": recs} if wrap else recs).encode()))


def ann(t: str, desc: str, f: str = "") -> dict:
    return {"an_dt": t, "desc": desc, "attchmntFile": f, "attchmntText": desc}


def test_records_are_gathered_over_every_symbol_and_store_once_each_and_order_free(tmp_path):
    a, b = tmp_path / "orig", tmp_path / "departed"
    r1, r2, r3 = ann("01-Feb-2020 10:00:00", "Outcome of Board Meeting", "x1"), ann("02-Feb-2020 11:00:00", "Credit Rating"), ann("03-Feb-2020 12:00:00", "Resignation")
    put(a, "NEWNAME", [r1, r2])
    put(b, "OLDNAME", [r2, r3])                                       # the same record listed under the old symbol in the other store
    got = AR.alias_records((a, b), ["OLDNAME", "NEWNAME"], AR.ann_key)
    assert len(got) == 3
    put(a, "NEWNAME", [r2, r1])                                       # reordered source rows
    put(b, "OLDNAME", [r3, r2])
    assert AR.alias_records((b, a), ["NEWNAME", "OLDNAME"], AR.ann_key) == got


def test_removing_another_issuers_file_changes_nothing_for_this_issuer(tmp_path):
    a = tmp_path / "orig"
    put(a, "AAA", [ann("01-Feb-2020 10:00:00", "x")])
    put(a, "BBB", [ann("01-Feb-2020 10:00:00", "y")])
    before = AR.alias_records((a,), ["AAA"], AR.ann_key)
    (a / "BBB.json.gz").unlink()
    assert AR.alias_records((a,), ["AAA"], AR.ann_key) == before


def test_insider_window_before_source_coverage_is_missing_not_zero():
    co = dt.datetime(2019, 3, 1, 15, 30, tzinfo=IST)
    out = AR.insider_features([], co, co - dt.timedelta(days=90), dt.datetime(2018, 9, 1, tzinfo=IST), PROMO)
    assert all(np.isnan(v) for v in out)                                                     # unknown
    co = dt.datetime(2020, 3, 1, 15, 30, tzinfo=IST)
    out = AR.insider_features([], co, co - dt.timedelta(days=90), co - dt.timedelta(days=180), PROMO)
    assert out == [0, 0, 0, 0]                                                                # covered, and genuinely no event


def test_insider_features_ignore_events_after_the_cutoff():
    co = dt.datetime(2020, 3, 2, 15, 30, tzinfo=IST)
    c63, c126 = co - dt.timedelta(days=90), co - dt.timedelta(days=180)
    ev = [(co - dt.timedelta(days=10), "Promoters", "Market Sale", "", -1.5), (co - dt.timedelta(days=20), "Promoters", "Pledge Creation", "", 0.0)]
    base = AR.insider_features(ev, co, c63, c126, PROMO)
    later = ev + [(co + dt.timedelta(minutes=1), "Promoters", "Market Sale", "", -9.0), (co + dt.timedelta(days=3), "Promoters", "Pledge Creation", "", 0.0)]
    assert AR.insider_features(later, co, c63, c126, PROMO) == base == [1.5, 1, 0, -1]


def test_announcement_events_never_assign_a_post_cutoff_record_to_an_earlier_session():
    dates = ("2020-02-03", "2020-02-04", "2020-02-05", "2020-02-06")
    recs = {0: [ann("03-Feb-2020 10:00:00", "Board Meeting Intimation")]}
    e0 = AR.ann_events(recs, dates)
    recs[0].append(ann("05-Feb-2020 16:30:00", "Resignation"))                  # after the 05-Feb close: assigned to the next session
    e1 = AR.ann_events(recs, dates)
    assert [e for e in e1 if e[1] <= 2] == [e for e in e0 if e[1] <= 2] and max(e[1] for e in e1) == 3


def test_announcement_events_are_independent_of_source_row_order():
    dates = tuple(f"2020-02-{d:02d}" for d in range(3, 15) if dt.date(2020, 2, d).weekday() < 5)
    rs = [ann(f"{d:02d}-Feb-2020 1{d % 5}:00:00", f"item {d}") for d in range(3, 14)]
    a = AR.ann_events({0: list(rs)}, dates)
    random.Random(1).shuffle(rs)
    assert AR.ann_events({0: rs}, dates) == a


def test_a_symbol_used_by_two_issuers_is_never_re_keyed():
    info = [{"symbols": ["OLD", "NEW"]}, {"symbols": ["REUSED"]}, {"symbols": ["REUSED", "OTHER"]}]
    m = AR.alias_map(info)
    assert m["OLD"] == 0 and m["NEW"] == 0 and "REUSED" not in m and m["OTHER"] == 2


def test_the_reconstruction_never_reads_todays_store_membership():
    """today's store decides only the ORIGINAL A1 definition (recomputed for the reproduction check); the reconstructed row never consults it."""
    src = (ROOT / "tools/personal/a1r_features.py").read_text()
    body = src[src.index("        # reconstructed"):src.index("        X1.append(")]
    assert "store_syms" not in body and "store_present" not in body
