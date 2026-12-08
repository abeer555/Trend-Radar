"""Model-input qualification gate and the independent as-of breadth reference (breadth incident, 8 Dec 2026).

Synthetic matrices only (no private store is read). Each required mutation of the directive must be caught by a named HARD check; genuine values outside
the training support, a legitimate zero breadth and stale optional sources must qualify with a WARNING and must never be altered."""
from __future__ import annotations

import pickle
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "tools/personal"))

import agg_all_signals_a1 as A  # noqa: E402
import breadth_reference as BR  # noqa: E402
import model_input_gate as G  # noqa: E402
from app.forecast import pitroster as PR  # noqa: E402

FAM = {"PRICE": ["mom21", "log_traded_value", "vol63"], "VOL": ["vol_ewma20"], "EARNINGS": ["e_margin"], "CONTEXT": ["bench_mom63", "bench_vol21", "asof_breadth"]}
NAMES = [f for v in FAM.values() for f in v]
LIVE = "2026-12-04"
N_ORIG, N_ROWS = 20, 30


def build(seed=0):
    rng = np.random.default_rng(seed)
    origins = [str(d.date()) for d in pd.date_range("2026-07-17", periods=N_ORIG, freq="7D")] + [LIVE]
    rows, X = [], []
    for k, o in enumerate(origins):
        br = 0.3 + 0.02 * k if o != LIVE else 0.5
        for a in range(N_ROWS):
            rows.append((o, 100 + k, a))
            X.append([rng.normal(0, 0.08), rng.normal(20, 1.2), abs(rng.normal(0.02, 0.005)), abs(rng.normal(0.09, 0.02)),
                      rng.uniform(-0.2, 0.3) if rng.random() > 0.3 else np.nan, 0.02, 0.009, br])
    meta = pd.DataFrame(rows, columns=["origin", "i", "a"])
    X = np.array(X, float)
    Z, _ = A.design(X, meta, FAM, NAMES, list(FAM))
    hist = (meta["origin"] != LIVE).to_numpy()
    y = rng.normal(0, 5, len(meta))
    from sklearn.ensemble import HistGradientBoostingRegressor
    mdl = {"ridge": A.ridge(Z[hist], y[hist], 1.0), "gbt": HistGradientBoostingRegressor(max_iter=20, min_samples_leaf=20, random_state=0).fit(Z[hist], y[hist])}
    blob = pickle.dumps(mdl)
    import hashlib
    h = hashlib.sha256(blob).hexdigest()
    frozen = {"X": X.copy(), "names": list(NAMES), "keys": meta[["origin", "a"]].reset_index().rename(columns={"index": "row"})[["origin", "a", "row"]],
              "map": None, "families": {g: FAM[g] for g in FAM}}
    frozen["keys"] = frozen["keys"][frozen["keys"]["origin"] != LIVE]
    return X, meta, Z, mdl, blob, h, frozen


def sources(**over):
    s = {"bench_last_finite": LIVE, "panel_last_session": LIVE, "exchange_file": {"newest": LIVE, "required": True, "max_age_days": 0},
         "announcements": {"newest": LIVE, "required": True, "max_age_days": 4}, "orders_events": {"newest": "2026-11-02", "required": False, "max_age_days": 30}}
    s.update(over)
    return s


def run(X=None, meta=None, Z=None, mdl=None, blob=None, h=None, names=None, families=None, ref=None, members=N_ROWS, src=None, frozen="default", recompute_design=True):
    X0, meta0, Z0, mdl0, blob0, h0, fr0 = build()
    X = X0 if X is None else X
    meta = meta0 if meta is None else meta
    names = NAMES if names is None else names
    families = FAM if families is None else families
    if Z is None:
        Z = A.design(X, meta, FAM, list(NAMES), list(FAM))[0] if recompute_design else Z0
    return G.qualify(study="T", X=X, names=names, meta=meta, families=families, live_origin=LIVE, live_i=100 + N_ORIG, expected_members=members,
                     expected_names=NAMES, expected_families=FAM, breadth_reference=ref or {"value": 0.5, "status": "OK"}, Z=Z, model=mdl or mdl0,
                     model_blob=blob or blob0, model_sha256=h or h0, frozen=fr0 if frozen == "default" else frozen, sources=src or sources())


def hard(r):
    return {x["check"] for x in r["hard_failures"]}


def live_mask(meta):
    return (meta["origin"] == LIVE).to_numpy()


