from decimal import Decimal
import pytest
from lnm_contract import (
    inverse_pnl_sats, sats_to_usd, margin_sats, liquidation_price,
    funding_cashflow_sats, trading_fee_sats, opening_fee_sats, closing_fee_sats,
)


def test_inverse_pnl_long_matches_contract_formula():
    pnl = inverse_pnl_sats(60, 60000, 60600, "long")
    assert pnl == pytest.approx(Decimal("990.0990099009900990099009901"))


def test_inverse_pnl_short_is_opposite():
    long = inverse_pnl_sats(60, 60000, 60600, "long")
    short = inverse_pnl_sats(60, 60000, 60600, "short")
    assert short == -long


def test_sats_conversion_to_usd():
    sats = inverse_pnl_sats(60, 60000, 60600, "long")
    assert sats_to_usd(sats, 60600) == pytest.approx(Decimal("0.6"))


def test_margin_sats_matches_lnmarkets_example():
    assert margin_sats(60, 60000, 10) == Decimal("10000")


def test_liquidation_long_matches_documented_no_fee_example():
    assert liquidation_price(60, 60000, 10000, "long") == pytest.approx(Decimal("54545.45454545454545454545455"))


def test_liquidation_short_is_above_entry():
    assert liquidation_price(60, 60000, 10000, "short") == pytest.approx(Decimal("66666.66666666666666666666667"))


def test_fee_reserve_does_not_change_liquidation_level():
    long_no_fee = liquidation_price(60, 60000, 10000, "long")
    long_fee = liquidation_price(60, 60000, 10000, "long", "0.001")
    short_no_fee = liquidation_price(60, 60000, 10000, "short")
    short_fee = liquidation_price(60, 60000, 10000, "short", "0.001")
    assert long_fee == long_no_fee
    assert short_fee == short_no_fee


def test_funding_positive_rate_long_pays_short_receives():
    long_flow = funding_cashflow_sats(10000, 60000, "0.0001", "long")
    short_flow = funding_cashflow_sats(10000, 60000, "0.0001", "short")
    assert long_flow == Decimal("-1666.666666666666666666666667")
    assert short_flow == -long_flow


def test_negative_funding_reverses_cashflow():
    assert funding_cashflow_sats(10000, 60000, "-0.0001", "long") > 0
    assert funding_cashflow_sats(10000, 60000, "-0.0001", "short") < 0


def test_fee_example():
    assert trading_fee_sats(60, 60000, "0.001") == Decimal("100")


def test_closing_fee_uses_initial_liquidation_price():
    fee = closing_fee_sats(60, 54545, "0.001")
    assert fee == pytest.approx(Decimal("110.0009166743056192"))
    assert opening_fee_sats(60, 60000, "0.001") == Decimal("100")
