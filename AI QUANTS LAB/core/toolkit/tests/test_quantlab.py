"""Tests del toolkit. Las formulas se validan contra simulacion o propiedades,
no contra la memoria de nadie (PSR, MinTRL, SR0 del DSR, PBO)."""
import json
import math
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from quantlab import ledger, metrics, montecarlo, sensitivity, splits, stats, verdict

RNG = np.random.default_rng(0)


# ---------------- metrics ----------------
def test_periods_per_year():
    assert metrics.periods_per_year_for("1d") == 252
    assert metrics.periods_per_year_for("5m") == pytest.approx(78 * 252)
    assert metrics.periods_per_year_for("1h", session_hours=24, days_per_year=365) == 24 * 365


def test_sharpe_and_sortino_manual():
    r = np.array([0.01, -0.005, 0.002, 0.007, -0.01, 0.004])
    sr = r.mean() / r.std(ddof=1) * math.sqrt(252)
    assert metrics.sharpe(r) == pytest.approx(sr)
    dd = math.sqrt(np.mean(np.minimum(r, 0) ** 2))  # denominador de muestra completa
    assert metrics.sortino(r) == pytest.approx(r.mean() / dd * math.sqrt(252))


def test_max_drawdown_and_trade_stats():
    eq = np.array([100, 120, 90, 130, 104])
    mdd = metrics.max_drawdown(eq)
    assert mdd["abs"] == 30 and mdd["pct"] == pytest.approx(0.25)
    t = metrics.trade_stats([100, -50, 200, -50, -50])
    assert t["n_trades"] == 5 and t["win_rate"] == pytest.approx(0.4)
    assert t["profit_factor"] == pytest.approx(300 / 150)
    assert t["max_dd_abs"] == 100 and t["max_consec_losses"] == 2


def test_cagr_and_kelly():
    r = np.full(252, (1.10) ** (1 / 252) - 1)
    assert metrics.cagr(r) == pytest.approx(0.10, rel=1e-9)
    assert metrics.kelly_fraction(0.6, 1.0) == pytest.approx(0.2)


# ---------------- stats ----------------
def test_psr_properties():
    assert stats.psr(0.1, 500, 0, 3, sr_benchmark=0.1) == pytest.approx(0.5)
    assert stats.psr(0.1, 1000) > stats.psr(0.1, 100)
    # colas gruesas y sesgo negativo reducen la confianza
    assert stats.psr(0.1, 500, skew=-1, kurt=8) < stats.psr(0.1, 500)


def test_min_trl_consistent_with_psr():
    sr, sk, ku = 0.08, -0.5, 6.0
    n = stats.min_trl(sr, sk, ku, 0.0, alpha=0.05)
    assert stats.psr(sr, int(math.ceil(n)), sk, ku, 0.0) >= 0.95
    assert stats.psr(sr, int(math.floor(n)) - 1, sk, ku, 0.0) < 0.95


def test_expected_max_sr_matches_simulation():
    K, v = 100, 0.01
    sims = RNG.normal(0, math.sqrt(v), size=(20000, K)).max(axis=1).mean()
    assert stats.expected_max_sr(K, v) == pytest.approx(sims, rel=0.03)


def test_psr_calibration_under_null():
    # Con SR verdadero = 0, PSR(0) debe ser ~uniforme: P(PSR>0.95) ~ 5 %
    hits = 0
    for _ in range(2000):
        r = RNG.normal(0, 0.01, 500)
        hits += stats.psr_from_returns(r) > 0.95
    assert 0.03 < hits / 2000 < 0.07


def test_dsr_penalizes_trials():
    one = stats.dsr(0.1, 1000, 1, 0.002)["dsr"]
    many = stats.dsr(0.1, 1000, 500, 0.002)["dsr"]
    assert many < one