def test_clean_build_qualifies_and_binds_hashes():
    r = run()
    assert r["status"] == "QUALIFIED", r["hard_failures"]
    assert r["live_feature_sha256"] and r["live_design_sha256"] and r["receipt_sha256"]
    assert any(w["check"] == "SOURCE_STALE" and w["source"] == "orders_events" for w in r["warnings"])          # optional stale source: warning only


def test_M01_missing_breadth_that_design_turns_into_zero():
    X, meta, *_ = build()
    X[live_mask(meta), NAMES.index("asof_breadth")] = np.nan
    r = run(X=X, meta=meta)
    assert {"CONTEXT_MISSING", "DESIGN_CONTEXT_SUBSTITUTION"} <= hard(r)


def test_M02_stale_breadth_reused_from_an_earlier_origin():
    X, meta, *_ = build()
    X[live_mask(meta), NAMES.index("asof_breadth")] = 0.68                                   # the last frozen origin's value
    assert "BREADTH_MISMATCH" in hard(run(X=X, meta=meta))


def test_M03_breadth_from_the_wrong_roster():
    assert "BREADTH_MISMATCH" in hard(run(ref={"value": 0.47, "status": "OK"}))


def test_breadth_reference_unavailable_is_hard():
    assert "BREADTH_REFERENCE_UNAVAILABLE" in hard(run(ref={"value": None, "status": "UNKNOWN_NO_SUPPORT"}))


def test_M04_wrong_feature_column_order():
    assert "FEATURE_SCHEMA" in hard(run(names=[NAMES[1], NAMES[0]] + NAMES[2:]))
    X, meta, *_ = build()
    a, b = NAMES.index("mom21"), NAMES.index("log_traded_value")
    X[:, [a, b]] = X[:, [b, a]]                                                               # values in the wrong columns, names unchanged
    assert {"DOMAIN", "UNIT_SCALE"} & hard(run(X=X, meta=meta)) and "HISTORICAL_PARITY" in hard(run(X=X, meta=meta))


def test_family_schema():
    fam = {k: v for k, v in FAM.items() if k != "EARNINGS"}
    assert "FAMILY_SCHEMA" in hard(run(families=fam))


def test_M05_future_data_inserted_into_historical_features():
    X, meta, *_ = build()
    k = np.where((meta["origin"] == meta["origin"].iloc[0]).to_numpy())[0][0]
    X[k, NAMES.index("mom21")] += 0.05
    assert "HISTORICAL_PARITY" in hard(run(X=X, meta=meta))


def test_M05b_rows_after_the_live_origin():
    X, meta, *_ = build()
    meta = meta.copy()
    meta.loc[meta.index[:3], "origin"] = "2026-12-11"
    assert "FUTURE_ORIGIN" in hard(run(X=X, meta=meta, frozen=None))


def test_M06_incorrect_scaling_of_context():
    X, meta, *_ = build()
    X[live_mask(meta), NAMES.index("asof_breadth")] = 50.0
    assert "DOMAIN" in hard(run(X=X, meta=meta, ref={"value": 50.0, "status": "OK"}))
    X, meta, *_ = build()
    X[live_mask(meta), NAMES.index("bench_vol21")] *= 100
    assert "DOMAIN" in hard(run(X=X, meta=meta))


def test_M07_corrupted_financial_units():
    X, meta, *_ = build()
    X[live_mask(meta), NAMES.index("log_traded_value")] -= np.log(1e5)                       # rupees read as lakhs
    assert "DOMAIN" in hard(run(X=X, meta=meta))
    X, meta, *_ = build()
    X[live_mask(meta), NAMES.index("mom21")] *= 100                                          # percent read as a fraction
    assert {"UNIT_SCALE", "DOMAIN"} & hard(run(X=X, meta=meta))


def test_M08_invalid_model_artifact():
    *_, mdl, blob, h, _ = build()
    assert "MODEL_ARTIFACT" in hard(run(blob=blob[:-4] + b"zzzz"))
    import copy
    m2 = copy.deepcopy(mdl)
    m2["gbt"].n_features_in_ -= 1
    assert "MODEL_INPUT_DIMENSION" in hard(run(mdl=m2))


def test_M09_stale_benchmark_index():
    assert "BENCHMARK_STALE" in hard(run(src=sources(bench_last_finite="2026-12-03")))


