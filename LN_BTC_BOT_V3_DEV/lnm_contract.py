"""LN Markets inverse BTC/USD contract math. All monetary outputs are in sats."""
from decimal import Decimal, getcontext
from typing import Literal

getcontext().prec = 28
SAT = Decimal("100000000")
Side = Literal["long", "short"]


def D(value) -> Decimal:
    return value if isinstance(value, Decimal) else Decimal(str(value))


def _side(side: str) -> str:
    s = str(side).lower()
    if s not in ("long", "short"):
        raise ValueError("side must be 'long' or 'short'")
    return s


def inverse_pnl_sats(quantity_usd, entry_price, reference_price, side: Side) -> Decimal:
    """Signed PnL in sats using the LN Markets inverse formula."""
    q, entry, ref = D(quantity_usd), D(entry_price), D(reference_price)
    s = _side(side)
    if q <= 0 or entry <= 0 or ref <= 0:
        raise ValueError("quantity and prices must be positive")
    long_pnl = q * (Decimal(1) / entry - Decimal(1) / ref) * SAT
    return long_pnl if s == "long" else -long_pnl


def sats_to_usd(amount_sats, btc_usd_price) -> Decimal:
    price = D(btc_usd_price)
    if price <= 0:
        raise ValueError("BTC/USD price must be positive")
    return D(amount_sats) * price / SAT


def margin_sats(quantity_usd, entry_price, leverage) -> Decimal:
    q, entry, lev = D(quantity_usd), D(entry_price), D(leverage)
    if q <= 0 or entry <= 0 or lev < 1:
        raise ValueError("quantity/price must be positive and leverage >= 1")
    return q / entry / lev * SAT


def liquidation_price(quantity_usd, entry_price, trading_margin_sats, side: Side,
                      closing_fee_rate=0) -> Decimal:
    """Theoretical isolated liquidation level per LN Markets contract docs.

    Maintenance fee reserves are separate from trading margin and therefore
    do not alter the liquidation level. closing_fee_rate is accepted only for
    backward compatibility and intentionally does not affect this calculation.
    """
    q, entry, margin = D(quantity_usd), D(entry_price), D(trading_margin_sats)
    s = _side(side)
    if q <= 0 or entry <= 0 or margin <= 0:
        raise ValueError("invalid quantity, entry or margin")
    q_over_entry = q / entry
    margin_btc = margin / SAT
    if s == "long":
        denominator = margin_btc + q_over_entry
        return q / denominator
    denominator = q_over_entry - margin_btc
    if denominator <= 0:
        raise ValueError("short liquidation price is undefined for supplied margin")
    return q / denominator


def opening_fee_sats(quantity_usd, entry_price, fee_rate) -> Decimal:
    """Opening fee reserve/charge: quantity / entry price * tier fee."""
    return trading_fee_sats(quantity_usd, entry_price, fee_rate)


def closing_fee_sats(quantity_usd, initial_liquidation_price, fee_rate) -> Decimal:
    """Closing fee reserve/charge uses INITIAL liquidation price, not exit."""
    return trading_fee_sats(quantity_usd, initial_liquidation_price, fee_rate)


def funding_cashflow_sats(quantity_usd, mark_price, funding_rate, side: Side) -> Decimal:
    """Signed funding cash flow: positive = credited, negative = paid."""
    q, price, rate = D(quantity_usd), D(mark_price), D(funding_rate)
    s = _side(side)
    if q <= 0 or price <= 0:
        raise ValueError("quantity and mark price must be positive")
    magnitude = q / price * rate * SAT
    return -magnitude if s == "long" else magnitude


def trading_fee_sats(quantity_usd, execution_price, fee_rate) -> Decimal:
    """Fee in sats; fee_rate is decimal fraction (0.001 = 0.1%)."""
    q, price, rate = D(quantity_usd), D(execution_price), D(fee_rate)
    if q <= 0 or price <= 0 or rate < 0:
        raise ValueError("invalid quantity, price or fee rate")
    return q / price * rate * SAT