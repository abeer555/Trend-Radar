"""private_backup._relink (8 Dec 2026): a symlink copied from the live store keeps its absolute target, so the backup pointed back into the LIVE store
(history-max -> history-generations/<gen>); links are rewritten to relative links to the backup's own copy, and a link leaving the store is refused."""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/personal"))
import private_backup as PB  # noqa: E402


def test_an_absolute_link_into_the_store_points_into_the_backup_after_relink(tmp_path, monkeypatch):
    src, out = tmp_path / "private-data", tmp_path / "backup"
    (out / "research/history-generations/g1").mkdir(parents=True)
    (out / "research/history-generations/g1/A.csv.gz").write_bytes(b"copy")
    (src / "research").mkdir(parents=True)
    (out / "research/history-max").symlink_to(src / "research/history-generations/g1")      # as `cp -R` leaves it: absolute, into the live store
    monkeypatch.setattr(PB, "SRC", src)
    links = PB._relink(out)
    assert os.readlink(out / "research/history-max") == "history-generations/g1" and links == {"research/history-max": "history-generations/g1"}
    assert (out / "research/history-max/A.csv.gz").read_bytes() == b"copy"


def test_a_link_leaving_the_store_is_refused(tmp_path, monkeypatch):
    src, out = tmp_path / "private-data", tmp_path / "backup"
    out.mkdir()
    src.mkdir()
    (out / "escape").symlink_to("/etc")
    monkeypatch.setattr(PB, "SRC", src)
    with pytest.raises(SystemExit, match="outside the private store"):
        PB._relink(out)
