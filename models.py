import hashlib
import importlib.util
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd
import talib as ta

from core import ROOT


def features(f):
    c = f.close
    mac = ta.MACD(c)[2]
    return pd.DataFrame(
        dict(
            rsi=ta.RSI(c),
            ema=ta.EMA(c, 12) / ta.EMA(c, 26) - 1,
            macd=mac / c,
            atr=ta.ATR(f.high, f.low, c) / c,
            volume=f.volume / f.volume.rolling(20).mean().replace(0, np.nan),
            momentum=c.pct_change(6),
        )
    )


def technical(x):
    if x.ema < 0 or x.rsi > 75 or x.macd < 0:
        return "sell", "trend exit"
    if x.ema > 0 and x.macd > 0 and 50 < x.rsi < 70 and x.atr < 0.03 and x.volume > 1:
        return "buy", "trend entry"
    return "hold", "no setup"


class Provider:
    def __init__(self, frames):
        from freqtrade.enums import RunMode

        self.frames = frames
        self.runmode = RunMode.BACKTEST

    def current_whitelist(self):
        return [a + "/USDC" for a, k in self.frames if k == "5m"]

    def get_pair_dataframe(self, pair, timeframe):
        return self.frames[pair.split("/")[0], timeframe].copy()

    def get_analyzed_dataframe(self, *args):
        return self.frame, None

    def send_msg(self, *args, **kwargs):
        pass


def nfi(frames):
    path = Path("state/nfi/NostalgiaForInfinityX8.py")
    if (
        hashlib.sha256(path.read_bytes()).hexdigest()
        != "11e01c372a80f07222e0b2de76a70113a92c6ceec4e9324872cfd0d47e0aa1cd"
    ):
        raise ValueError("NFI checksum")
    spec = importlib.util.spec_from_file_location("nfi", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    dp = Provider(frames)
    s = mod.NostalgiaForInfinityX8(
        dict(
            exchange=dict(name="binance"),
            stake_currency="USDC",
            max_open_trades=3,
            user_data_dir=ROOT,
            runmode=dp.runmode,
            timeframe="5m",
            dry_run=True,
            trading_mode="spot",
            stake_amount="unlimited",
        )
    )
    s.dp = dp
    return s


def infinity(s, a, entry=None, fee=0.001):
    from freqtrade.persistence import LocalTrade, Order

    pair = a + "/USDC"
    meta = dict(pair=pair)
    f = s.dp.get_pair_dataframe(pair, "5m")
    f = s.populate_indicators(f, meta)
    f = s.populate_entry_trend(f, meta)
    s.dp.frame = s.populate_exit_trend(f, meta)
    row = f.iloc[-1]
    if entry:
        rate = entry["price"]
        qty = entry["qty"]
        opened = datetime.fromtimestamp(entry["t"], UTC).replace(tzinfo=None)
        order = Order(
            ft_order_side="buy",
            ft_pair=pair,
            ft_is_open=False,
            status="closed",
            side="buy",
            price=rate,
            average=rate,
            filled=qty,
            amount=qty,
            cost=rate * qty,
            order_date=opened,
            order_filled_date=opened,
            order_id="paper",
        )
        trade = LocalTrade(
            pair=pair,
            open_rate=rate,
            amount=qty,
            stake_amount=rate * qty,
            fee_open=fee,
            fee_close=fee,
            open_date=opened,
            enter_tag=entry["reason"],
            is_short=False,
            leverage=1.0,
            orders=[order],
            exchange="binance",
        )
        trade.orders = [order]
        trade.get_custom_data = lambda key, default=None: (
            s.system_v4_name if key == "system_version" else default
        )
        now = row.date.to_pydatetime() + pd.Timedelta(minutes=5)
        reason = s.custom_exit(
            pair, trade, now, row.close, trade.calc_profit_ratio(row.close)
        )
        if reason:
            return "sell", str(reason)
    elif row.get("enter_long") == 1:
        s._remove_profit_target(pair)
        return "buy", str(row.enter_tag)
    return "hold", "NFI"


def predict(a, f):
    from freqtrade.freqai.data_kitchen import FreqaiDataKitchen
    from freqtrade.freqai.prediction_models.LightGBMRegressor import LightGBMRegressor

    pair = a + "/USDC"
    cfg = dict(
        user_data_dir=ROOT,
        timeframe="5m",
        exchange=dict(pair_whitelist=[pair]),
        freqai=dict(
            identifier="lab-" + a,
            feature_parameters=dict(
                include_corr_pairlist=[], include_timeframes=["5m"]
            ),
            activate_tensorboard=False,
            data_split_parameters=dict(test_size=0, shuffle=False),
            model_training_parameters=dict(
                n_estimators=50, num_leaves=12, n_jobs=2, random_state=42, verbosity=-1
            ),
        ),
    )
    engine = LightGBMRegressor(cfg)
    dk = FreqaiDataKitchen(cfg, live=True, pair=pair)
    x = features(f)
    y = f.close.shift(-6) / f.close - 1
    if not np.isfinite(x.iloc[-1]).all():
        raise ValueError("Invalid features")

    def fit(i):
        X = x.iloc[: i - 6].dropna()
        if len(X) < 1000:
            raise ValueError("Short training window")
        return engine.fit(
            dict(
                train_features=X,
                train_labels=y.loc[X.index],
                train_weights=np.ones(len(X)),
            ),
            dk,
        )

    errors = []
    for i in [len(f) - 294, len(f) - 150]:
        pred = fit(i).predict(x.iloc[i : i + 144])
        errors.append(float(np.abs(pred - y.iloc[i : i + 144]).mean()))
    return float(fit(len(f)).predict(x.tail(1))[0]), errors