def test_pbo_noise_vs_real_edge():
    T, N = 1600, 20
    noise = RNG.normal(0, 0.01, (T, N))
    pbo_noise = stats.pbo_cscv(noise, n_splits=8)["pbo"]
    assert 0.25 < pbo_noise < 0.85
    edge = noise.copy()
    edge[:, 0] += 0.004  # una config con ventaja real
    assert stats.pbo_cscv(edge, n_splits=8)["pbo"] < 0.1


def test_lo_adjustment_iid_close_to_plain():
    r = RNG.normal(0.0005, 0.01, 3000)
    assert stats.sharpe_lo_adjusted(r, 252) == pytest.approx(metrics.sharpe(r), rel=0.25)


def test_holm():
    out = stats.holm([0.01, 0.04, 0.03], alpha=0.05)
    assert out["reject"] == [True, False, False]


# ---------------- montecarlo ----------------
def test_trade_bootstrap_and_sign_flip():
    p = RNG.normal(20, 100, 300)
    mc = montecarlo.trade_bootstrap(p, 1000, True, ruin_drawdown=1e9)
    assert mc["p_ruin"] == 0.0 and mc["max_dd"]["p95"] >= mc["max_dd"]["p5"]
    perm = montecarlo.trade_bootstrap(p, 500, False)
    assert perm["net"]["p5"] == pytest.approx(p.sum())  # permutar no cambia el neto
    assert montecarlo.sign_flip_test(np.abs(p))["p_value"] < 0.01


def test_permutation_pvalue_no_edge():
    close = 100 * np.exp(np.cumsum(RNG.normal(0, 0.01, 500)))
    res = montecarlo.permutation_pvalue(lambda c: metrics.sharpe(np.diff(np.log(c))), close, n_perm=200)
    assert 0.0 < res["p_value"] <= 1.0


# ---------------- splits ----------------
CFG = {"splits": {"is": {"start": "2010-01-01", "end": "2019-12-31"},
                  "val": {"start": "2020-01-01", "end": "2022-12-31"},
                  "oos": {"start": "2023-01-01", "end": "2024-12-31"}}}


def test_splits_slice_and_guard():
    s = splits.Splits.from_config(CFG)
    df = pd.DataFrame({"x": 1}, index=pd.date_range("2009-01-01", "2024-12-31", freq="D"))
    is_df = splits.slice_partition(df, s, "is")
    assert is_df.index.min() == pd.Timestamp("2010-01-01") and is_df.index.max() == pd.Timestamp("2019-12-31")
    with pytest.raises(splits.PartitionError):
        splits.slice_partition(df, s, "oos")
    with pytest.raises(splits.PartitionError):
        splits.assert_within(df, s, "is")
    splits.assert_within(is_df, s, "is")


def test_splits_reject_overlap():
    bad = {"splits": {"is": {"start": "2010-01-01", "end": "2020-06-30"},
                      "val": {"start": "2020-01-01", "end": "2021-12-31"}}}
    with pytest.raises(ValueError):
        splits.Splits.from_config(bad)


def test_purged_kfold_and_wf_windows():
    for train, test in splits.purged_kfold_indices(100, 5, label_horizon=3, embargo=2):
        assert not set(train) & set(range(max(0, test[0] - 3), min(100, test[-1] + 3)))
    idx = pd.date_range("2010-01-01", "2019-12-31", freq="D")
    w = splits.walk_forward_windows(idx, "3Y", "1Y")
    assert len(w) == 7 and w[0]["test_start"] == pd.Timestamp("2013-01-01")
    wa = splits.walk_forward_windows(idx, "3Y", "1Y", anchored=True)
    assert all(x["train_start"] == idx[0] for x in wa)


# ---------------- sensitivity ----------------
def test_plateau_vs_peak():
    rows = []
    for a in range(1, 8):
        for b in range(1, 8):
            m = 1.0 - 0.05 * ((a - 3) ** 2 + (b - 3) ** 2) ** 0.5  # meseta suave en (3,3)
            if (a, b) == (7, 7):
                m = 2.0  # pico aislado
            rows.append({"a": a, "b": b, "sharpe": m})
    rep = sensitivity.plateau_report(pd.DataFrame(rows), ["a", "b"])
    assert rep["verdict"] == "PICO_AISLADO"
    assert (rep["plateau_center"]["a"], rep["plateau_center"]["b"]) != (7, 7)


