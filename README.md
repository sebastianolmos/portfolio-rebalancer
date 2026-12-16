# Portfolio Rebalancer

A lightweight, dependency-free Python domain module for managing an investment portfolio and calculating the `SELL` and `BUY` orders required to align current holdings with a target asset allocation.

## Design Decisions & Assumptions

- **Strict `Decimal` arithmetic:** All prices, share quantities, weights, and monetary amounts use `decimal.Decimal` (accepting `Decimal`, `int`, or numeric `str`). Binary `float` and `bool` inputs are explicitly rejected with `TypeError` to prevent silent floating-point drift.
- **Fractional target weights in `[0, 1]`:** Target allocations are expressed as decimal fractions that must sum strictly to `Decimal("1")` (e.g., `Decimal("0.40")` for 40% META and `Decimal("0.60")` for 60% AAPL).
- **Fractional shares & exact value conservation:** Fractional shares are supported by default so `sum(SELL.amount) == sum(BUY.amount)` holds with zero leftover cash drift. Optional `share_precision` and `amount_precision` quanta (using banker's rounding, `ROUND_HALF_EVEN`) can be passed to `rebalance()` when rounding for broker execution, along with `min_trade_amount` to filter negligible dust trades.
- **Side-effect-free rebalancing:** `Portfolio.rebalance()` never mutates internal holdings; it returns an ordered list of immutable `TradeOrder` instructions (`SELL` orders first to fund purchases, followed by `BUY` orders, sorted alphabetically by ticker within each side).
- **Dynamic latest price (`Stock.current_price`):** Each `Stock` exposes a `stock.current_price(last_available_price=None)` method that receives/updates the last available market price when an argument is passed and returns the latest stored price when called without arguments, dynamically updating `Portfolio.total_value`, `Portfolio.current_allocation()`, and `Portfolio.rebalance()`.
- **Scope assumptions:** No transaction fees, taxes, short positions (`holdings < 0`), or separate external cash balance are modeled; rebalancing redistributes the current invested value of the portfolio (`total_value == 0` yields no orders).

## Project Structure

```text
portfolio-rebalancer/
├── portfolio_rebalancer/
│   ├── __init__.py       # Public exports: Stock, Portfolio, TradeOrder, OrderSide
│   ├── models.py         # Stock, OrderSide, TradeOrder, and strict Decimal validation
│   └── portfolio.py      # Portfolio valuation, allocation inspection, and rebalance()
├── tests/
│   └── test_portfolio.py # Unit tests, financial invariants, and edge-case validations
├── docs/
│   └── LLM_prompts.md    # Prompts used during iterative AI-assisted development
├── pyproject.toml        # Package metadata and pytest configuration
└── README.md
```

## Requirements

- Python 3.11+
- `pytest` (only required to run the test suite)

## Usage

```python
from decimal import Decimal
from portfolio_rebalancer import Portfolio, Stock

# Define stocks and pass/receive their latest available prices
meta = Stock("META", Decimal("500.00"))
aapl = Stock("AAPL")
aapl.current_price(Decimal("200.00"))  # Receives and stores the last available price
tsla = Stock("TSLA", Decimal("300.00"))

# Current holdings:
# - 2 shares of META ($1,000)
# - 1 share of AAPL  ($200)
# - 1 share of TSLA  ($300, not in target -> will be liquidated)
# Total portfolio value = $1,500
portfolio = Portfolio(
    holdings={
        meta: Decimal("2"),
        aapl: Decimal("1"),
        tsla: Decimal("1"),
    },
    target_allocation={
        meta: Decimal("0.40"),  # Target: $600
        aapl: Decimal("0.60"),  # Target: $900
    },
)

print(f"Total value: ${portfolio.total_value}")
# Total value: $1500.00

for order in portfolio.rebalance():
    print(f"{order.side:4} {order.ticker:4} | shares={order.shares} | amount=${order.amount}")
# SELL META | shares=0.80 | amount=$400.0000
# SELL TSLA | shares=1 | amount=$300.00
# BUY  AAPL | shares=3.50 | amount=$700.0000
```

If broker-rounded quantities and currency amounts are desired:

```python
rounded_orders = portfolio.rebalance(
    share_precision=Decimal("0.000001"),
    amount_precision=Decimal("0.01"),
    min_trade_amount=Decimal("0.01"),
)
```

## Setup & Running Tests

Create an isolated virtual environment, install `pytest`, and run the test suite:

```bash
# Create virtual environment
python -m venv .venv

# Activate on Windows (PowerShell)
.\.venv\Scripts\Activate.ps1
# Or on macOS / Linux:
# source .venv/bin/activate

# Install pytest and run tests
pip install pytest
pytest -v
```

## AI / LLM Usage

Google **Antigravity** was used in a human-guided, phase-by-phase workflow where every design choice and code change was reviewed and verified before advancing:

- **Domain design & edge-case validation:** Exploring trade-offs around `Decimal` precision, `Stock` key semantics, and boundary conditions before writing code.
- **Responsible core implementation:** Generating clean, standard-library Python 3.11+ domain models and rebalancing logic under direct human review and verification.
- **Unit testing & financial invariants:** Co-designing the `pytest` suite covering happy paths, full liquidations, new positions, zero-value portfolios, exact value conservation (`SELL == BUY`), and input error handling.
- **Critical review & documentation:** Final quality verification and concise technical documentation.

The prompts used throughout this workflow are documented in [docs/LLM_prompts.md](docs/LLM_prompts.md).
