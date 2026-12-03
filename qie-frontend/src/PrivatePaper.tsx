import { useEffect, useState } from "react";

type PrivateReport = {
  captured_at: string;
  source: string;
  account: {
    status: string;
    trading_blocked: boolean;
    account_blocked: boolean;
    buying_power_usd: string;
    cash_usd: string | null;
    equity_usd: string | null;
  };
  market: { regular_open: boolean; next_close: string };
  positions: {
    symbol: string;
    quantity: string;
    avg_entry_price_usd: string | null;
    current_price_usd: string | null;
    market_value_usd: string | null;
    unrealized_pl_usd: string | null;
  }[];
  open_orders: {
    symbol: string;
    side: string;
    status: string;
    quantity: string | null;
    filled_quantity: string | null;
    limit_price_usd: string | null;
    submitted_at: string | null;
  }[];
};

const usd = (value: string | null) =>
  value === null
    ? "—"
    : `$${Number(value).toLocaleString("es-ES", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;

export function PrivatePaper({
  access,
  onAccess,
}: {
  access: string;
  onAccess: (value: string) => void;
}) {
  const [draft, setDraft] = useState("");
  const [report, setReport] = useState<PrivateReport | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    if (!access) {
      setReport(null);
      return;
    }
    let active = true;
    let timer = 0;
    let controller: AbortController | null = null;
    async function read() {
      controller = new AbortController();
      try {
        const response = await fetch("/api/private/account", {
          cache: "no-store",
          headers: { "X-QIE-Operator-Token": access },
          signal: controller.signal,
        });
        if (response.status === 401) {
          if (active) {
            onAccess("");
            setError("Código de acceso incorrecto o revocado.");
          }
          return;
        }
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        const value = (await response.json()) as PrivateReport;
        if (active) {
          setReport(value);
          setError("");
        }
      } catch (reason) {
        if (active) {
          setError(
            reason instanceof Error ? reason.message : "Lectura no disponible",
          );
        }
      } finally {
        if (active) timer = window.setTimeout(read, 60000);
      }
    }
    void read();
    return () => {
      active = false;
      controller?.abort();
      window.clearTimeout(timer);
    };
  }, [access, onAccess]);

  return (
    <div className="private-paper">
      {!access && (
        <form
          className="private-paper-unlock"
          onSubmit={(event) => {
            event.preventDefault();
            if (draft.trim()) {
              onAccess(draft.trim());
              setDraft("");
              setError("");
            }
          }}
        >
          <label htmlFor="operator-access">Código de acceso del operador</label>
          <p>
            Obténlo en el equipo QIE con{" "}
            <code>qie-paper/operator_cli.py operator-access-show</code>. Se
            conserva solo en la memoria de esta pestaña.
          </p>
          <div>
            <input
              id="operator-access"
              type="password"
              autoComplete="off"
              value={draft}
              onChange={(event) => setDraft(event.target.value)}
              placeholder="Pega el código local"
            />
            <button type="submit">Ver cuenta paper</button>
          </div>
        </form>
      )}
      {access && !report && !error && (
        <p>Cargando lectura privada de Alpaca Paper…</p>
      )}
      {error && (
        <p className="private-paper-error" role="alert">
          {error}.{" "}
          {report
            ? "Se conserva la última lectura, ya no vigente."
            : "Reintentando."}
        </p>
      )}
      {report && (
        <>
          <div className="private-paper-metrics">
            <div>
              <span>Poder de compra Alpaca</span>
              <strong>{usd(report.account.buying_power_usd)}</strong>
            </div>
            <div>
              <span>Efectivo Alpaca</span>
              <strong>{usd(report.account.cash_usd)}</strong>
            </div>
            <div>
              <span>Equity Alpaca</span>
              <strong>{usd(report.account.equity_usd)}</strong>
            </div>
          </div>
          <p className="private-paper-note">
            Saldo simulado del broker en USD. El límite operativo de QIE sigue
            siendo su ledger de 200 €. Lectura GET:{" "}
            {new Date(report.captured_at).toLocaleString("es-ES")}.
          </p>
          <h3>Posiciones abiertas ({report.positions.length})</h3>
          {report.positions.length ? (
            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    <th>Símbolo</th>
                    <th className="number">Cantidad</th>
                    <th className="number">Entrada</th>
                    <th className="number">Precio</th>
                    <th className="number">Valor</th>
                    <th className="number">PnL no realizado</th>
                  </tr>
                </thead>
                <tbody>
                  {report.positions.map((position) => (
                    <tr key={position.symbol}>
                      <td>{position.symbol}</td>
                      <td className="number">{position.quantity}</td>
                      <td className="number">
                        {usd(position.avg_entry_price_usd)}
                      </td>
                      <td className="number">
                        {usd(position.current_price_usd)}
                      </td>
                      <td className="number">
                        {usd(position.market_value_usd)}
                      </td>
                      <td className="number">
                        {usd(position.unrealized_pl_usd)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <p>No hay posiciones abiertas en Alpaca Paper.</p>
          )}
          <h3>Órdenes abiertas ({report.open_orders.length})</h3>
          {report.open_orders.length ? (
            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    <th>Símbolo</th>
                    <th>Lado</th>
                    <th>Estado</th>
                    <th className="number">Cantidad</th>
                    <th className="number">Límite</th>
                  </tr>
                </thead>
                <tbody>
                  {report.open_orders.map((order, index) => (
                    <tr key={`${order.symbol}:${index}`}>
                      <td>{order.symbol}</td>
                      <td>{order.side}</td>
                      <td>{order.status}</td>
                      <td className="number">{order.quantity ?? "—"}</td>
                      <td className="number">{usd(order.limit_price_usd)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <p>No hay órdenes abiertas en Alpaca Paper.</p>
          )}
          <button className="secondary-action" onClick={() => onAccess("")}>
            Cerrar lectura privada
          </button>
        </>
      )}
    </div>
  );
}
