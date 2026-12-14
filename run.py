import fcntl
import json
import sys
import threading
import time
import traceback

from core import ROOT, db, init, log, settings, settle
from market import api, history, marks, stream
from models import features, infinity, nfi, predict, technical
from news import enhance, worker


def cycle(d, c):
    now = int(time.time())
    if abs(api("time")["serverTime"] / 1000 - time.time()) > 10:
        raise ValueError("Clock drift")
    cut = now // 300 * 300
    last = d.execute("select max(t) from equity").fetchone()[0]
    if last and last >= cut:
        return False
    frames = history(d, c["assets"], cut)
    strategy = nfi(frames)
    signals = {}
    research = []
    for a in c["assets"]:
        f = frames[a, "5m"]
        x = features(f).iloc[-1]
        signals["A", a] = ("hold", "benchmark") if last else ("buy", "benchmark")
        signals["B", a] = technical(x)
        signals["E", a] = enhance(d, a, signals["B", a], cut)
        entry = d.execute(
            "select * from trades where bot='C' and asset=? order by t desc limit 1",
            (a,),
        ).fetchone()
        signals["C", a] = infinity(
            strategy, a, entry if entry and entry["side"] == "buy" else None, c["fee"]
        )
        pred, errors = predict(a, f)
        signals["D", a] = (
            "buy" if pred > 0.003 else "sell" if pred < 0 else "hold",
            "30m forecast",
        )
        research.append((a, x.to_json(), pred, json.dumps(errors)))
    prices = marks(d, c["assets"])
    t = int(time.time())
    if (ROOT / "STOP").exists() or t // 300 * 300 != cut:
        return False
    with d:
        end = init(d, c, t)
        if t >= end:
            return False
        d.executemany(
            "insert into research values(?,?,?,?,?)", [(t, *r) for r in research]
        )
        settle(d, c, t, prices, signals)
    log(d, "cycle", "ok")
    return True


def main():
    c = settings()
    d = db()
    lock = (ROOT / "worker.lock").open("a")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    once = "--once" in sys.argv
    if d.execute("select 1 from experiment").fetchone():
        init(d, c, int(time.time()))
    if not once:
        for target, arg in [(stream, c["assets"]), (worker, False), (worker, True)]:
            threading.Thread(target=target, args=(arg,), daemon=True).start()
    day = None
    while not (ROOT / "STOP").exists():
        try:
            row = d.execute("select * from experiment").fetchone()
            now = int(time.time())
            if row:
                end = init(d, c, now)
                current = (now - row["start"]) // 86400
                if day != current or now >= end:
                    from reports import export

                    export(d, "final" if now >= end else f"day-{current}")
                    day = current
                if now >= end:
                    break
            if once or now % 300 >= 3:
                latest = d.execute("select max(t) from equity").fetchone()[0]
                if not latest or latest < now // 300 * 300:
                    if not cycle(d, c) and once:
                        raise RuntimeError("Missed candle boundary. Repeat smoke test.")
        except Exception:
            log(d, "error", traceback.format_exc())
            if once:
                raise
            time.sleep(20)
        if once:
            break
        time.sleep(3)


if __name__ == "__main__":
    main()
