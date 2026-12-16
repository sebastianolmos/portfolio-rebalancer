"""Unit and edge-case test suite for the portfolio_rebalancer package."""

from __future__ import annotations

from dataclasses import FrozenInstanceError
from decimal import Decimal

import pytest

from portfolio_rebalancer import OrderSide, Portfolio, Stock, TradeOrder


# ---------------------------------------------------------------------------
# Stock & TradeOrder model contracts
# ---------------------------------------------------------------------------


def test_stock_normalizes_ticker_and_exposes_current_price() -> None:
    stock = Stock("  aapl ", "185.50")

    assert stock.ticker == "AAPL"
    assert stock.current_price() == Decimal("185.50")
    assert "AAPL" in repr(stock)
    assert "185.50" in repr(stock)


def test_stock_can_be_created_without_price_and_receive_it_via_current_price() -> None:
    stock = Stock("meta")

    assert not stock.has_price
    assert "None" in repr(stock)
    with pytest.raises(ValueError, match="No current price available"):
        stock.current_price()

    received = stock.current_price("515.75")
    assert received == Decimal("515.75")
    assert stock.has_price
    assert stock.current_price() == Decimal("515.75")


def test_stock_equality_and_hash_depend_only_on_normalized_ticker() -> None:
    s1 = Stock("meta", "500")
    s2 = Stock("META", "525")
    s3 = Stock("AAPL", "200")

    assert s1 == s2
    assert hash(s1) == hash(s2)
    assert s1 != s3
    assert s1 != "META"


def test_stock_current_price_receives_new_price_and_updates_portfolio_dynamically() -> None:
    meta = Stock("META", "500")
    aapl = Stock("AAPL", "200")
    portfolio = Portfolio(
        holdings={meta: 1, aapl: 2},  # 500 + 400 = 900
        target_allocation={meta: "0.50", aapl: "0.50"},
    )

    assert portfolio.total_value == Decimal("900")

    # Receive new AAPL price ($250) -> holdings become 500 META + 500 AAPL = 1000 (50/50)
    assert aapl.current_price("250") == Decimal("250")

    assert aapl.current_price() == Decimal("250")
    assert portfolio.total_value == Decimal("1000")
    assert portfolio.rebalance() == []


@pytest.mark.parametrize("bad_ticker", ["", "   ", "\t\n"])
def test_stock_rejects_empty_ticker(bad_ticker: str) -> None:
    with pytest.raises(ValueError, match="non-empty"):
        Stock(bad_ticker, "100")


def test_stock_rejects_non_string_ticker() -> None:
    with pytest.raises(TypeError, match="ticker"):
        Stock(123, "100")  # type: ignore[arg-type]


@pytest.mark.parametrize("bad_price", [0, "0", "0.00", -10, "-0.01", "abc", "NaN", "Infinity", "-Infinity"])
def test_stock_rejects_non_positive_or_invalid_decimal_prices(bad_price: int | str) -> None:
    with pytest.raises(ValueError):
        Stock("AAPL", bad_price)

    stock = Stock("AAPL", "100")
    with pytest.raises(ValueError):
        stock.current_price(bad_price)


@pytest.mark.parametrize("bad_type_price", [100.0, 0.5, True, False, [100]])
def test_stock_rejects_float_bool_and_invalid_type_prices(bad_type_price: object) -> None:
    with pytest.raises(TypeError):
        Stock("AAPL", bad_type_price)  # type: ignore[arg-type]

    stock = Stock("AAPL", "100")
    with pytest.raises(TypeError):
        stock.current_price(bad_type_price)  # type: ignore[arg-type]


def test_trade_order_is_immutable_and_validates_fields() -> None:
    order = TradeOrder(
        ticker=" aapl ",
        side=OrderSide.BUY,
        shares=Decimal("2.5"),
        amount=Decimal("500.00"),
    )

    assert order.ticker == "AAPL"
    assert order.side == OrderSide.BUY
    assert order.side == "BUY"

    with pytest.raises(FrozenInstanceError):
        order.shares = Decimal("3")  # type: ignore[misc]

    with pytest.raises(ValueError, match="shares"):
        TradeOrder("AAPL", OrderSide.BUY, Decimal("0"), Decimal("100"))

    with pytest.raises(ValueError, match="amount"):
        TradeOrder("AAPL", OrderSide.SELL, Decimal("1"), Decimal("-10"))

    with pytest.raises(TypeError, match="OrderSide"):
        TradeOrder("AAPL", "BUY", Decimal("1"), Decimal("100"))  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# Functional Portfolio.rebalance() scenarios
# ---------------------------------------------------------------------------


