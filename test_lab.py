import json

import pytest

from core import BOTS, db, init, settings, settle
from news import Analysis, enhance
from reports import metrics
from transfer import copy_state


def test_wallets(tmp_path):
    path = tmp_path / "test.db"
    d = db(path)
    c = settings()
    p = dict.fromkeys(c["assets"], 100)
    s = {(b, a): ("buy" if b == "A" else "hold", "test") for b in BOTS for a in p}
    with d:
        init(d, c, 1)
        settle(d, c, 1, p, s)
        settle(d, c, 1, p, s)
    assert d.execute("select count(*) from trades").fetchone()[0] == 3
    d.close()
    d = db(path)
    with d:
        assert init(d, c, 2) == 604801
        settle(d, c, 2, dict.fromkeys(p, 70), s)
    assert d.execute("select sum(halt) from wallet").fetchone()[0] == 1
    assert d.execute("select count(*) from positions").fetchone()[0] == 0
    assert (
        abs(
            d.execute("select cash from wallet where bot='A'").fetchone()[0]
            - 700 * (0.999 * 0.9995) / (1.001 * 1.0005)
        )
        < 1e-6
    )


def test_ai_reference_window():
    d = db(":memory:")
    buy = ("buy", "trend entry")
    assert enhance(d, "BTC", buy, 1) == buy
    obj = dict(
        assets=["BTC"],
        sentiment="negative",
        impact="high",
        risk="high",
        category="macro",
        horizon="days",
        reasoning="fixture",
        uncertainties="unknown",
        references=["x"],
    )
    with pytest.raises(ValueError):
        Analysis(**obj, command="buy")
    d.execute(
        "insert into articles values('x','test','url',1,2,'test','',?,10)",
        (json.dumps(obj),),
    )
    assert enhance(d, "BTC", buy, 9) == buy
    assert enhance(d, "BTC", buy, 10)[0] == "hold"
    assert enhance(d, "ETH", buy, 10) == buy
    assert enhance(d, "BTC", buy, 4000) == buy


def test_backup_and_metrics(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    c = settings()
    d = db(src / "lab.sqlite")
    p = dict.fromkeys(c["assets"], 10)
    s = {(b, a): ("buy", "fixture") for b in BOTS for a in p}
    with d:
        init(d, c, 1)
        settle(d, c, 1, p, s)
        settle(d, c, 301, dict.fromkeys(p, 9), s)
    copy_state(src, tmp_path / "backup")
    with pytest.raises(FileExistsError):
        copy_state(src, tmp_path / "backup")
    restored = db(tmp_path / "backup/lab.sqlite")
    m, _, daily = metrics(restored)
    assert m.closed.sum() == 15 and m.win_pct.sum() == 0
    assert m.loc["E", "ai_delta_pp"] == 0
    assert m.loc["A", "net_pct"] == pytest.approx(daily.A.iloc[0])
    assert m.sharpe_daily.isna().all()
    with pytest.raises(ValueError):
        init(restored, {**c, "days": 30}, 2)


def test_abort():
    d = db(":memory:")
    c = settings()
    with d:
        init(d, c, 1)
    with pytest.raises(KeyError), d:
        settle(d, c, 1, dict.fromkeys(c["assets"], 10), {("A", "BTC"): ("buy", "test")})
    assert not d.execute("select * from trades").fetchall()


def test_causal_features():
    import numpy as np
    import pandas as pd

    from models import features, technical

    v = np.arange(100, dtype=float) + 10
    f = pd.DataFrame(dict(close=v, high=v + 1, low=v - 1, volume=v))
    assert features(f).iloc[70].equals(features(f.head(71)).iloc[-1])
    assert (
        technical(pd.Series(dict(ema=0.05, rsi=55, macd=0.2, atr=0.01, volume=1.5)))[0]
        == "buy"
    )


def test_full_cycle(tmp_path, monkeypatch):
    """Opt in to public REST with a disposable ledger."""
    import os

    if not os.getenv("LAB_PUBLIC_TEST"):
        pytest.skip("set LAB_PUBLIC_TEST=1 to contact Binance")
    import subprocess
    import sys

    env = {**os.environ, "LAB_STATE": str(tmp_path)}
    subprocess.run(
        [sys.executable, "run.py", "--once"], env=env, check=True, timeout=240
    )
    d = db(tmp_path / "lab.sqlite")
    for name, n in [("equity", 5), ("signals", 15), ("research", 3), ("bars", 16200)]:
        assert d.execute(f"select count(*) from {name}").fetchone()[0] == n
    with d:
        d.execute("update experiment set end=start+1")
    import reports

    monkeypatch.setattr(reports, "ROOT", tmp_path)
    reports.export(d, "final")
    for ext in ["json", "csv", "html"]:
        assert (tmp_path / "reports" / f"final.{ext}").stat().st_size > 100
