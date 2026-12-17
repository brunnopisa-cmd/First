import json
from datetime import datetime, timedelta, timezone
import neural_trade_learner as learner


def test_features_are_entry_context_only_and_bounded():
    trade = {"side": "buy", "entry_price": 50000, "leverage": 20,
             "filled_at": "2026-12-16T10:00:00Z"}
    event = {"signal": "LONG", "mark_price": 50000, "ema9": 50100,
             "ema21": 50000, "rsi14": 65, "atr14": 50}
    x = learner._features(trade, event)
    assert len(x) == learner.FEATURES
    assert all(-3 <= v <= 3 for v in x)


def test_online_update_changes_network_weights():
    model = learner._new_model()
    before = json.dumps(model["w2"])
    learner._adam_update(model, [0.2] * learner.FEATURES, 0.7)
    assert json.dumps(model["w2"]) != before
    assert model["step"] == 1


def test_only_bot_trades_train_and_prediction_waits_for_sample_floor(tmp_path, monkeypatch):
    history, audit, state = tmp_path / "history.json", tmp_path / "audit.jsonl", tmp_path / "model.json"
    now = datetime(2026, 12, 16, tzinfo=timezone.utc)
    trades, events = [], []
    for i in range(30):
        stamp = now + timedelta(minutes=i)
        ts = stamp.isoformat()
        trades.append({"id": f"t{i}", "source_group": "bot_v3", "side": "buy",
                       "entry_price": 50000, "leverage": 10, "entry_margin": 1000,
                       "net_after_reported_fees_sats": 10 if i % 2 else -10,
                       "filled_at": ts})
        events.append({"event": "BAR_EVALUATION", "bar_time": ts, "signal": "LONG",
                       "mark_price": 50000, "ema9": 50010, "ema21": 50000,
                       "rsi14": 55, "atr14": 40})
    trades.append({"id": "manual", "source_group": "manual_user_trade"})
    history.write_text(json.dumps({"closed_trades": trades}), encoding="utf-8")
    audit.write_text("\n".join(json.dumps(e) for e in events), encoding="utf-8")
    monkeypatch.setattr(learner, "HISTORY", history)
    monkeypatch.setattr(learner, "AUDIT", audit)
    monkeypatch.setattr(learner, "STATE", state)
    result = learner.update_from_learning_file()
    assert result["matched_bot_trades"] == 30
    assert result["predictions_enabled"] is True
    assert result["new_updates_this_sync"] == 30
    saved = json.loads(state.read_text(encoding="utf-8"))
    assert "manual" not in saved["learned_trade_ids"]
    assert saved["model"]["step"] > 0


def test_no_entry_event_means_no_training_sample(tmp_path, monkeypatch):
    history, audit, state = tmp_path / "history.json", tmp_path / "audit.jsonl", tmp_path / "model.json"
    history.write_text(json.dumps({"closed_trades": [{
        "id": "no-context", "source_group": "bot_v3", "side": "buy",
        "entry_margin": 100, "net_after_reported_fees_sats": -5,
        "filled_at": "2026-12-16T10:00:00Z"}]}), encoding="utf-8")
    audit.write_text("", encoding="utf-8")
    monkeypatch.setattr(learner, "HISTORY", history)
    monkeypatch.setattr(learner, "AUDIT", audit)
    monkeypatch.setattr(learner, "STATE", state)
    result = learner.update_from_learning_file()
    assert result["matched_bot_trades"] == 0
    assert result["unmatched_bot_trades"] == 1