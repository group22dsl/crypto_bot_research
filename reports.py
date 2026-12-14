import time

import pandas as pd

from core import BOTS, ROOT, db


def table(d, name, start=0, end=2**40):
    f = pd.read_sql_query(
        f"select * from {name} where t between ? and ? order by t",
        d,
        params=(start, end),
    )
    f["t"] = pd.to_datetime(f.t, unit="s", utc=True)
    return f


def metrics(d, start=0, end=2**40):
    e = table(d, "equity", start, end)
    tr = table(d, "trades", start, end)
    if e.empty:
        return pd.DataFrame(), pd.DataFrame(), pd.DataFrame()
    curve = e.pivot(index="t", columns="bot", values="value")
    prior = d.execute(
        "select bot,value from equity where t=(select max(t) from equity where t<?)",
        (start,),
    )
    base = (
        pd.Series(dict(map(tuple, prior)), dtype=float).reindex(list(BOTS)).fillna(1000)
    )
    daily = curve.resample("1D").last()
    returns = daily.pct_change(fill_method=None)
    returns.iloc[0] = daily.iloc[0] / base - 1
    net = curve.iloc[-1] / base - 1
    rows = []
    for b in BOTS:
        fills = tr[tr.bot == b]
        closed = fills.pnl.dropna().astype(float)
        loss = -closed[closed < 0].sum()
        x = returns[b].iloc[1:-1].dropna()
        series = curve[b]
        rows.append(
            dict(
                bot=b,
                equity=series.iloc[-1],
                net_pct=100 * net[b],
                vs_A_pp=100 * (net[b] - net.A),
                ai_delta_pp=100 * (net.E - net.B) if b == "E" else None,
                drawdown_pct=100
                * (1 - series / series.cummax().clip(lower=base[b])).max(),
                exposure_pct=100 * e[e.bot == b].exposure.mean(),
                fills=len(fills),
                closed=len(closed),
                realized=closed.sum(),
                win_pct=100 * (closed > 0).mean(),
                profit_factor=closed[closed > 0].sum() / loss if loss else None,
                fees=fills.fee.sum(),
                mean_hours=pd.to_numeric(fills.seconds).mean() / 3600,
                sharpe_daily=x.mean() / x.std()
                if len(x) >= 30 and x.std() > 0
                else None,
            )
        )
    return pd.DataFrame(rows).set_index("bot"), curve, 100 * returns


def export(d, label="manual"):
    out = ROOT / "reports"
    out.mkdir(exist_ok=True)
    m, _, daily = metrics(d)
    if m.empty:
        return
    exp = d.execute("select * from experiment").fetchone()
    elapsed = min(time.time(), exp["end"]) - exp["start"]
    m["coverage_pct"] = min(
        100,
        100
        * daily_count(d)
        / max(1, min((exp["end"] - exp["start"]) // 300, 1 + int(elapsed // 300))),
    )
    m["errors"] = d.execute(
        "select count(*) from logs where service in ('error','analysis','feed','ws')"
    ).fetchone()[0]
    m["ai_vetoes"] = d.execute(
        "select count(*) from signals where reason like 'veto %'"
    ).fetchone()[0]
    m["analyses"] = d.execute("select count(analysis) from articles").fetchone()[0]
    leaders = ", ".join(m.index[m.net_pct == m.net_pct.max()])
    m["conclusion"] = (
        f"Highest observed net return: {leaders}. E minus B {m.loc['E', 'ai_delta_pp']:.3f} pp. Descriptive only. Fixed universe, sampled fills, missing data and low trade counts limit inference."
    )
    m.to_csv(out / f"{label}.csv")
    m.to_json(out / f"{label}.json", orient="index", indent=2)
    daily.to_csv(out / f"{label}-daily.csv")
    (out / f"{label}.html").write_text(
        '<meta charset="utf-8"><h1>Paper research · USDC</h1>'
        + m.T.to_html()
        + "<h2>UTC daily returns (%)</h2>"
        + daily.to_html()
    )


def daily_count(d):
    return d.execute("select count(*) from equity where bot='A'").fetchone()[0]


if __name__ == "__main__":
    export(db())
