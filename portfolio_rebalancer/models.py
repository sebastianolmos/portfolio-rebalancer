"""Core domain models and strict Decimal conversion helpers."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from enum import StrEnum
from typing import TypeAlias

DecimalInput: TypeAlias = Decimal | int | str

ZERO = Decimal("0")
ONE = Decimal("1")


def to_decimal(value: DecimalInput, field_name: str) -> Decimal:
    """Convert a supported numeric input into a finite ``Decimal``.

    Explicitly rejects ``float`` and ``bool`` to prevent silent binary
    floating-point inaccuracies or accidental boolean coercion.
    """
    if isinstance(value, (bool, float)):
        raise TypeError(
            f"{field_name} must be a Decimal, int, or numeric string, "
            f"got {type(value).__name__}."
        )
    if not isinstance(value, (Decimal, int, str)):
        raise TypeError(
            f"{field_name} must be a Decimal, int, or numeric string, "
            f"got {type(value).__name__}."
        )

    try:
        parsed = value if isinstance(value, Decimal) else Decimal(value)
    except InvalidOperation as exc:
        raise ValueError(
            f"{field_name} could not be parsed as a valid Decimal: {value!r}."
        ) from exc

    if not parsed.is_finite():
        raise ValueError(f"{field_name} must be a finite number, got {value!r}.")

    return parsed


def normalize_ticker(ticker: str) -> str:
    """Validate and normalize a stock ticker symbol to uppercase."""
    if not isinstance(ticker, str):
        raise TypeError(f"ticker must be a str, got {type(ticker).__name__}.")
    cleaned = ticker.strip().upper()
    if not cleaned:
        raise ValueError("ticker must be a non-empty string.")
    return cleaned


class Stock:
    """Represents a tradable stock/instrument and its latest available price.

    Equality and hashing are defined solely by the normalized ``ticker`` so
    ``Stock`` instances can serve as stable dictionary keys even when market
    prices change over time.
    """

    __slots__ = ("_ticker", "_price")

    def __init__(self, ticker: str, price: DecimalInput) -> None:
        self._ticker = normalize_ticker(ticker)
        self._price = self._validate_price(price)

    @staticmethod
    def _validate_price(price: DecimalInput) -> Decimal:
        parsed = to_decimal(price, "price")
        if parsed <= ZERO:
            raise ValueError(f"Stock price must be strictly positive, got {parsed}.")
        return parsed

    @property
    def ticker(self) -> str:
        """Normalized uppercase ticker symbol."""
        return self._ticker

    @property
    def current_price(self) -> Decimal:
        """Return the last available price for this stock."""
        return self._price

    def update_price(self, new_price: DecimalInput) -> None:
        """Update the latest available price for this stock."""
        self._price = self._validate_price(new_price)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Stock):
            return NotImplemented
        return self._ticker == other._ticker

    def __hash__(self) -> int:
        return hash(self._ticker)

    def __repr__(self) -> str:
        return f"Stock(ticker={self._ticker!r}, current_price={str(self._price)!r})"


class OrderSide(StrEnum):
    """Trade direction for a rebalance order."""

    BUY = "BUY"
    SELL = "SELL"


@dataclass(frozen=True, slots=True)
class TradeOrder:
    """Immutable instruction to buy or sell shares of a stock during rebalancing."""

    ticker: str
    side: OrderSide
    shares: Decimal
    amount: Decimal

    def __post_init__(self) -> None:
        cleaned_ticker = normalize_ticker(self.ticker)
        if not isinstance(self.side, OrderSide):
            raise TypeError(f"side must be an OrderSide, got {type(self.side).__name__}.")

        parsed_shares = to_decimal(self.shares, "shares")
        parsed_amount = to_decimal(self.amount, "amount")
        if parsed_shares <= ZERO:
            raise ValueError(f"TradeOrder shares must be strictly positive, got {parsed_shares}.")
        if parsed_amount <= ZERO:
            raise ValueError(f"TradeOrder amount must be strictly positive, got {parsed_amount}.")

        object.__setattr__(self, "ticker", cleaned_ticker)
        object.__setattr__(self, "shares", parsed_shares)
        object.__setattr__(self, "amount", parsed_amount)
