"""Portfolio management and target-allocation rebalancing logic."""

from __future__ import annotations

from collections.abc import Mapping
from decimal import Decimal, ROUND_HALF_EVEN

from .models import ONE, ZERO, DecimalInput, OrderSide, Stock, TradeOrder, to_decimal

DEFAULT_MIN_TRADE_AMOUNT = Decimal("1e-8")


def _validate_quantum(value: DecimalInput, field_name: str) -> Decimal:
    """Validate a decimal quantization step (e.g. ``Decimal('0.01')``)."""
    quantum = to_decimal(value, field_name)
    if quantum <= ZERO or quantum.normalize().as_tuple().digits != (1,):
        raise ValueError(
            f"{field_name} must be a positive power of 10 "
            f"(e.g. Decimal('0.01')), got {quantum}."
        )
    return quantum


class Portfolio:
    """Investment portfolio holding stock positions and a target asset allocation.

    ``Portfolio`` computes total valuation, current weights, and the buy/sell
    orders needed to align holdings with the target allocation without mutating
    internal state.
    """

    def __init__(
        self,
        holdings: Mapping[Stock, DecimalInput],
        target_allocation: Mapping[Stock, DecimalInput],
    ) -> None:
        if not isinstance(holdings, Mapping):
            raise TypeError(
                f"holdings must be a Mapping, got {type(holdings).__name__}."
            )
        if not isinstance(target_allocation, Mapping):
            raise TypeError(
                "target_allocation must be a Mapping, "
                f"got {type(target_allocation).__name__}."
            )
        if not target_allocation:
            raise ValueError("target_allocation cannot be empty.")

        stocks_by_ticker: dict[str, Stock] = {}

        def register_stock(stock: Stock) -> Stock:
            if not isinstance(stock, Stock):
                raise TypeError(
                    f"Portfolio keys must be Stock instances, got {type(stock).__name__}."
                )
            existing = stocks_by_ticker.get(stock.ticker)
            if existing is not None:
                if existing is not stock:
                    existing_price = existing.current_price() if existing.has_price else None
                    new_price = stock.current_price() if stock.has_price else None
                    if existing_price != new_price:
                        raise ValueError(
                            f"Conflicting prices for stock {stock.ticker!r}: "
                            f"{existing_price} vs {new_price}."
                        )
                return existing
            stocks_by_ticker[stock.ticker] = stock
            return stock

        parsed_holdings: dict[Stock, Decimal] = {}
        for raw_stock, raw_shares in holdings.items():
            stock = register_stock(raw_stock)
            shares = to_decimal(raw_shares, f"holdings[{stock.ticker}]")
            if shares < ZERO:
                raise ValueError(
                    f"Holding quantity for {stock.ticker!r} cannot be negative, got {shares}."
                )
            parsed_holdings[stock] = shares

        parsed_target: dict[Stock, Decimal] = {}
        for raw_stock, raw_weight in target_allocation.items():
            stock = register_stock(raw_stock)
            weight = to_decimal(raw_weight, f"target_allocation[{stock.ticker}]")
            if weight < ZERO or weight > ONE:
                raise ValueError(
                    f"Target weight for {stock.ticker!r} must be between 0 and 1, got {weight}."
                )
            parsed_target[stock] = weight

        total_weight = sum(parsed_target.values(), ZERO)
        if total_weight != ONE:
            raise ValueError(
                f"target_allocation weights must sum to 1, got {total_weight}."
            )

        self._stocks_by_ticker = stocks_by_ticker
        self._holdings = parsed_holdings
        self._target_allocation = parsed_target

    @property
    def holdings(self) -> dict[Stock, Decimal]:
        """Return a defensive copy of current stock holdings (shares per stock)."""
        return dict(self._holdings)

    @property
    def target_allocation(self) -> dict[Stock, Decimal]:
        """Return a defensive copy of target allocation weights."""
        return dict(self._target_allocation)

    @property
    def total_value(self) -> Decimal:
        """Total market value of all current holdings using latest stock prices."""
        return sum(
            (shares * stock.current_price() for stock, shares in self._holdings.items()),
            ZERO,
        )

    def current_allocation(self) -> dict[str, Decimal]:
        """Return current portfolio weight per ticker as fractions in ``[0, 1]``.

        Returns an empty dict when ``total_value == 0``.
        """
        total = self.total_value
        if total == ZERO:
            return {}
        return {
            stock.ticker: (shares * stock.current_price()) / total
            for stock, shares in self._holdings.items()
        }

    def rebalance(
        self,
        *,
        share_precision: DecimalInput | None = None,
        amount_precision: DecimalInput | None = None,
        min_trade_amount: DecimalInput = DEFAULT_MIN_TRADE_AMOUNT,
    ) -> list[TradeOrder]:
        """Calculate trade orders required to reach the target allocation.

        Does not mutate portfolio holdings. By default, full ``Decimal``
        precision is preserved so total ``BUY`` and ``SELL`` amounts balance
        exactly. Optional ``share_precision`` and ``amount_precision`` quanta
        (e.g. ``Decimal('0.000001')`` and ``Decimal('0.01')``) can be supplied
        to round output orders using banker's rounding (``ROUND_HALF_EVEN``).

        Orders are returned deterministically: ``SELL`` orders first (to fund
        purchases), followed by ``BUY`` orders, sorted alphabetically by ticker
        within each side.
        """
        threshold = to_decimal(min_trade_amount, "min_trade_amount")
        if threshold < ZERO:
            raise ValueError(
                f"min_trade_amount cannot be negative, got {threshold}."
            )

        share_quantum = (
            _validate_quantum(share_precision, "share_precision")
            if share_precision is not None
            else None
        )
        amount_quantum = (
            _validate_quantum(amount_precision, "amount_precision")
            if amount_precision is not None
            else None
        )

        total = self.total_value
        if total == ZERO:
            return []

        orders: list[TradeOrder] = []

        for stock in self._stocks_by_ticker.values():
            price = stock.current_price()
            current_shares = self._holdings.get(stock, ZERO)
            current_value = current_shares * price
            target_weight = self._target_allocation.get(stock, ZERO)
            target_value = total * target_weight
            diff_amount = target_value - current_value

            if abs(diff_amount) <= threshold:
                continue

            if diff_amount > ZERO:
                side = OrderSide.BUY
                order_amount = diff_amount
                order_shares = order_amount / price
            else:
                side = OrderSide.SELL
                if target_weight == ZERO:
                    # Full liquidation: use exact held shares to avoid division drift.
                    order_shares = current_shares
                    order_amount = current_value
                else:
                    order_amount = -diff_amount
                    order_shares = order_amount / price

            if share_quantum is not None:
                order_shares = order_shares.quantize(
                    share_quantum, rounding=ROUND_HALF_EVEN
                )
            if amount_quantum is not None:
                order_amount = order_amount.quantize(
                    amount_quantum, rounding=ROUND_HALF_EVEN
                )

            if order_shares <= ZERO or order_amount <= ZERO:
                continue

            orders.append(
                TradeOrder(
                    ticker=stock.ticker,
                    side=side,
                    shares=order_shares,
                    amount=order_amount,
                )
            )

        orders.sort(key=lambda order: (0 if order.side is OrderSide.SELL else 1, order.ticker))
        return orders