def test_M10_partial_feature_generation():
    X, meta, *_ = build()
    assert "LIVE_POPULATION" in hard(run(members=N_ROWS + 10))
    X[np.where(live_mask(meta))[0][:5], NAMES.index("vol63")] = np.nan
    assert "REQUIRED_FEATURE_MISSING" in hard(run(X=X, meta=meta))


def test_a_few_new_listings_without_long_history_are_a_listed_warning():
    X, meta, *_ = build()
    k = np.where(live_mask(meta))[0][0]
    X[k, NAMES.index("vol63")] = np.nan                                                      # 1 of 30 rows (3%): below the partial-generation share
    r = run(X=X, meta=meta)
    assert r["status"] == "QUALIFIED", r["hard_failures"]
    w = [x for x in r["warnings"] if x["check"] == "ROWS_OUTSIDE_TRAINING_SUPPORT"]
    assert w and w[0]["rows"] == 1 and w[0]["detail"] == {str(int(meta["a"].iloc[k])): ["vol63"]}


def test_M11_invalid_missingness_substitution_in_the_design():
    X, meta, Z, *_ = build()
    Z = Z.copy()
    Z[live_mask(meta), -1] = 0.0
    assert "DESIGN_CONTEXT_SUBSTITUTION" in hard(run(Z=Z))


def test_context_not_shared_across_live_rows():
    X, meta, *_ = build()
    k = np.where(live_mask(meta))[0][0]
    X[k, NAMES.index("bench_mom63")] = 0.5
    assert "CONTEXT_NOT_SHARED" in hard(run(X=X, meta=meta))


def test_genuine_value_outside_training_support_is_a_warning_and_never_clipped():
    X, meta, *_ = build()
    X[live_mask(meta), NAMES.index("asof_breadth")] = 0.99
    r = run(X=X, meta=meta, ref={"value": 0.99, "status": "OK"})
    assert r["status"] == "QUALIFIED"
    assert any(w["check"] == "CONTEXT_OUTSIDE_TRAINING_SUPPORT" and w["value"] == 0.99 for w in r["warnings"])
    assert (X[live_mask(meta), NAMES.index("asof_breadth")] == 0.99).all()


def test_legitimate_zero_breadth_is_not_missing():
    X, meta, *_ = build()
    X[live_mask(meta), NAMES.index("asof_breadth")] = 0.0
    r = run(X=X, meta=meta, ref={"value": 0.0, "status": "OK"})
    assert r["status"] == "QUALIFIED", r["hard_failures"]


def test_sources_required_stale_is_hard_optional_is_warning_future_is_hard():
    assert "SOURCE_STALE" in hard(run(src=sources(announcements={"newest": "2026-11-01", "required": True, "max_age_days": 4})))
    assert "SOURCE_STALE" in hard(run(src=sources(announcements={"newest": None, "required": True, "max_age_days": 4})))
    assert "SOURCE_FUTURE_DATED" in hard(run(src=sources(announcements={"newest": "2099-01-01", "required": True, "max_age_days": 4})))


# ---- independent breadth reference -------------------------------------------------------------------------------------------------------------
def panel(seed=1, n=40, d=320):
    rng = np.random.default_rng(seed)
    V = np.exp(rng.normal(15, 1.5, (n, d)))
    V[rng.random((n, d)) < 0.05] = np.nan
    V[:5, :200] = np.nan                                           # late listings
    C = np.cumprod(1 + rng.normal(0, 0.02, (n, d)), axis=1) * 100
    C[np.isnan(V)] = np.nan
    return V, C


@pytest.mark.parametrize("seed", range(6))
def test_reference_equals_production_on_random_panels(seed):
    V, C = panel(seed)
    for s in (130, 200, 250, 319):
        mom = C / np.roll(C, 63, axis=1) - 1
        mom[:, :63] = np.nan
        prod = PR.peer_breadth(mom, PR.roster_at(V, s, liquid_top=25, min_observed=120))
        ref = BR.breadth(V, C, s, top=25)
        assert (prod is None and ref["value"] is None) or abs(prod - ref["value"]) < 1e-15


def test_reference_is_causal_and_identity_order_free():
    V, C = panel(3)
    s = 250
    base = BR.breadth(V, C, s, top=25)["value"]
    V2, C2 = V.copy(), C.copy()
    V2[:, s + 1:] *= 1000
    C2[:, s + 1:] = 1.0
    assert BR.breadth(V2, C2, s, top=25)["value"] == base                                    # future columns cannot change the value
    perm = np.random.default_rng(0).permutation(V.shape[0])
    assert BR.breadth(V[perm], C[perm], s, top=25)["value"] == base                           # identity renumbering


