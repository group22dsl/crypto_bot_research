import hashlib
import json
import os
import sqlite3
import time
from pathlib import Path

ROOT = Path(os.getenv("LAB_STATE", "state/live"))
BOTS = "ABCDE"


def settings():
    c = json.loads(Path("settings.json").read_text())
    assert_valid = (
        c["days"] in (7, 30, 90)
        and c["cash"] == 1000
        and c["assets"] == ["BTC", "ETH", "SOL"]
        and c["model"] == "qwen3.5:4b"
        and all(
            type(c[k]) is float and 0 < c[k] < limit
            for k, limit in zip(("fee", "slip", "stop", "drawdown"), (0.02, 0.02, 1, 1))
        )
    )
    if not assert_valid or len(c) != 8:
        raise ValueError("Invalid experiment settings")
    return c


def db(path=None):
    ROOT.mkdir(exist_ok=True, parents=True)
    d = sqlite3.connect(path or ROOT / "lab.sqlite", timeout=30)
    d.row_factory = sqlite3.Row
    d.executescript("""
 pragma journal_mode=WAL;
 create table if not exists experiment(start integer,end integer,config text,versions text);
 create table if not exists bars(asset,tf,t integer,open,high,low,close,volume,primary key(asset,tf,t));
 create table if not exists quotes(t integer,asset,bid,ask,primary key(t,asset));
 create table if not exists articles(id text primary key,source,url,published integer,seen integer,title,body,analysis,analyzed integer);
 create table if not exists logs(t integer,service,message);
 create table if not exists research(t integer,asset,indicators,prediction,validation,primary key(t,asset));
 create table if not exists wallet(bot primary key,cash,peak,halt);
 create table if not exists positions(bot,asset,qty,cost,opened,primary key(bot,asset));
 create table if not exists trades(t integer,bot,asset,side,qty,price,fee,pnl,seconds,reason,primary key(t,bot,asset));
 create table if not exists signals(t integer,bot,asset,action,reason,status,primary key(t,bot,asset));
 create table if not exists equity(t integer,bot,cash,value,exposure,drawdown,marks,primary key(t,bot));
 """)
    return d


def log(d, service, message):
    t = int(time.time())
    print(json.dumps(dict(t=t, service=service, message=str(message))), flush=True)
    with d:
        d.execute("insert into logs values(?,?,?)", (t, service, str(message)))


def init(d, c, t):
    version = json.dumps(
        {
            str(p): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in map(
                Path,
                [
                    "core.py",
                    "market.py",
                    "models.py",
                    "news.py",
                    "run.py",
                    "requirements.txt",
                    "install.sh",
                ],
            )
            if p.exists()
        },
        sort_keys=True,
    )
    cfg = json.dumps(c, sort_keys=True)
    row = d.execute("select * from experiment").fetchone()
    if row:
        if (row["config"], row["versions"]) != (cfg, version):
            raise ValueError("Config or strategy changed. Use a fresh LAB_STATE.")
        return row["end"]
    end = t + 86400 * c["days"]
    d.execute("insert into experiment values(?,?,?,?)", (t, end, cfg, version))
    d.executemany(
        "insert into wallet values(?,?,?,0)", [(b, c["cash"], c["cash"]) for b in BOTS]
    )
    return end


def settle(d, c, t, prices, signals):
    if set(prices) != set(c["assets"]) or not all(
        0 < p < 1e10 for p in prices.values()
    ):
        raise ValueError("Invalid marks")
    if d.execute("select 1 from equity where t>=?", (t,)).fetchone():
        return
    for b, cash, peak, halt in d.execute("select * from wallet").fetchall():
        pos = {
            r["asset"]: r
            for r in d.execute("select * from positions where bot=?", (b,))
        }

        def value():
            return cash + sum(prices[a] * r["qty"] for a, r in pos.items())

        halt = halt or value() <= peak * (1 - c["drawdown"])
        cap = value() / len(prices)
        for a in sorted(prices, key=lambda a: a not in pos):
            p = prices[a]
            r = pos.get(a)
            side, why = signals[b, a]
            if halt:
                side, why = "sell", "drawdown halt"
            elif r and r["qty"] * p <= r["cost"] * (1 - c["stop"]):
                side, why = "sell", "stop"
            status = "idle" if side == "hold" else "rejected"
            if side == "buy" and not r and cash >= 5 and not halt:
                cost = min(cap, cash)
                gross = cost / (1 + c["fee"])
                fill = p * (1 + c["slip"])
                qty = gross / fill
                cash -= cost
                d.execute(
                    "insert into positions values(?,?,?,?,?)", (b, a, qty, cost, t)
                )
                pos[a] = dict(qty=qty)
                fee = cost - gross
                pnl = seconds = None
                status = "filled"
            elif side == "sell" and r:
                qty = r["qty"]
                fill = p * (1 - c["slip"])
                fee = qty * fill * c["fee"]
                net = qty * fill - fee
                cash += net
                pnl = net - r["cost"]
                seconds = t - r["opened"]
                del pos[a]
                d.execute("delete from positions where bot=? and asset=?", (b, a))
                status = "filled"
            if status == "filled":
                d.execute(
                    "insert into trades values(?,?,?,?,?,?,?,?,?,?)",
                    (t, b, a, side, qty, fill, fee, pnl, seconds, why),
                )
            d.execute(
                "insert into signals values(?,?,?,?,?,?)", (t, b, a, side, why, status)
            )
        v = value()
        peak = max(peak, v)
        d.execute(
            "update wallet set cash=?,peak=?,halt=? where bot=?", (cash, peak, halt, b)
        )
        d.execute(
            "insert into equity values(?,?,?,?,?,?,?)",
            (t, b, cash, v, (v - cash) / v, 1 - v / peak, json.dumps(prices)),
        )
