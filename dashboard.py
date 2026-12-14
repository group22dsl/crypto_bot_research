import json
import time
from datetime import UTC, datetime, timedelta

import pandas as pd
import psutil
import streamlit as st

from core import BOTS, ROOT, db, settings
from reports import metrics, table

st.set_page_config(page_title="Research Lab", layout="wide")
st.title("Crypto Research Lab")
st.caption(
    "BINANCE SPOT   /   PAPER ONLY   /   USDC   •   UTC   •   Five-minute observations"
)


@st.fragment(run_every=15)
def display():
    d = db()
    now = int(time.time())
    exp = d.execute("select * from experiment").fetchone()
    cols = st.columns(4)
    cols[0].metric("CPU", f"{psutil.cpu_percent(0.1)}%")
    cols[1].metric("RAM", f"{psutil.virtual_memory().percent}%")
    cols[2].metric(
        "System uptime", str(timedelta(seconds=now - int(psutil.boot_time())))
    )
    if not exp:
        st.info("Waiting for the first synchronized cycle. No performance data yet.")
        st.dataframe(table(d, "logs").tail(10))
        return
    cols[3].metric("Time remaining", str(timedelta(seconds=max(0, exp["end"] - now))))
    last = d.execute("select max(t),marks from equity").fetchone()
    status = (
        "Finished"
        if now >= exp["end"]
        else "Stopped"
        if (ROOT / "STOP").exists()
        else "Stale"
        if now - last[0] > 420
        else "Recent cycle"
    )
    st.subheader(
        f"{status} · {datetime.fromtimestamp(last[0], UTC):%Y-%m-%d %H:%M} UTC"
    )
    bots = st.multiselect("Portfolios", list(BOTS), list(BOTS))
    assets = st.multiselect(
        "Assets for positions, signals and forecasts",
        settings()["assets"],
        settings()["assets"],
    )
    dates = st.date_input(
        "Performance interval (UTC)",
        (datetime.fromtimestamp(exp["start"], UTC).date(), datetime.now(UTC).date()),
    )
    if len(dates) != 2 or not bots:
        return
    start, end = [int(pd.Timestamp(v, tz="UTC").timestamp()) for v in dates]
    end += 86399
    overview, ledger, research, news, health = st.tabs(
        ["Comparison", "Ledger", "Signals & ML", "News & AI", "Health"]
    )
    with overview:
        m, curve, daily = metrics(d, start, end)
        if m.empty:
            st.info("No cycles in range")
        else:
            labels = {
                "equity": "Portfolio value (USDC)",
                "net_pct": "Net return (%)",
                "vs_A_pp": "Return vs. buy and hold (pp)",
                "ai_delta_pp": "AI effect, E minus B (pp)",
                "drawdown_pct": "Maximum drawdown (%)",
                "exposure_pct": "Average capital invested (%)",
                "fills": "Orders filled",
                "closed": "Trades closed",
                "realized": "Realized profit or loss (USDC)",
                "win_pct": "Winning trades (%)",
                "profit_factor": "Profit factor",
                "fees": "Trading fees (USDC)",
                "mean_hours": "Average holding time (hours)",
                "sharpe_daily": "Daily Sharpe ratio",
            }
            comparison = m.loc[bots].rename(columns=labels).T.rename_axis("Metric")
            st.dataframe(
                comparison,
                hide_index=False,
                column_config={"_index": st.column_config.TextColumn("Metric", width=265)},
            )
            st.caption("pp = percentage points. The AI comparison applies only to Bot E.")
            st.subheader("Equity · USDC")
            st.line_chart(curve[bots])
            st.subheader("Daily return · %")
            st.dataframe(daily[bots])
            st.caption(
                "Net % is cumulative over the selected interval. Blank ratios have insufficient observations. Portfolio statistics include all assets."
            )
    with ledger:
        st.subheader("Current wallets and open positions")
        w = pd.read_sql_query("select * from wallet", d)
        st.dataframe(w[w.bot.isin(bots)])
        p = pd.read_sql_query("select * from positions", d)
        p["unrealized"] = p.qty * p.asset.map(json.loads(last[1])) - p.cost
        p.opened = pd.to_datetime(p.opened, unit="s", utc=True)
        st.dataframe(p[p.bot.isin(bots) & p.asset.isin(assets)])
    for name, tab in [
        ("trades", ledger),
        ("signals", research),
        ("research", research),
    ]:
        with tab:
            st.subheader(name.title())
            f = table(d, name, start, end)
            if "bot" in f:
                f = f[f.bot.isin(bots)]
            st.dataframe(f[f.asset.isin(assets)].tail(500).iloc[::-1])
    with news:
        rows = pd.read_sql_query(
            "select datetime(published,'unixepoch') as utc,title,source,url,analysis from articles where published between ? and ? order by published desc limit 100",
            d,
            params=(start, end),
        )
        st.dataframe(rows)
        for _, x in rows.dropna().head(10).iterrows():
            with st.expander(x.title):
                st.json(json.loads(x.analysis))
    with health:
        st.dataframe(
            pd.read_sql_query(
                "select bot,halt,datetime(max(t),'unixepoch') last_cycle from wallet join equity using(bot) group by bot",
                d,
            )
        )
        st.dataframe(
            pd.read_sql_query(
                "select asset,bid,ask,datetime(max(t),'unixepoch') last_quote from quotes group by asset",
                d,
            )
        )
        st.dataframe(
            pd.read_sql_query(
                "select datetime(t,'unixepoch') utc,service,message from logs order by t desc limit 100",
                d,
            )
        )
        st.json(json.loads(exp["versions"]))
    d.close()


display()
