# QIE regime baseline v1

The initial detector is an explainable, deterministic baseline. It classifies
upward trend, downward trend, sideways, compression, extreme volatility,
insufficient liquidity or uncertainty from point-in-time observables. A
verified catalyst is an orthogonal flag; an unknown catalyst forces strategy
compatibility to unknown.

Liquidity and extreme-volatility gates override directional labels. Conflicting
observables produce uncertainty and abstention. Long-only strategy compatibility
is explicit: VWAP Pullback requires upward trend, Mean Reversion requires
sideways conditions, and ORB accepts upward trend or compression.

Thresholds are preregistered engineering baselines, not optimized parameters or
financial evidence. QIE-013 remains incomplete until the detector is compared
out of sample with an unfiltered baseline through ablation. Any threshold
change creates a new version and hypothesis.
