import pytest
from src.win_lab.data import CandleBar, load_candles, validate_bars

def test_loads_profit_style_csv(tmp_path):
    p=tmp_path/"win.csv"
    p.write_text("timestamp,open,high,low,close,volume,symbol\n2026-11-02 09:00:00,130000,130020,129995,130010,120,WINZ26\n2026-11-02 09:01:00,130010,130030,130000,130025,150,WINZ26\n")
    bars=load_candles(str(p), timezone="America/Sao_Paulo", expected_symbol="WINZ26")
    assert len(bars)==2
    assert bars[0].timestamp.isoformat()=="2026-11-02T09:00:00-03:00"
    assert bars[1].close==130025
    assert bars[0].volume==120

def test_accepts_case_insensitive_headers(tmp_path):
    p=tmp_path/"win.csv"
    p.write_text("DateTime,Open,High,Low,Close\n2026-11-02T09:00:00,130000,130020,129995,130010\n")
    assert len(load_candles(str(p), timezone="America/Sao_Paulo"))==1

@pytest.mark.parametrize("content", [
    "timestamp,open,high,low\n2026-11-02 09:00:00,1,2,0\n",
    "timestamp,open,high,low,close\n2026-11-02 09:00:00,x,2,0,1\n",
    "timestamp,open,high,low,close\n2026-11-02 09:00:00,1,0,2,1\n",
])
def test_rejects_invalid_csv_rows(tmp_path, content):
    p=tmp_path/"bad.csv"; p.write_text(content)
    with pytest.raises(ValueError): load_candles(str(p), timezone="America/Sao_Paulo")

def test_rejects_duplicate_and_out_of_order_timestamps():
    from datetime import datetime, timezone
    bars=[CandleBar(datetime(2026,1,1,tzinfo=timezone.utc),1,2,0,1), CandleBar(datetime(2026,1,1,tzinfo=timezone.utc),1,2,0,1)]
    with pytest.raises(ValueError, match="strictly increasing"): validate_bars(bars)

def test_rejects_mixed_symbols():
    from datetime import datetime, timezone
    bars=[CandleBar(datetime(2026,1,1,tzinfo=timezone.utc),1,2,0,1,symbol="WINJ26"), CandleBar(datetime(2026,1,1,0,1,tzinfo=timezone.utc),1,2,0,1,symbol="WINM26")]
    with pytest.raises(ValueError, match="Mixed symbols"): validate_bars(bars)

def test_rejects_empty_file(tmp_path):
    p=tmp_path/"empty.csv"; p.write_text("")
    with pytest.raises(ValueError, match="empty"): load_candles(str(p), timezone="America/Sao_Paulo")
