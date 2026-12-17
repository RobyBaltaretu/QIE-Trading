# QIE local paper operator console

Install the free stream dependency in an isolated Python environment:

```powershell
py -3 -m pip install -r requirements-paper.txt
```

Store Alpaca Paper credentials using Windows user-scoped DPAPI encryption:

```powershell
py -3 qie-paper/operator_cli.py credentials-set
```

When the keys are supplied by an approved secret-injection mechanism, import
them without placing either value in command history:

```powershell
py -3 qie-paper/operator_cli.py credentials-import-environment
```

The import reads only `ALPACA_API_KEY_ID` and `ALPACA_API_SECRET_KEY`. Never
paste either value into chat, a command argument, Git, logs or Central Brain.

The encrypted file is outside the repository under `%LOCALAPPDATA%\QIE`.
Neither the command nor the dashboard prints the credentials.

## Empirical bar-availability collection

Availability evidence must be collected prospectively while the market is
open; a historical bar that is already present cannot prove its first
availability time. The watcher schedules the next completed five-minute bar,
records the absent/present response hashes in the local SQLite store, and can
be left running across sessions:

```powershell
py -3 qie-research/operator_cli.py availability-watch --symbol SPY --symbol AAPL --symbol MSFT --symbol NVDA --symbol QQQ --bars 4
py -3 qie-research/operator_cli.py availability-status --finalize
```

The watcher performs GET requests only. It polls the requested symbols in
parallel for each bar boundary, so five symbols times four bars records 20
observations in roughly one bar window. Repeat across five sessions to reach
the policy minimum of 100 observations and five distinct session dates. It
never submits, cancels, or changes paper orders. Stop it with Ctrl+C;
observations already committed remain durable and can be resumed later.

Recovery and safety commands:

```powershell
py -3 qie-paper/operator_cli.py recover
py -3 qie-paper/operator_cli.py cancel-unfilled --intent-id INTENT_ID
py -3 qie-paper/operator_cli.py kill-switch --reason "operator safety stop"
```

`recover` performs GET-only reconciliation of unknown submissions and nested
brackets. `cancel-unfilled` can cancel only an exact OMS-owned entry that is
acknowledged and has zero fills. A process lock prevents concurrent dashboard,
recovery, cancellation or kill-switch mutation. Broker clock drift over five
seconds blocks snapshot parsing and therefore preflight.

Validate the paper account with GET requests only (SPY is the default probe):

```powershell
py -3 qie-paper/operator_cli.py alpaca-validate-readonly --symbol SPY
```

This command runs in `RESEARCH_ONLY`, with owner execution authorization false.
It queries only account, clock, open orders, positions and the named assets,
then prints a redacted evidence hash. It cannot submit or cancel an order.

Capture a historical IEX research bundle after credentials are configured:

```powershell
py -3 qie-research/operator_cli.py fetch-historical-unverified `
  --symbol SPY --start 2026-01-01T00:00:00Z --end 2026-11-01T00:00:00Z
```

Raw pages and manifests are hash-bound under `%LOCALAPPDATA%\QIE\datasets`.
This command deliberately labels the bundle `RESEARCH_DATASET_ONLY` and
`certification_eligible=false`; it cannot manufacture empirical availability
evidence or a quantitative gate pass.

Inspect the fail-closed runtime state:

```powershell
py -3 qie-paper/operator_cli.py status
```

Start the local read-only dashboard:

```powershell
py -3 qie-paper/operator_cli.py dashboard
```

Open `http://127.0.0.1:48765` (or the explicit `--port`). The browser asks for
HTTP Basic credentials: user `qie`, password obtained locally with
`py -3 qie-paper/operator_cli.py operator-access-show`. The server requires
the same operator credential on every page and `/api/*` request, refuses
non-loopback binding, validates the Host header, sends no-store and browser
hardening headers, and rejects secret-like API fields. Do not copy the password
into a URL, log, frontend source file or shared document.

For a QIE-owned remote tunnel, set `QIE_PANEL_HOST` to its exact public DNS name
before starting the dashboard. Cloudflare Access must protect that hostname;
the QIE process also requires its own Basic credential. Without this setting,
remote Host headers receive HTTP 421. A pre-existing KOGNIT tunnel/service is
not a QIE deployment dependency.

Activate the one-way paper kill switch:

```powershell
py -3 qie-paper/operator_cli.py kill-switch --reason "operator emergency"
```

The CLI cannot clear the kill switch, submit an order or enable live trading.
Clearing a kill switch requires a separate reviewed recovery procedure.

An accepted bracket entry is not considered protected until QIE performs a
read-only `GET /v2/orders/{id}?nested=true` and verifies both exit legs. The
dashboard blocks on `BRACKET_PROTECTION_UNVERIFIED` if the group cannot be
reconciled or either exit leg loses protection.
