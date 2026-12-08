"""Cold-start stampede in the legacy view (8 Dec 2026): concurrent first requests (leaderboard, sectors, status) must verify the pinned generation ONCE.
Before the fix each cold request ran the full verification in parallel; the dashboard's status line then stayed 'Checking...' past the browser test's
5 s window under load (intermittent unified-gate failure at 768/1024 px)."""
from __future__ import annotations

import threading
import time
import types

from app.serving import legacy_view as LV


def test_concurrent_cold_requests_verify_the_generation_once(monkeypatch):
    calls = []
    pin = types.SimpleNamespace(scan_run_id="r", manifest_digest="d", pointer_version=1)
    store = types.SimpleNamespace(pin=lambda: pin)

    def slow_verified(store_, pin_, modes, detail):
        calls.append(1)
        time.sleep(0.3)
        return {"rights_mode": "x", "session_date": "2026-12-04"}, [], "2026-12-04T00:00:00Z"
    monkeypatch.setattr(LV, "verified", slow_verified)
    monkeypatch.setattr(LV, "rights_allowed", lambda m: True)
    monkeypatch.setattr(LV, "_store_identity", lambda s: "S")
    LV._cache.clear()
    out = []
    ths = [threading.Thread(target=lambda: out.append(LV._pinned(store))) for _ in range(5)]
    t = time.monotonic()
    [x.start() for x in ths]
    [x.join() for x in ths]
    assert len(calls) == 1 and len(out) == 5 and all(o is out[0] for o in out)
    assert time.monotonic() - t < 1.0
    LV._cache.clear()


def test_rights_are_still_decided_on_every_call_after_single_flight(monkeypatch):
    pin = types.SimpleNamespace(scan_run_id="r", manifest_digest="d", pointer_version=1)
    store = types.SimpleNamespace(pin=lambda: pin)
    monkeypatch.setattr(LV, "verified", lambda *a, **k: ({"rights_mode": "x"}, [], "p"))
    monkeypatch.setattr(LV, "_store_identity", lambda s: "S")
    LV._cache.clear()
    monkeypatch.setattr(LV, "rights_allowed", lambda m: True)
    LV._pinned(store)
    monkeypatch.setattr(LV, "rights_allowed", lambda m: False)
    import pytest
    with pytest.raises(LV.ServingError):
        LV._pinned(store)
    LV._cache.clear()
