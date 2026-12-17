from datetime import datetime, timezone, timedelta
from types import SimpleNamespace
from q_learning_shadow import ShadowQLearner

def bars(n=50):
    start=datetime(2026,12,1,tzinfo=timezone.utc)
    out=[]
    for i in range(n):
        close=100+i*0.08
        out.append(SimpleNamespace(time=start+timedelta(minutes=i),open=close-.03,
            high=close+.05,low=close-.05,close=close,volume=1))
    return out

def test_shadow_learner_persists_and_does_not_repeat_same_bar(tmp_path):
    learner=ShadowQLearner(tmp_path/"q.json",epsilon=0.0).load()
    first=learner.observe(bars())
    assert first["mode"]=="SHADOW"
    assert (tmp_path/"q.json").exists()
    second=learner.observe(bars())
    assert second["status"]=="UNCHANGED"

def test_shadow_learner_matures_virtual_experience(tmp_path):
    learner=ShadowQLearner(tmp_path/"q.json",epsilon=0.0,horizon=2).load()
    history=bars()
    learner.observe(history)
    history=history+[SimpleNamespace(time=history[-1].time+timedelta(minutes=1),
        open=104.1,high=104.2,low=104.0,close=104.15,volume=1)]
    learner.observe(history)
    history=history+[SimpleNamespace(time=history[-1].time+timedelta(minutes=1),
        open=104.2,high=104.3,low=104.1,close=104.25,volume=1)]
    result=learner.observe(history)
    assert result["updates"] >= 1


def test_historical_replay_trains_and_persists_full_candle_context(tmp_path):
    history = bars(90)
    learner = ShadowQLearner(tmp_path / "q.json", epsilon=0.0).load()
    result = learner.train_historical(history, source="unit-test 1m")

    assert result["status"] == "HISTORICAL_TRAINED"
    assert result["training_bars"] == 90
    assert result["training_timeframe"] == "1m"
    assert result["updates"] > 0
    assert result["q_states"] > 0

    restored = ShadowQLearner(tmp_path / "q.json").load()
    assert restored.status()["updates"] == result["updates"]
    assert restored.status()["training_bars"] == 90


def test_historical_replay_rejects_duplicate_or_out_of_order_candles(tmp_path):
    history = bars(50)
    history[20] = history[19]
    learner = ShadowQLearner(tmp_path / "q.json").load()
    try:
        learner.train_historical(history)
        assert False, "expected non-chronological history to be rejected"
    except ValueError as exc:
        assert "strictly chronological" in str(exc)


def test_live_gate_blocks_until_strategy_has_positive_value_and_enough_samples(tmp_path):
    history = bars(90)
    learner = ShadowQLearner(tmp_path / "q.json", epsilon=0.0).load()
    learner.train_historical(history, source="unit-test 1m")
    decision = learner.authorize_entry(history, {"signal": "LONG"})
    assert not decision["allowed"]
    assert decision["decision"] == "WAIT"


def test_live_gate_only_approves_positive_same_side_strategy_with_sample_floor(tmp_path):
    history = bars(90)
    learner = ShadowQLearner(tmp_path / "q.json", epsilon=0.0).load()
    state = learner._state(history)
    key = state + "|rsi_reversal"
    learner.data["q"][key] = 2.5
    learner.data["counts"][key] = 20
    decision = learner.authorize_entry(history, {"signal": "SHORT"})
    assert decision["allowed"]
    assert decision["decision"] == "SHORT"
    assert decision["selected_strategy"] == "rsi_reversal"
    assert decision["samples"] == 20


def test_shadow_evaluates_every_candidate_with_independent_barriers(tmp_path, monkeypatch):
    import q_learning_shadow as qmod
    learner = ShadowQLearner(tmp_path / "q.json", epsilon=0.0).load()
    history = bars(90)
    monkeypatch.setattr(learner, "_candidates", lambda _: {
        "ema_pullback": "LONG", "ema_momentum": "SHORT"
    })
    monkeypatch.setattr(qmod, "atr", lambda *_: 1.0)
    result = learner.observe(history)
    assert result["evaluated_candidates"] == 2
    assert {x["action"] for x in learner.data["pending"]} == {
        "ema_pullback", "ema_momentum"
    }


def test_shadow_uses_conservative_stop_first_when_both_barriers_hit(tmp_path, monkeypatch):
    import q_learning_shadow as qmod
    learner = ShadowQLearner(tmp_path / "q.json", epsilon=0.0).load()
    history = bars(90)
    monkeypatch.setattr(learner, "_candidates", lambda _: {"ema_pullback": "LONG"})
    monkeypatch.setattr(qmod, "atr", lambda *_: 1.0)
    learner.observe(history)
    last = history[-1]
    both_hit = SimpleNamespace(time=last.time+timedelta(minutes=1),
        open=last.close, high=last.close+3.0, low=last.close-2.0,
        close=last.close, volume=1)
    result = learner.observe(history+[both_hit])
    assert result["matured"][0]["outcome"] == "STOP"
    assert result["matured"][0]["reward_bps"] < 0