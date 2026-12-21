# QIE sizing v2: prospective loss budgets

Status: research risk floor, not paper authorization or a certified tail model.
Replaces the budget semantics of `sizing-v1`. The EUR 500 policy (ADR-0006) retains EUR 1
per trade, EUR 2 open, EUR 3 daily, EUR 6 weekly, EUR 10 drawdown pause and
EUR 20 hard stop.

Before granting a new long position, sizing takes the smallest remaining
budget across per-trade risk, open risk, daily loss, weekly loss, drawdown
pause and hard stop. Every cumulative horizon subtracts both realized loss or
drawdown and currently open risk. A budget that cannot cover a five-cent
round-trip cost floor returns `NO_TRADE`. The estimated reserved risk is
rounded **up** to the next euro cent and consists of stop distance converted
with the sourced FX rate, a provisional gap cushion equal to the greater of
25% of stop risk or two USD ticks per share, and the five-cent cost floor.
Risk limits apply to that reserved amount; gross, symbol and sector exposure
limits apply separately to converted notional.

These are conservative *minimum reserves*, not guarantees that a halt or gap
cannot exceed the EUR 1 loss budget. The buffer is not calibrated to a
symbol's observed spread, quote size, slippage or gap distribution. B1 and
QIE-AUD-605 require measured quotes, per-order costs and historical gap
stress before any strategy certification; a trade exceeding those bounds must
abstain. The paper order path remains closed.

The loss ledger uses the New York calendar date for daily and weekly
accounting. A settlement's supplied session date must match its timestamp in
New York, including daylight-saving transitions. On Windows this uses the
post-2007 US DST rule already used by `qie-research/market_clock.py`, because
the standard library's IANA zone database is absent locally and adding a
dependency requires an ADR. E2 should centralize that time conversion.

## FX validation

Sourced USD-to-EUR rates must have been available at decision time, have an
event age strictly below 96 hours and fall within the conservative sanity
band 0.5–1.5 EUR per USD. `ecb_fx.rate_at` applies the same age and band;
readiness expires FX evidence at event time plus 96 hours. Missing or expired
FX appears as a separate blocked gate in the panel. Sizing also caps a new
symbol at USD 150 notional even if a rate near the lower band would make the
EUR 150 concentration limit appear to permit more. The band and USD cap are
safety bounds, not statements about a market-clearing exchange rate. The ECB
reference remains nontransactional; ADR-018 and broker-specific FX treatment
are pending.

Whole-share sizing caps quantity at one even if a caller omits or raises the cap. Fractional research estimates cannot be released to paper.

## QIE-AUD-606 / comprobacion independiente

La tarjeta y la entrega al OMS incluyen eur_per_usd y fx_source_hash del sizing validado.
Para una accion, ambos recalculan el nocional en centimos EUR (HALF_UP) y el riesgo
(CEILING del stop mas el mayor entre 25 % del stop y dos ticks, mas 5 centimos de costes).
Una diferencia de un centimo bloquea la entrada. El hash identifica la fuente, su
autenticidad y vigencia se verifican por separado antes de la autorizacion operativa.

## B4. Selección previa de investigación

universe.select aplica el máximo absoluto de 150 USD antes de ordenar por
liquidez. select_at_open exige además evidencia del mismo día UTC ya observada
y tipo BCE válido en la apertura. El máximo para una acción es el menor entre
150 USD y 150 EUR (ADR-0010) divididos por los EUR por USD, redondeado hacia abajo al
centavo. La selección de apertura vincula el límite EUR en céntimos al hash de política. El hash incorpora el tipo mediante su fuente, la hora y los datos
de los excluidos. PRICE_MAX y RANK_LIMIT se registran por separado.
Una selección no garantiza que el riesgo admita la operación. La selección por sesión se
recalcula en el replay. ADR-0007 y ADR-0009 mantienen una acción entera.
Antes del redondeo, el nocional exacto debe caber en el límite EUR.