def test_reference_zero_one_unknown_and_nan_momentum():
    V, C = panel(4)
    s = 250
    Cd = C.copy()
    Cd[:, s] = Cd[:, s - 63] * 0.9
    assert BR.breadth(V, Cd, s, top=25)["value"] == 0.0
    Cu = C.copy()
    Cu[:, s] = Cu[:, s - 63] * 1.1
    assert BR.breadth(V, Cu, s, top=25)["value"] == 1.0
    Cn = C.copy()
    Cn[:, s] = np.nan
    r = BR.breadth(V, Cn, s, top=25)
    assert r["value"] is None and r["status"] == "UNKNOWN_NO_SUPPORT"
    Vn = np.full_like(V, np.nan)
    assert BR.breadth(Vn, C, s, top=25)["value"] is None                                     # empty roster
    Cp = C.copy()
    mem = BR.roster(V, s, top=25)
    Cp[mem[:3], s] = np.nan                                                                  # members without momentum leave the denominator
    r = BR.breadth(V, Cp, s, top=25)
    assert r["finite_momentum"] == len(mem) - 3


def test_reference_min_observed_and_min_present():
    V, C = panel(5)
    s = 250
    assert all(np.isfinite(V[a, : s + 1]).sum() >= 120 for a in BR.roster(V, s, top=40))
    V2 = V.copy()
    V2[7, s - 60: s] = np.nan
    V2[7, s - 60: s - 21] = 1e12                                                             # 39 present values: below the 40 needed for a median
    assert 7 not in BR.roster(V2, s, top=40)


# ---- the live-breadth wrapper of the amended emits (Reviewer A, 8 Dec 2026) --------------------------------------------------------------------
def test_set_live_breadth_touches_only_live_rows_and_never_substitutes(tmp_path):
    import stack_live_inputs as SL
    X, meta, *_ = build()
    X[live_mask(meta), NAMES.index("asof_breadth")] = np.nan
    np.savez_compressed(tmp_path / "features.npz", X=X, names=np.array(NAMES))
    meta.to_csv(tmp_path / "rows.csv.gz", index=False)
    before = np.load(tmp_path / "features.npz")["X"].copy()
    assert SL.set_live_breadth(tmp_path, LIVE, 0.4321) == N_ROWS
    after = np.load(tmp_path / "features.npz")["X"]
    lm = live_mask(meta)
    assert np.array_equal(after[~lm], before[~lm], equal_nan=True)                                           # frozen rows byte-identical
    assert (after[lm, NAMES.index("asof_breadth")] == 0.4321).all()
    assert np.array_equal(np.delete(after[lm], NAMES.index("asof_breadth"), 1), np.delete(before[lm], NAMES.index("asof_breadth"), 1), equal_nan=True)
    assert SL.set_live_breadth(tmp_path, LIVE, None) == N_ROWS
    assert np.isnan(np.load(tmp_path / "features.npz")["X"][lm, NAMES.index("asof_breadth")]).all()   # unknown stays missing
    assert SL.set_live_breadth(tmp_path, "2030-01-04", 0.5) == 0                                       # an origin absent from the build writes nothing
    assert np.isnan(np.load(tmp_path / "features.npz")["X"][lm, NAMES.index("asof_breadth")]).all()


def test_live_breadth_wrapper_equals_the_independent_reference_with_unmapped_identities():
    import types
    import stack_live_inputs as SL
    V, C = panel(7, n=40)
    row_of = np.arange(40)
    row_of[[3, 17, 29]] = -1                                                                   # identities without a panel row
    rows = np.where(row_of >= 0)[0]
    close_rows = C[rows]                                                                       # the panel holds only mapped identities
    row_of2 = np.full(40, -1)
    row_of2[rows] = np.arange(len(rows))
    mom = close_rows / np.roll(close_rows, 63, axis=1) - 1
    mom[:, :63] = np.nan
    c = {"V": V, "row_of": row_of2, "info": [{"symbols": [f"S{a}"]} for a in range(40)],
         "bp": types.SimpleNamespace(dates=tuple(str(k) for k in range(V.shape[1])), close=close_rows), "bf": {"X": {"mom63": mom}}}
    for s in (150, 250, 319):
        got = SL.live_breadth(c, s)["value"]
        ref = BR.breadth(V, BR.identity_close(close_rows, row_of2), s)["value"]
        assert (got is None and ref is None) or abs(got - ref) < 1e-15
