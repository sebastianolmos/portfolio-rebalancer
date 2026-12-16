# Portfolio Rebalancer

A lightweight Python module for managing an investment portfolio and calculating the buy/sell orders required to rebalance current holdings toward a target asset allocation.

## Design Decisions
- **Exact arithmetic:** Uses `decimal.Decimal` instead of binary floats to avoid rounding drift in financial calculations.
- **Fractional shares:** Supports fractional share quantities so target allocations can be met without leftover cash drift.
- **Side-effect-free rebalancing:** `Portfolio.rebalance()` returns a list of trade orders (`BUY` / `SELL`) rather than mutating holdings directly, separating order calculation from execution.

## Requirements
- Python 3.11+
- `pytest` (for running the test suite)

## Usage
*(To be completed once the core classes are implemented.)*

## Running Tests
```bash
pytest
```

## AI / LLM Usage
*(Briefly summarize how you used AI tools during design, implementation, and testing, and link or attach the real conversation transcripts.)*