def test_rebalance_happy_path_40_meta_60_aapl() -> None:
    meta = Stock("META", "500")
    aapl = Stock("AAPL", "200")

    # Current value: META = 3 * 500 = 1500 (75%), AAPL = 2.5 * 200 = 500 (25%), Total = 2000
    # Target value:  META = 40% of 2000 = 800 (-700 -> SELL 1.4 shares)
    #                AAPL = 60% of 2000 = 1200 (+700 -> BUY 3.5 shares)
    portfolio = Portfolio(
        holdings={meta: "3", aapl: "2.5"},
        target_allocation={meta: "0.40", aapl: "0.60"},
    )

    assert portfolio.total_value == Decimal("2000.0")
    assert portfolio.current_allocation() == {
        "META": Decimal("0.75"),
        "AAPL": Decimal("0.25"),
    }

    orders = portfolio.rebalance()

    assert orders == [
        TradeOrder(
            ticker="META",
            side=OrderSide.SELL,
            shares=Decimal("1.4"),
            amount=Decimal("700"),
        ),
        TradeOrder(
            ticker="AAPL",
            side=OrderSide.BUY,
            shares=Decimal("3.5"),
            amount=Decimal("700"),
        ),
    ]


def test_rebalance_liquidates_holdings_absent_from_target_or_with_zero_weight() -> None:
    meta = Stock("META", "500")
    aapl = Stock("AAPL", "200")
    tsla = Stock("TSLA", "300")  # Absent from target_allocation
    nvda = Stock("NVDA", "3")    # Explicitly 0 weight in target_allocation

    repeating_shares = Decimal("1") / Decimal("3")  # 0.3333333333333333333333333333

    portfolio = Portfolio(
        holdings={
            meta: "1",               # $500
            tsla: "1",               # $300 -> full SELL
            nvda: repeating_shares,  # ~$1  -> full SELL with exact held shares
        },
        target_allocation={
            meta: "0.40",
            aapl: "0.60",
            nvda: "0",
        },
    )

    orders = portfolio.rebalance()
    orders_by_ticker = {o.ticker: o for o in orders}

    # TSLA and NVDA must be completely liquidated
    assert orders_by_ticker["TSLA"] == TradeOrder(
        ticker="TSLA",
        side=OrderSide.SELL,
        shares=Decimal("1"),
        amount=Decimal("300"),
    )
    assert orders_by_ticker["NVDA"].side is OrderSide.SELL
    assert orders_by_ticker["NVDA"].shares == repeating_shares

    # All SELL orders must appear before any BUY orders
    sides = [o.side for o in orders]
    first_buy_idx = sides.index(OrderSide.BUY)
    assert all(s is OrderSide.SELL for s in sides[:first_buy_idx])
    assert all(s is OrderSide.BUY for s in sides[first_buy_idx:])


def test_rebalance_buys_new_target_stocks_from_zero_holdings() -> None:
    aapl = Stock("AAPL", "200")
    meta = Stock("META", "500")
    msft = Stock("MSFT", "400")

    # Only holding AAPL ($2000 total); META and MSFT are brand-new target positions
    portfolio = Portfolio(
        holdings={aapl: 10},
        target_allocation={aapl: "0.50", meta: "0.30", msft: "0.20"},
    )

    orders = portfolio.rebalance()

    assert orders == [
        TradeOrder(ticker="AAPL", side=OrderSide.SELL, shares=Decimal("5"), amount=Decimal("1000")),
        TradeOrder(ticker="META", side=OrderSide.BUY, shares=Decimal("1.2"), amount=Decimal("600")),
        TradeOrder(ticker="MSFT", side=OrderSide.BUY, shares=Decimal("1"), amount=Decimal("400")),
    ]


def test_rebalance_returns_empty_list_when_already_balanced() -> None:
    meta = Stock("META", "500")
    aapl = Stock("AAPL", "200")

    # META = 0.8 * 500 = 400 (40%), AAPL = 3 * 200 = 600 (60%)
    portfolio = Portfolio(
        holdings={meta: "0.8", aapl: "3"},
        target_allocation={meta: "0.40", aapl: "0.60"},
    )

    assert portfolio.rebalance() == []


def test_rebalance_ignores_drift_within_min_trade_amount_threshold() -> None:
    meta = Stock("META", "500")
    aapl = Stock("AAPL", "200")

    # Off by $0.005 from 400 / 600 split
    portfolio = Portfolio(
        holdings={meta: "0.80001", aapl: "2.999975"},
        target_allocation={meta: "0.40", aapl: "0.60"},
    )

    assert len(portfolio.rebalance()) == 2
    assert portfolio.rebalance(min_trade_amount="0.01") == []


