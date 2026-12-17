"""Online neural learner for closed LN Markets bot trades.

Pure-Python MLP; consumes only completed bot_v3 trades and entry-time audit
snapshots. Learns after each newly matched trade. Shadow-only: never routes or
authorizes orders. Predictions are withheld until a minimum sample floor.
"""
import json, math, random
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
HISTORY = ROOT / "reports" / "real_trade_learning.json"
AUDIT = ROOT / "reports" / "live_signal_audit.jsonl"
STATE = ROOT / "reports" / "neural_trade_learner.json"
FEATURES = 9
HIDDEN = 12
MIN_SAMPLES = 30
MAX_REPLAY = 500


def _sigmoid(x):
    x = max(-30.0, min(30.0, x))
    return 1.0 / (1.0 + math.exp(-x))


def _tanh(x):
    return math.tanh(max(-20.0, min(20.0, x)))


def _new_model():
    rng = random.Random(20261216)
    return {
        "w1": [[rng.uniform(-0.12, 0.12) for _ in range(FEATURES)] for _ in range(HIDDEN)],
        "b1": [0.0] * HIDDEN,
        "w2": [rng.uniform(-0.12, 0.12) for _ in range(HIDDEN)],
        "b2": 0.0, "step": 0,
        "m": {}, "v": {}
    }


def _forward(model, x):
    h = [_tanh(sum(w * v for w, v in zip(row, x)) + b)
         for row, b in zip(model["w1"], model["b1"])]
    y = _tanh(sum(w * v for w, v in zip(model["w2"], h)) + model["b2"])
    return h, y


def _features(trade, event):
    side = str(trade.get("side", "")).lower()
    sign = 1.0 if side in ("buy", "long") else -1.0
    entry = float(trade.get("entry_price") or 0)
    mark = float(event.get("mark_price") or entry)
    e9, e21 = float(event.get("ema9") or 0), float(event.get("ema21") or 0)
    rsi = float(event.get("rsi14") or 50)
    atr = float(event.get("atr14") or 0)
    lev = float(trade.get("leverage") or 10)
    filled = _parse_time(trade.get("filled_at") or trade.get("created_at"))
    hour = filled.hour + filled.minute / 60 if filled else 0.0
    # Entry-time-only features; normalized and clipped for stable online updates.
    spread_bps = ((e9 - e21) / mark * 10000) if mark and e9 and e21 else 0.0
    price_ema_bps = ((mark - e21) / mark * 10000) if mark and e21 else 0.0
    atr_bps = (atr / mark * 10000) if mark else 0.0
    return [
        sign,
        max(-3.0, min(3.0, spread_bps / 100.0)),
        max(-1.0, min(1.0, (rsi - 50.0) / 50.0)),
        max(0.0, min(3.0, atr_bps / 100.0)),
        max(-3.0, min(3.0, price_ema_bps / 100.0)),
        max(0.0, min(1.0, lev / 50.0)),
        math.sin(2 * math.pi * hour / 24.0),
        math.cos(2 * math.pi * hour / 24.0),
        1.0 if event.get("signal") == ("LONG" if sign > 0 else "SHORT") else -1.0,
    ]


def _parse_time(value):
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return dt.astimezone(timezone.utc)
    except (ValueError, TypeError):
        return None


def _entry_events():
    events = []
    if not AUDIT.exists():
        return events
    with AUDIT.open("r", encoding="utf-8") as f:
        for line in f:
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if row.get("event") == "BAR_EVALUATION" and row.get("signal") in ("LONG", "SHORT"):
                ts = _parse_time(row.get("bar_time") or row.get("timestamp"))
                if ts:
                    row["_time"] = ts
                    events.append(row)
    return events


def _match_event(trade, events):
    side = "LONG" if str(trade.get("side", "")).lower() in ("buy", "long") else "SHORT"
    filled = _parse_time(trade.get("filled_at") or trade.get("created_at"))
    if not filled:
        return None
    options = [e for e in events if e.get("signal") == side
               and abs((e["_time"] - filled).total_seconds()) <= 180]
    if not options:
        return None
    return min(options, key=lambda e: abs((e["_time"] - filled).total_seconds()))