def test_plateau_negative_grid_is_no_edge():
    rows = [{"a": a, "b": b, "sharpe": -0.5 - 0.01 * (a + b)} for a in range(1, 5) for b in range(1, 5)]
    rep = sensitivity.plateau_report(pd.DataFrame(rows), ["a", "b"])
    assert rep["verdict"] == "SIN_VENTAJA" and math.isnan(rep["peak_neighborhood_ratio"])
    # y el veredicto compuesto no cuenta la meseta como superada
    v = verdict.robustness_verdict({"n_trades": 400, "peak_neighborhood_ratio": rep["peak_neighborhood_ratio"]})
    assert "plateau" in v["missing"]


# ---------------- ledger + verdict ----------------
def test_ledger_single_use(tmp_path):
    (tmp_path / ".quantlab").mkdir()
    (tmp_path / ".quantlab" / "project.yaml").write_text("splits: {}\n")
    for i in range(3):
        ledger.log_trial("s1", {"p": i}, {"sr_per_period": 0.01 * i}, root=tmp_path)
    tc = ledger.trial_count("s1", root=tmp_path)
    assert tc["K"] == 3 and tc["var_sr_per_period"] == pytest.approx(1e-4)
    with pytest.raises(PermissionError):
        ledger.log_trial("s1", {"p": 0}, {}, partition="oos", root=tmp_path)
    ledger.log_trial("s1", {"p": 0}, {}, partition="oos", root=tmp_path, approved_by_user=True)
    with pytest.raises(PermissionError):
        ledger.log_trial("s1", {"p": 0}, {}, partition="oos", root=tmp_path, approved_by_user=True)
    ledger.share("antigravity", "qlab-robustez", "wf", "FRAGIL", "x", root=tmp_path)
    assert len(ledger.unseen_from("antigravity", root=tmp_path)) == 1


def test_verdicts():
    assert any("ALERTA" in f for f in verdict.plausibility_flags({"sharpe": 12, "n_trades": 40}))
    assert any("MUESTRA" in f for f in verdict.plausibility_flags({"n_trades": 20}))
    good = {"n_trades": 400, "dsr": 0.97, "pbo": 0.2, "wfe_median": 0.7, "pct_windows_oos_positive": 0.8,
            "peak_neighborhood_ratio": 0.8, "p_ruin": 0.01}
    assert verdict.robustness_verdict(good)["verdict"] == "ROBUSTA"
    assert verdict.robustness_verdict({**good, "pbo": 0.7})["verdict"] == "FRAGIL"
    assert verdict.robustness_verdict({"n_trades": 400})["verdict"] == "NO_CONCLUYENTE"


# ---------------- cli ----------------
def test_cli_metrics_and_check(tmp_path):
    f = tmp_path / "t.csv"
    pd.DataFrame({"pnl": RNG.normal(10, 50, 200), "ret": RNG.normal(0.0005, 0.01, 200)}).to_csv(f, index=False)
    out = subprocess.run([sys.executable, "-m", "quantlab", "metrics", str(f), "--pnl-col", "pnl",
                          "--returns-col", "ret", "--timeframe", "1d"], capture_output=True, text=True, cwd=tmp_path)
    assert out.returncode == 0, out.stderr
    d = json.loads(out.stdout)
    assert d["n_trades"] == 200 and "sharpe" in d
    (tmp_path / ".quantlab").mkdir()
    (tmp_path / ".quantlab" / "project.yaml").write_text(
        "splits:\n  is: {start: '2010-01-01', end: '2019-12-31'}\nsealed_paths: ['data/oos/**']\ncosts: {commission_rt: 4}\n")
    out = subprocess.run([sys.executable, "-m", "quantlab", "check"], capture_output=True, text=True, cwd=tmp_path)
    assert json.loads(out.stdout)["ok"] is True
