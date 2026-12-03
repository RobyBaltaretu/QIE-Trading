import { useEffect, useState } from "react";

export { MarketReadView, observedSymbols } from "./BrokerChart";

type AuditEvent = {
  sequence: number;
  run_id: string;
  component: string;
  severity: string;
  code: string;
  occurred_at: string;
  event_hash: string;
};
type AuditResult = {
  source: string;
  verified: boolean;
  head_hash: string | null;
  events: AuditEvent[];
  next_before: number | null;
};

export function AuditReadView() {
  const [events, setEvents] = useState<AuditEvent[]>([]);
  const [next, setNext] = useState<number | null>(null);
  const [verified, setVerified] = useState<boolean | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function load(before?: number) {
    setBusy(true);
    try {
      const url = before ? `/api/audit?before=${before}` : "/api/audit";
      const response = await fetch(url, { cache: "no-store" });
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const body = (await response.json()) as AuditResult;
      setEvents((previous) =>
        before ? [...previous, ...body.events] : body.events,
      );
      setNext(body.next_before);
      setVerified(body.verified);
      setError("");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Fuente inaccesible");
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => {
    void load();
  }, []);
  return (
    <section className="card">
      <div className="card-head">
        <h2>Timeline de auditoría paper</h2>
        <span>{verified ? "✓ Cadena verificada" : "Ledger local"}</span>
      </div>
      <div className="card-body">
        {error && (
          <div role="alert" className="notice critical">
            No se pudo verificar el ledger: {error}
          </div>
        )}
        {!events.length && !busy && !error && (
          <div className="empty">
            <span aria-hidden="true">◇</span>
            <strong>Sin eventos de auditoría</strong>
            <p>
              Los eventos aparecerán cuando los componentes paper registren
              actividad.
            </p>
          </div>
        )}
        {!!events.length && (
          <ol className="audit-list">
            {events.map((event) => (
              <li key={event.sequence}>
                <span
                  className={`severity severity-${event.severity.toLowerCase()}`}
                >
                  {event.severity}
                </span>
                <div>
                  <strong>{event.code}</strong>
                  <span>
                    {event.component} ·{" "}
                    {new Date(event.occurred_at).toLocaleString("es-ES")}
                  </span>
                  <code>{event.event_hash.slice(0, 16)}…</code>
                </div>
                <small>#{event.sequence}</small>
              </li>
            ))}
          </ol>
        )}
        {next && (
          <button
            className="secondary-action"
            disabled={busy}
            onClick={() => void load(next)}
          >
            {busy ? "Cargando…" : "Ver eventos anteriores"}
          </button>
        )}
      </div>
    </section>
  );
}