def _adam_update(model, x, target, lr=0.003):
    h, pred = _forward(model, x)
    dy = 2.0 * (pred - target) * (1.0 - pred * pred)
    grads = {"w2": [dy * z for z in h], "b2": dy}
    dh = [dy * model["w2"][j] * (1.0 - h[j] * h[j]) for j in range(HIDDEN)]
    grads["w1"] = [[dh[j] * x[k] for k in range(FEATURES)] for j in range(HIDDEN)]
    grads["b1"] = dh
    model["step"] += 1
    t = model["step"]
    params = [
        ("w1", model["w1"], grads["w1"]), ("b1", model["b1"], grads["b1"]),
        ("w2", model["w2"], grads["w2"]), ("b2", model["b2"], grads["b2"])
    ]
    for name, param, grad in params:
        flat_p = [v for row in param for v in row] if name == "w1" else ([param] if name == "b2" else list(param))
        flat_g = [v for row in grad for v in row] if name == "w1" else ([grad] if name == "b2" else list(grad))
        m = model["m"].setdefault(name, [0.0] * len(flat_g))
        v = model["v"].setdefault(name, [0.0] * len(flat_g))
        updated = []
        for i, (p, g) in enumerate(zip(flat_p, flat_g)):
            m[i] = 0.9 * m[i] + 0.1 * g
            v[i] = 0.999 * v[i] + 0.001 * g * g
            mh, vh = m[i] / (1 - 0.9 ** t), v[i] / (1 - 0.999 ** t)
            updated.append(p - lr * mh / (math.sqrt(vh) + 1e-8))
        if name == "w1":
            model[name] = [updated[i * FEATURES:(i + 1) * FEATURES] for i in range(HIDDEN)]
        elif name == "b2":
            model[name] = updated[0]
        else:
            model[name] = updated


def _save(state):
    STATE.parent.mkdir(parents=True, exist_ok=True)
    tmp = STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=2), encoding="utf-8")
    tmp.replace(STATE)


def update_from_learning_file():
    if not HISTORY.exists():
        return {"status": "WAITING_FOR_TRADE_HISTORY", "new_updates": 0}
    doc = json.loads(HISTORY.read_text(encoding="utf-8"))
    if STATE.exists():
        try:
            state = json.loads(STATE.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            state = {}
    else:
        state = {}
    state.setdefault("model", _new_model())
    state.setdefault("replay", [])
    state.setdefault("learned_trade_ids", [])
    state.setdefault("unmatched_trade_ids", [])
    events = _entry_events()
    updates, unmatched = 0, 0
    for trade in doc.get("closed_trades", []):
        if trade.get("source_group") != "bot_v3":
            continue
        tid = str(trade.get("id") or "")
        if not tid or tid in state["learned_trade_ids"]:
            continue
        event = _match_event(trade, events)
        if event is None:
            if tid not in state["unmatched_trade_ids"]:
                state["unmatched_trade_ids"].append(tid)
            unmatched += 1
            continue
        margin = float(trade.get("entry_margin") or trade.get("margin") or 0)
        net = float(trade.get("net_after_reported_fees_sats") or 0)
        if margin <= 0:
            continue
        # Target is net return on committed margin, bounded to [-1,1].
        target = _tanh((net / margin) * 5.0)
        sample = {"id": tid, "x": _features(trade, event), "y": target,
                  "net_sats": net, "margin_sats": margin,
                  "side": trade.get("side"), "filled_at": trade.get("filled_at")}
        state["replay"].append(sample)
        state["replay"] = state["replay"][-MAX_REPLAY:]
        # Replay all known examples at low learning rate to reduce catastrophic forgetting.
        model = state["model"]
        for _ in range(3):
            for item in state["replay"]:
                _adam_update(model, item["x"], item["y"])
        state["learned_trade_ids"].append(tid)
        updates += 1
    n = len(state["learned_trade_ids"])
    predictions_enabled = n >= MIN_SAMPLES
    state["status"] = "SHADOW_PREDICTION_READY" if predictions_enabled else "LEARNING_WARMUP"
    state["updated_at"] = datetime.now(timezone.utc).isoformat()
    state["summary"] = {
        "matched_bot_trades": n, "new_updates_this_sync": updates,
        "unmatched_bot_trades": len(state["unmatched_trade_ids"]),
        "replay_samples": len(state["replay"]), "minimum_samples_for_prediction": MIN_SAMPLES,
        "predictions_enabled": predictions_enabled,
        "mean_net_sats": round(sum(x["net_sats"] for x in state["replay"]) / max(1, len(state["replay"])), 2),
        "policy": "online MLP regression on net return/margin; bot trades only; shadow-only"
    }
    _save(state)
    latest = None
    if state["replay"]:
        x = state["replay"][-1]["x"]
        _, pred = _forward(state["model"], x)
        latest = round(pred, 4) if predictions_enabled else None
    return {"status": state["status"], **state["summary"], "latest_sample_prediction": latest}