# QIE sizing contract v1

The initial sizing engine converts a sourced point-in-time USD/EUR rate into
the owner-approved EUR 200 risk policy. It emits research quantities only and
has no broker capability.

Sizing is the minimum of:

- remaining per-trade and aggregate open risk;
- remaining gross exposure;
- remaining symbol concentration;
- remaining sector concentration.

Quantity is rounded down to six fractional-share decimals. Unknown portfolio
risk, future or unsourced FX, exhausted loss/drawdown limits, invalid stops,
shorts, paper/live modes and minimum-notional failures all abstain or block.

The output includes the binding limit and FX source hash. It does not include
execution costs in its risk budget yet; the Risk Gateway must reserve the final
cost-aware amount before any future paper authorization. Live remains NO-GO.
