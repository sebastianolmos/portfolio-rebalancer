# Prompts — Portfolio Rebalancer

Prompts que usé por fase para dirigir la implementación con Antigravity manteniendo el control del diseño de dominio, invariantes financieras y casos borde.

---

## Fase 1: Validación de diseño de dominio y casos borde

### Prompt 1.1 — Propuesta de modelo de dominio, firmas e invariantes
> Vamos a implementar un módulo de gestión y rebalanceo de portafolios de inversión en Python puro con `pytest` (Python 3.11+, librería estándar: `decimal.Decimal`, `dataclasses`, `enum.StrEnum`, type hints; sin sobreingeniería ni dependencias externas fuera de `pytest`). Toda nuestra conversación será en español, pero todo el código, docstrings, comentarios, tests y `README.md` deben estar en inglés.
>
> Necesito construir:
> 1. **`Stock`**: clase que represente una acción/instrumento con `ticker: str` normalizado a mayúsculas (`__eq__` y `__hash__` basados en `ticker`) y un método `current_price(last_available_price=None) -> Decimal` que permita recibir/actualizar el último precio disponible (`> 0`) y consultarlo.
> 2. **`OrderSide`**: `StrEnum` con `BUY` y `SELL`.
> 3. **`TradeOrder`** (`@dataclass(frozen=True, slots=True)`): contiene `ticker: str`, `side: OrderSide`, `shares: Decimal` y `amount: Decimal`.
> 4. **`Portfolio`**:
>    - `holdings`: `Mapping[Stock, Decimal | int | str]` con las posiciones actuales (`shares >= 0`, soportando acciones fraccionadas).
>    - `target_allocation`: `Mapping[Stock, Decimal | int | str]` con la distribución objetivo expresada como fracciones decimales en `[0, 1]` que sumen exactamente `Decimal("1")` (ej. `meta: Decimal("0.40")`, `aapl: Decimal("0.60")`).
>    - `rebalance() -> list[TradeOrder]`: método libre de efectos secundarios (no muta `holdings`) que calcula las órdenes `SELL` y `BUY` necesarias para llevar el portafolio actual al `target_allocation`.
>
> Antes de escribir código, revisemos los trade-offs del contrato:
> 1. ¿Qué casos borde o ambigüedades debemos blindar (ej. instancias duplicadas de `Stock` con precios conflictivos, acciones sin precio cargado aún, copias defensivas)?
> 2. ¿Cómo garantizamos la conservación exacta de valor (`sum(SELL.amount) == sum(BUY.amount)`) y evitamos deriva al liquidar el 100% de una posición con decimales periódicos?
> 3. Propón una estrategia limpia de precisión y redondeo opcional con `Decimal`.

### Prompt 1.2 — Cierre de decisiones sobre precisión, redondeo y tolerancia
> De acuerdo con el análisis, cerremos estas decisiones de diseño antes de pasar a código:
> - Rechazar explícitamente `float` y `bool` con `TypeError` (aceptando `Decimal`, `int` o `str` numérico finito) para evitar imprecisión binaria silenciosa como `Decimal(0.1)`.
> - Usar objetos `Stock` directamente como claves tanto en `holdings` como en `target_allocation`, validando que no existan precios contradictorios para un mismo `ticker`.
> - Mantener la precisión completa de `Decimal` (28 dígitos) en cálculos intermedios y por defecto en la salida (garantizando `sum(SELL.amount) == sum(BUY.amount)`), ofreciendo parámetros opcionales `share_precision` y `amount_precision` (potencias positivas de 10 con redondeo bancario `ROUND_HALF_EVEN`) más `min_trade_amount = Decimal("1e-8")` para filtrar diferencias residuales irrelevantes.
> - Ordenar la salida de `rebalance()` de forma determinista: primero órdenes `SELL` (para financiar compras) y luego `BUY`, desempatando alfabéticamente por `ticker`.
> - Si `total_value == 0`, `current_allocation()` retorna `{}` y `rebalance()` retorna `[]`.
>
> Confírmame la estructura final de archivos (`pyproject.toml`, `portfolio_rebalancer/models.py`, `portfolio_rebalancer/portfolio.py`, `portfolio_rebalancer/__init__.py`) y las firmas exactas con type hints antes de implementar la Fase 2.

---

## Fase 2: Implementación del núcleo

