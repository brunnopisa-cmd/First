"""Persistent shadow Q-learning for historical and live 1m strategy research.

The learner is isolated from live order routing. Historical replay uses only
completed candles and realizes each virtual action after a fixed bar horizon.
"""
import json
import random
from pathlib import Path
from scalping_engine import ema, rsi, atr, evaluate_scalp


class ShadowQLearner:
    ACTIONS = ("ema_pullback", "ema_momentum", "rsi_reversal")

    def __init__(self, path, alpha=0.12, gamma=0.85, epsilon=0.08,
                 horizon=10, fee_slippage_bps=30, seed=7):
        self.path = Path(path)
        self.alpha, self.gamma, self.epsilon = alpha, gamma, epsilon
        self.horizon, self.cost_bps = int(horizon), float(fee_slippage_bps)
        self.rng = random.Random(seed)
        self._defer_save = False
        self.data = {
            "q": {}, "counts": {}, "pending": [], "last_bar_time": None,
            "updates": 0, "trades": 0, "training": {}
        }

    def load(self):
        if self.path.exists():
            try:
                obj = json.loads(self.path.read_text(encoding="utf-8"))
                if isinstance(obj, dict) and isinstance(obj.get("q"), dict):
                    self.data.update(obj)
            except (OSError, ValueError):
                bad = self.path.with_suffix(".corrupt")
                if not bad.exists():
                    self.path.replace(bad)
        self.data.setdefault("training", {})
        self.data.setdefault("counts", {})
        return self

    def _save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.data, indent=2), encoding="utf-8")
        tmp.replace(self.path)

    @staticmethod
    def _state(bars):
        closes = [float(b.close) for b in bars]
        fast, slow = ema(closes[-80:], 9), ema(closes[-80:], 21)
        mom, vol = rsi(closes, 14), atr(bars, 14)
        if None in (fast, slow, mom, vol) or closes[-1] <= 0:
            return "warmup"
        trend = "up" if fast > slow else "down" if fast < slow else "flat"
        rsi_band = "low" if mom < 35 else "midlow" if mom < 50 else "midhigh" if mom < 65 else "high"
        vol_pct = vol / closes[-1]
        vol_band = "quiet" if vol_pct < 0.001 else "normal" if vol_pct < 0.003 else "highvol"
        return f"{trend}|{rsi_band}|{vol_band}"

    def _candidates(self, bars):
        closes = [float(b.close) for b in bars]
        fast, slow, mom = ema(closes[-80:], 9), ema(closes[-80:], 21), rsi(closes, 14)
        candidates = {}
        pullback = evaluate_scalp(bars)
        if pullback.get("signal") in ("LONG", "SHORT"):
            candidates["ema_pullback"] = pullback["signal"]
        if fast is not None and slow is not None and mom is not None:
            # Trend continuation is deliberately broader than the old strict
            # pullback-only gate so the learner can observe routine 1m setups.
            if fast > slow and 50 <= mom <= 75:
                candidates["ema_momentum"] = "LONG"
            elif fast < slow and 25 <= mom <= 50:
                candidates["ema_momentum"] = "SHORT"
            # Reversal is allowed only at stretched RSI extremes.
            if mom <= 30:
                candidates["rsi_reversal"] = "LONG"
            elif mom >= 70:
                candidates["rsi_reversal"] = "SHORT"
        return candidates

    def _q(self, state, action):
        return float(self.data["q"].get(state + "|" + action, 0.0))

    def observe(self, bars):
        if len(bars) < 40:
            return {"mode": "SHADOW", "status": "WARMUP", "updates": self.data["updates"]}
        bar = bars[-1]
        bar_time = bar.time.isoformat()
        if self.data.get("last_bar_time") == bar_time:
            return self.status("UNCHANGED")

        state = self._state(bars)
        close = float(bar.close)
        high, low = float(bar.high), float(bar.low)
        matured, remaining = [], []
        for item in self.data.get("pending", []):
            item["age"] = int(item.get("age", 0)) + 1
            side = item["side"]
            stop = float(item.get("stop", item["entry"]))
            target = float(item.get("target", item["entry"]))
            stop_hit = low <= stop if side == "LONG" else high >= stop
            target_hit = high >= target if side == "LONG" else low <= target
            exit_price = None
            outcome = None
            # If both barriers appear inside one OHLC candle, assume stop first.
            if stop_hit:
                exit_price, outcome = stop, "STOP"
            elif target_hit:
                exit_price, outcome = target, "TARGET"
            elif item["age"] >= self.horizon:
                exit_price, outcome = close, "TIME_EXIT"
            if exit_price is None:
                remaining.append(item)
                continue
            direction = 1.0 if side == "LONG" else -1.0
            gross_bps = direction * ((exit_price / float(item["entry"]) - 1.0) * 10000.0)
            reward = gross_bps - self.cost_bps
            key = item["state"] + "|" + item["action"]
            old = float(self.data["q"].get(key, 0.0))
            future = max((self._q(state, a) for a in self.ACTIONS), default=0.0)
            self.data["q"][key] = old + self.alpha * (reward + self.gamma * future - old)
            self.data["counts"][key] = int(self.data["counts"].get(key, 0)) + 1
            self.data["updates"] += 1
            self.data["trades"] += 1
            matured.append({"action": item["action"], "side": side,
                            "outcome": outcome, "gross_bps": round(gross_bps, 2),
                            "reward_bps": round(reward, 2)})
        self.data["pending"] = remaining

        candidates = self._candidates(bars)
        selected = None
        volatility = atr(bars, 14)
        # Evaluate every triggered candidate independently, not one randomly
        # selected action. OHLC barrier resolution is implemented in observe().
        if volatility and volatility > 0:
            for action, side in candidates.items():
                entry = close
                stop_distance = 1.2 * float(volatility)
                target_distance = 1.8 * stop_distance
                self.data["pending"].append({
                    "state": state, "action": action, "side": side,
                    "entry": entry,
                    "stop": entry - stop_distance if side == "LONG" else entry + stop_distance,
                    "target": entry + target_distance if side == "LONG" else entry - target_distance,
                    "age": 0, "bar_time": bar_time
                })
            if candidates:
                selected = max(candidates, key=lambda a: self._q(state, a))

        self.data["last_bar_time"] = bar_time
        if not self._defer_save:
            self._save()
        return {
            "mode": "SHADOW", "status": "LEARNING", "state": state,
            "selected_strategy": selected,
            "selected_side": candidates.get(selected) if selected else None,
            "candidate_strategies": candidates,
            "evaluated_candidates": len(candidates),
            "pending_virtual_trades": len(self.data["pending"]),
            "updates": self.data["updates"],
            "completed_virtual_trades": self.data["trades"],
            "matured": matured, "epsilon": self.epsilon,
            "training_bars": self.data.get("training", {}).get("bars", 0),
            "q_states": len(self.data["q"])
        }

    def authorize_entry(self, bars, proposed_signal, min_samples=20, min_q_value=0.0):
        """Choose among live candidate strategies, including exploration.

        Q values rank candidates but are not treated as proof of profitability.
        Exploration is restricted to technically valid candidates; the execution
        adapter remains solely responsible for position, margin and loss limits.
        """
        if len(bars) < 40:
            return {"allowed": False, "decision": "WAIT", "reason": "Q-learning context is not ready", "state": "warmup"}
        state = self._state(bars)
        candidates = self._candidates(bars)
        diagnostics = []
        if not candidates:
            return {"allowed": False, "decision": "WAIT",
                    "reason": "No technically valid LONG/SHORT candidate in current candle",
                    "state": state, "candidate_strategies": {}, "candidates": []}
        ranked = []
        qualified = []
        for action, side in candidates.items():
            key = state + "|" + action
            value = self._q(state, action)
            samples = int(self.data.get("counts", {}).get(key, 0))
            item = (value, action, side, samples)
            ranked.append(item)
            diagnostics.append({"strategy": action, "side": side,
                                "q_value_bps": round(value, 2), "samples": samples,
                                "qualified": bool(samples >= min_samples and value > min_q_value)})
            # Live entries require demonstrated positive net expectancy and a
            # minimum sample count. Exploration must never bypass this gate.
            if samples >= min_samples and value > min_q_value:
                qualified.append(item)
        if not qualified:
            best = max(ranked, key=lambda item: item[0])
            return {"allowed": False, "decision": "WAIT",
                    "reason": "No candidate has positive Q value and the required sample floor",
                    "state": state, "best_q_value_bps": round(best[0], 2),
                    "best_samples": best[3], "min_q_value_bps": min_q_value,
                    "min_samples": min_samples, "candidate_strategies": candidates,
                    "candidates": diagnostics}
        exploring = self.rng.random() < self.epsilon
        if exploring:
            value, action, side, samples = self.rng.choice(qualified)
        else:
            value, action, side, samples = max(qualified, key=lambda item: item[0])
        return {"allowed": True, "decision": side,
                "reason": "Q-learning epsilon exploration" if exploring else "Highest-Q qualified candidate selected",
                "state": state, "selected_strategy": action,
                "q_value_bps": round(value, 2), "samples": samples,
                "exploration": exploring, "candidate_strategies": candidates,
                "candidates": diagnostics}

    def train_historical(self, bars, source="LN Markets REST v3 inverse_perp/btc_usd 1m",
                         reset=True):
        bars = list(bars)
        if len(bars) < 40:
            raise ValueError(f"At least 40 completed candles required; got {len(bars)}")
        for previous, current in zip(bars, bars[1:]):
            if current.time <= previous.time:
                raise ValueError("Historical candles must be strictly chronological and unique")

        if reset:
            self.data = {
                "q": {}, "counts": {}, "pending": [], "last_bar_time": None,
                "updates": 0, "trades": 0, "training": {}
            }
            self.rng = random.Random(7)

        gaps = 0
        self._defer_save = True
        try:
            for i, bar in enumerate(bars):
                if i:
                    gap_seconds = (bar.time - bars[i - 1].time).total_seconds()
                    if gap_seconds > 90:
                        gaps += 1
                        # Do not reward a virtual trade across a missing-candle gap.
                        self.data["pending"] = []
                self.observe(bars[:i + 1])
        finally:
            self._defer_save = False

        self.data["training"] = {
            "source": source, "timeframe": "1m",
            "bars": len(bars), "start": bars[0].time.isoformat(),
            "end": bars[-1].time.isoformat(), "gaps_over_90s": gaps,
            "max_horizon_bars": self.horizon,
            "reward_model": "ATR 1.2x stop / 1.8R target; conservative OHLC stop-first; time exit",
            "estimated_round_trip_cost_bps": self.cost_bps
        }
        self._save()
        return self.status("HISTORICAL_TRAINED")

    def status(self, status="IDLE"):
        training = self.data.get("training", {})
        return {
            "mode": "SHADOW", "status": status,
            "pending_virtual_trades": len(self.data.get("pending", [])),
            "updates": self.data.get("updates", 0),
            "completed_virtual_trades": self.data.get("trades", 0),
            "training_bars": training.get("bars", 0),
            "training_start": training.get("start"),
            "training_end": training.get("end"),
            "training_source": training.get("source"),
            "training_timeframe": training.get("timeframe"),
            "training_gaps_over_90s": training.get("gaps_over_90s", 0),
            "q_states": len(self.data.get("q", {}))
        }