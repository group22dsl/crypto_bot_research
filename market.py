import json
import time

import pandas as pd
import requests

from core import db, log

TF = {"5m": 300, "15m": 900, "1h": 3600, "4h": 14400, "1d": 86400}


def api(endpoint, **params):
    for i in range(4):
        r = requests.get(
            "https://api.binance.com/api/v3/" + endpoint, params=params, timeout=12
        )
        if r.status_code in (418, 429) or r.status_code >= 500:
            time.sleep(max(2**i, int(r.headers.get("Retry-After", 1))))
            continue
        r.raise_for_status()
        return r.json()
    raise RuntimeError("Binance unavailable")


def history(d, assets, cut):
    frames = {}
    for a in assets:
        for tf, step in TF.items():
            end = cut // step * step
            n = 2200 if tf == "5m" else 800
            start = end - n * step
            query = "select t,open,high,low,close,volume from bars where asset=? and tf=? and t>=? and t<? order by t"
            args = (a, tf, start, end)
            have = {r[0] for r in d.execute(query, args)}
            cursor = next((x for x in range(start, end, step) if x not in have), end)
            while cursor < end:
                data = api(
                    "klines",
                    symbol=a + "USDC",
                    interval=tf,
                    startTime=cursor * 1000,
                    endTime=end * 1000 - 1,
                    limit=1000,
                )
                if not data or data[-1][0] < cursor * 1000:
                    raise ValueError(f"Missing {a} {tf}")
                with d:
                    d.executemany(
                        "insert or ignore into bars values(?,?,?,?,?,?,?,?)",
                        [(a, tf, x[0] // 1000, *map(float, x[1:6])) for x in data],
                    )
                cursor = data[-1][0] // 1000 + step
            f = pd.DataFrame(
                d.execute(query, args).fetchall(),
                columns=["date", "open", "high", "low", "close", "volume"],
            )
            if f.date.tolist() != list(range(start, end, step)) or (f.close <= 0).any():
                raise ValueError(f"Gap {a} {tf}")
            f.date = pd.to_datetime(f.date, unit="s", utc=True)
            frames[a, tf] = f
    return frames


def stream(assets, once=False):
    from websockets.sync.client import connect

    d = db()
    url = "wss://stream.binance.com:443/stream?streams=" + "/".join(
        a.lower() + "usdc@bookTicker" for a in assets
    )
    delay = 1
    while True:
        try:
            with connect(url, open_timeout=12) as ws:
                last = {}
                while True:
                    x = json.loads(ws.recv(timeout=20))["data"]
                    a = x["s"][:-4]
                    now = int(time.time())
                    if a not in assets or now == last.get(a):
                        continue
                    with d:
                        d.execute(
                            "insert or ignore into quotes values(?,?,?,?)",
                            (now, a, float(x["b"]), float(x["a"])),
                        )
                    last[a] = now
                    delay = 1
                    if once and len(last) == len(assets):
                        return
        except Exception as e:
            if once:
                raise
            log(d, "ws", e)
            time.sleep(delay)
            delay = min(60, delay * 2)


def marks(d, assets):
    now = int(time.time())
    rows = d.execute(
        "select asset,bid,ask,max(t) from quotes where t>=? group by asset", (now - 10,)
    ).fetchall()
    if len(rows) == len(assets):
        return {a: (b + s) / 2 for a, b, s, _ in rows}
    data = api(
        "ticker/bookTicker",
        symbols=json.dumps([a + "USDC" for a in assets], separators=(",", ":")),
    )
    log(d, "rest", "Book fallback")
    return {
        x["symbol"][:-4]: (float(x["bidPrice"]) + float(x["askPrice"])) / 2
        for x in data
    }