### Prompt 2.1 — Implementación de `models.py`, `portfolio.py` y API pública
> Confirmado el diseño, implementa el núcleo del paquete siguiendo exactamente el contrato acordado:
> - Código idiomático en Python 3.11+, 100% en inglés, con type hints estrictos y docstrings concisos explicando las decisiones clave (`Stock.current_price`, uso estricto de `Decimal`, soporte de acciones fraccionadas, copias defensivas y `rebalance()` sin efectos secundarios).
> - En liquidaciones totales (`target_weight == 0`), usar directamente `current_shares` y `current_value` para evitar cualquier deriva de división en decimales periódicos.
> - Validaciones tempranas con `TypeError` y `ValueError`:
>   - `ticker` vacío o no `str`; precios `<= 0`, no finitos (`NaN`, `Infinity`) o acciones sin precio disponible al calcular valor/rebalancear.
>   - `holdings` con cantidades `< 0`.
>   - `target_allocation` vacía, pesos fuera de `[0, 1]` (incluyendo escala `0..100`) o suma distinta de `Decimal("1")`.
>   - Dos instancias distintas de `Stock` para el mismo `ticker` con precios diferentes entre `holdings` y `target_allocation`.
>   - `min_trade_amount < 0` o `share_precision` / `amount_precision` que no sean potencias positivas de 10.

---

## Fase 3: Batería de tests unitarios e invariantes financieras

### Prompt 3.1 — Suite de pruebas en `pytest`
> Crea un entorno virtual `.venv` y escribe la suite completa en `tests/test_portfolio.py` con `pytest`, verificando tanto los contratos de dominio como las invariantes financieras:
> 1. **Contratos de `Stock` y `TradeOrder`:** normalización de `ticker`, igualdad/hash por `ticker`, recepción diferida y actualización dinámica de precios mediante `stock.current_price(new_price)`, inmutabilidad de `TradeOrder` (`FrozenInstanceError`) y rechazo de entradas inválidas.
> 2. **Caso feliz desbalanceado (40% META / 60% AAPL):** verifica orden `SELL` antes de `BUY`, `shares` fraccionadas exactas y `amount`.
> 3. **Liquidación total:** acción en `holdings` ausente en `target_allocation` (o con peso `"0"`, incluyendo cantidades periódicas como `Decimal("1") / Decimal("3")`) genera orden `SELL` por el 100% exacto de sus acciones.
> 4. **Compra desde cero:** acciones nuevas en `target_allocation` sin posición previa en `holdings` generan las órdenes `BUY` esperadas.
> 5. **Portafolio ya balanceado y umbral `min_trade_amount`:** `rebalance()` retorna `[]`.
> 6. **Portafolio vacío o con `0` acciones (`total_value == 0`):** `current_allocation()` retorna `{}` y `rebalance()` retorna `[]` sin división por cero.
> 7. **Conservación exacta de valor con precios no divisibles:** verifica `sum(SELL.amount) == sum(BUY.amount)` y que, al simular la ejecución de las órdenes retornadas, el portafolio resultante queda balanceado (`rebalance() == []`).
> 8. **Sin efectos secundarios y cuantización opcional:** mutar diccionarios externos o las propiedades `portfolio.holdings` / `portfolio.target_allocation` no altera el estado interno; verifica también `share_precision` y `amount_precision` con `ROUND_HALF_EVEN`.
> 9. **Validaciones de error:** pesos que no suman `1`, escala `0..100`, `target_allocation` vacía, pesos fuera de rango, `holdings` negativas, `float`/`bool`, precios conflictivos por `ticker`, acciones sin precio recibido y parámetros inválidos en `rebalance()`.

---

## Fase 4: Revisión crítica y documentación

### Prompt 4.1 — Verificación contra el enunciado original y documentación en `README.md`
> Revisa toda la implementación frente al enunciado original (asegurando que `Stock.current_price` cumpla literalmente con recibir/retornar el último precio disponible, que no existan fugas de `float` ni mutabilidad accidental y que toda la suite `pytest` pase en verde) y completa `README.md` en inglés de forma clara y concisa:
> 1. **Design Decisions & Assumptions** (`Decimal` estricto, pesos en `[0, 1]` que suman `1`, acciones fraccionadas y conservación `SELL == BUY`, cuantización opcional, `rebalance()` sin efectos secundarios con `SELL` antes de `BUY`, `Stock.current_price` dinámico y supuestos de alcance).
> 2. **Project Structure** y **Requirements**.
> 3. **Usage** con un ejemplo ejecutable cuya salida coincida exactamente con la ejecución real (incluyendo ejemplo opcional con `share_precision` / `amount_precision`).
> 4. **Setup & Running Tests** (`.venv` + `pytest -v`).
> 5. **AI / LLM Usage** resumiendo de forma muy concisa el trabajo colaborativo por fases con Antigravity bajo mi revisión y verificación, enlazando a `docs/LLM_prompts.md`.
