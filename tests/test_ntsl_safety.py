import re
from pathlib import Path


def test_ntsl_indicator_contains_no_order_routing_calls():
    source = (Path(__file__).resolve().parents[1] / "src" / "Sinalizador_WIN_1m.ntsl").read_text().lower()
    forbidden_calls = [
        r"\bbuyatmarket\s*;", r"\buylimit\s*\(", r"\buystop\s*\(",
        r"\bsellshortatmarket\s*;", r"\bsellshortlimit\s*\(",
        r"\bsellshortstop\s*\(", r"\bsendorder\s*\(",
        r"\bcloseposition\s*;", r"\bcancelpendingorders\s*;",
        r"\breverseposition\s*;", r"\bselltocover\w*\s*\(",
        r"\bbuytocover\w*\s*\(",
    ]
    assert not [pattern for pattern in forbidden_calls if re.search(pattern, source)]