@pytest.mark.parametrize(
    "empty_holdings",
    [
        {},
        {"META": 0, "AAPL": "0"},
    ],
)
def test_rebalance_zero_value_portfolio_returns_empty_orders(
    empty_holdings: dict[str, int | str],
) -> None:
    stocks = {"META": Stock("META", "500"), "AAPL": Stock("AAPL", "200")}
    holdings = {stocks[k]: v for k, v in empty_holdings.items()}

    portfolio = Portfolio(
        holdings=holdings,
        target_allocation={stocks["META"]: "0.40", stocks["AAPL"]: "0.60"},
    )

    assert portfolio.total_value == Decimal("0")
    assert portfolio.current_allocation() == {}
    assert portfolio.rebalance() == []


def test_rebalance_conserves_total_value_and_reaches_target_with_odd_prices() -> None:
    aapl = Stock("AAPL", "175.57")
    meta = Stock("META", "412.89")
    msft = Stock("MSFT", "333.33")
    goog = Stock("GOOG", "91.13")
    legacy = Stock("IBM", "142.19")

    stocks_by_ticker = {
        s.ticker: s for s in (aapl, meta, msft, goog, legacy)
    }

    initial_holdings: dict[Stock, Decimal] = {
        aapl: Decimal("12.5"),
        meta: Decimal("1.25"),
        legacy: Decimal("7.75"),
    }
    target = {
        aapl: Decimal("0.35"),
        meta: Decimal("0.25"),
        msft: Decimal("0.25"),
        goog: Decimal("0.15"),
    }

    portfolio = Portfolio(holdings=initial_holdings, target_allocation=target)
    orders = portfolio.rebalance()

    total_sells = sum(
        (o.amount for o in orders if o.side is OrderSide.SELL), Decimal("0")
    )
    total_buys = sum(
        (o.amount for o in orders if o.side is OrderSide.BUY), Decimal("0")
    )

    # Exact financial conservation: money raised from SELLs equals money spent on BUYs
    assert total_sells == total_buys

    # Simulate order execution and verify resulting portfolio is balanced
    updated_holdings = dict(portfolio.holdings)
    for order in orders:
        stock = stocks_by_ticker[order.ticker]
        current = updated_holdings.get(stock, Decimal("0"))
        if order.side is OrderSide.BUY:
            updated_holdings[stock] = current + order.shares
        else:
            updated_holdings[stock] = current - order.shares

    post_trade_portfolio = Portfolio(
        holdings=updated_holdings, target_allocation=target
    )
    assert abs(post_trade_portfolio.total_value - portfolio.total_value) < Decimal("1e-20")
    assert post_trade_portfolio.rebalance() == []


def test_rebalance_is_side_effect_free_and_defensively_copied() -> None:
    meta = Stock("META", "500")
    aapl = Stock("AAPL", "200")

    raw_holdings: dict[Stock, Decimal] = {meta: Decimal("2")}
    raw_target: dict[Stock, Decimal] = {meta: Decimal("0.40"), aapl: Decimal("0.60")}

    portfolio = Portfolio(holdings=raw_holdings, target_allocation=raw_target)

    # Mutate external input dicts after construction
    raw_holdings[meta] = Decimal("999")
    raw_target[meta] = Decimal("1.00")

    # Mutate returned property snapshots
    portfolio.holdings[meta] = Decimal("888")
    portfolio.target_allocation[meta] = Decimal("0.10")

    orders = portfolio.rebalance()

    assert portfolio.holdings == {meta: Decimal("2")}
    assert portfolio.target_allocation == {
        meta: Decimal("0.40"),
        aapl: Decimal("0.60"),
    }
    assert len(orders) == 2


def test_rebalance_optional_quantization_uses_half_even_rounding() -> None:
    s1 = Stock("AAA", "3")
    s2 = Stock("BBB", "7")

    # Total = 3 * 10 = 30. Target 50/50 -> $15 each.
    # AAA: current $30 -> target $15 -> SELL $15 (5.000000 shares)
    # BBB: current $0  -> target $15 -> BUY  $15 (15 / 7 = 2.14285714... -> 2.142857 shares)
    portfolio = Portfolio(
        holdings={s1: 10},
        target_allocation={s1: "0.50", s2: "0.50"},
    )

    orders = portfolio.rebalance(
        share_precision="0.000001",
        amount_precision="0.01",
    )

    assert orders == [
        TradeOrder(
            ticker="AAA",
            side=OrderSide.SELL,
            shares=Decimal("5.000000"),
            amount=Decimal("15.00"),
        ),
        TradeOrder(
            ticker="BBB",
            side=OrderSide.BUY,
            shares=Decimal("2.142857"),
            amount=Decimal("15.00"),
        ),
    ]


def test_portfolio_accepts_distinct_stock_instances_when_prices_match() -> None:
    portfolio = Portfolio(
        holdings={Stock("META", "500"): 2},
        target_allocation={Stock("META", "500"): "0.40", Stock("AAPL", "200"): "0.60"},
    )

    assert len(portfolio.rebalance()) == 2


