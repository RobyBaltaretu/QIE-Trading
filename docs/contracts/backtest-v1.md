# QIE backtest contract v1

## Purpose

`qie-research/backtest.py` is a deterministic single-trade execution replay
core. It validates mechanics and cost accounting. Passing its tests does not
show that a strategy is profitable.

## Invariants

- mode is always `RESEARCH_ONLY`;
- initial scope is long-only;
- the plan is hash-bound to its predecision market snapshot;
- execution bars are raw, ordered, contiguous, source-hashed and available by
  the replay dataset cutoff;
- entry occurs only at the first bar starting after a strictly positive signal
  latency, never on the signal-generating bar;
- stop must be below entry and target above entry;
- simultaneous stop and target within one bar resolves stop first;
- a gap through the stop fills at the worse opening price;
- spread, slippage, commissions, regulatory costs and fixed fees are explicit;
- sizing is bounded by both risk budget and maximum notional;
- incomplete paths abstain rather than manufacturing an exit;
- identical inputs produce identical results.

## Cost model

Costs are parameters, not claims about Alpaca or any other broker. The model
records per-side commission, half-spread and slippage in basis points, exit
regulatory basis points and fixed per-order fees. A gross winner may therefore
be a net loser.

Research runs must freeze the cost configuration before holdout evaluation and
include stressed variants. Zero commission never means zero execution cost.

## Known limitations and next work

Version 1 handles one long trade using bar data. It does not yet model:

- portfolio interactions or correlated exposure;
- tick/quote sequence inside a bar;
- queue position, market impact or information leakage;
- partial fills, rejects, cancels or ambiguous broker timeouts;
- borrow, short sales, margin or overnight financing;
- corporate-action transformation beyond requiring raw versioned bars;
- EUR risk-budget conversion into USD sizing inside the replay engine;
- walk-forward folds, purging/embargo or multiple-testing control.

Those omissions prevent strategy certification. They are explicit backlog
items, not silent assumptions.