# ---------------------------------------------------------------------------
# Portfolio validation & error handling
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "weights",
    [
        {"META": "0.40", "AAPL": "0.59"},
        {"META": "0.40", "AAPL": "0.61"},
        {"META": "0.25", "AAPL": "0.25"},
        {"META": "0", "AAPL": "0"},
    ],
)
def test_portfolio_rejects_target_weights_not_summing_to_one(
    weights: dict[str, str],
) -> None:
    stocks = {"META": Stock("META", "500"), "AAPL": Stock("AAPL", "200")}
    target = {stocks[k]: v for k, v in weights.items()}

    with pytest.raises(ValueError, match="sum to 1"):
        Portfolio(holdings={}, target_allocation=target)


def test_portfolio_rejects_0_to_100_percentage_scale_weights() -> None:
    meta = Stock("META", "500")
    aapl = Stock("AAPL", "200")

    with pytest.raises(ValueError, match="between 0 and 1"):
        Portfolio(holdings={}, target_allocation={meta: "40", aapl: "60"})


def test_portfolio_rejects_empty_target_allocation() -> None:
    with pytest.raises(ValueError, match="cannot be empty"):
        Portfolio(holdings={}, target_allocation={})


@pytest.mark.parametrize("bad_weight", ["-0.10", "1.10"])
def test_portfolio_rejects_out_of_range_target_weight(bad_weight: str) -> None:
    meta = Stock("META", "500")
    aapl = Stock("AAPL", "200")

    with pytest.raises(ValueError, match="between 0 and 1"):
        Portfolio(
            holdings={},
            target_allocation={meta: bad_weight, aapl: "0.50"},
        )


def test_portfolio_rejects_negative_holding_quantities() -> None:
    meta = Stock("META", "500")

    with pytest.raises(ValueError, match="cannot be negative"):
        Portfolio(holdings={meta: "-0.5"}, target_allocation={meta: "1"})


def test_portfolio_rejects_float_in_holdings_or_target_allocation() -> None:
    meta = Stock("META", "500")
    aapl = Stock("AAPL", "200")

    with pytest.raises(TypeError, match="float"):
        Portfolio(
            holdings={meta: 2.5},  # type: ignore[dict-item]
            target_allocation={meta: "0.40", aapl: "0.60"},
        )

    with pytest.raises(TypeError, match="float"):
        Portfolio(
            holdings={meta: 2},
            target_allocation={meta: 0.40, aapl: 0.60},  # type: ignore[dict-item]
        )


def test_portfolio_rejects_conflicting_prices_for_same_ticker() -> None:
    meta_holding = Stock("META", "500")
    meta_target = Stock("META", "510")
    aapl = Stock("AAPL", "200")

    with pytest.raises(ValueError, match="Conflicting prices"):
        Portfolio(
            holdings={meta_holding: 2},
            target_allocation={meta_target: "0.40", aapl: "0.60"},
        )


def test_portfolio_rebalance_works_after_receiving_deferred_stock_prices() -> None:
    meta = Stock("META")
    aapl = Stock("AAPL")
    portfolio = Portfolio(
        holdings={meta: 2},
        target_allocation={meta: "0.40", aapl: "0.60"},
    )

    with pytest.raises(ValueError, match="No current price available"):
        portfolio.rebalance()

    meta.current_price("500")
    aapl.current_price("200")

    orders = portfolio.rebalance()
    assert orders == [
        TradeOrder(ticker="META", side=OrderSide.SELL, shares=Decimal("1.2"), amount=Decimal("600")),
        TradeOrder(ticker="AAPL", side=OrderSide.BUY, shares=Decimal("3"), amount=Decimal("600")),
    ]


def test_portfolio_rejects_invalid_container_or_key_types() -> None:
    meta = Stock("META", "500")

    with pytest.raises(TypeError, match="Mapping"):
        Portfolio(holdings=[meta], target_allocation={meta: "1"})  # type: ignore[arg-type]

    with pytest.raises(TypeError, match="Mapping"):
        Portfolio(holdings={}, target_allocation=[meta])  # type: ignore[arg-type]

    with pytest.raises(TypeError, match="Stock"):
        Portfolio(holdings={"META": 1}, target_allocation={meta: "1"})  # type: ignore[dict-item]


def test_rebalance_rejects_invalid_threshold_and_precision_quanta() -> None:
    meta = Stock("META", "500")
    portfolio = Portfolio(holdings={meta: 1}, target_allocation={meta: "1"})

    with pytest.raises(ValueError, match="min_trade_amount"):
        portfolio.rebalance(min_trade_amount="-0.01")

    with pytest.raises(ValueError, match="power of 10"):
        portfolio.rebalance(share_precision="0.05")

    with pytest.raises(ValueError, match="power of 10"):
        portfolio.rebalance(amount_precision="0")
