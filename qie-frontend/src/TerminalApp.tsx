import { useEffect, useMemo, useRef, useState } from "react";
import type { ReactNode } from "react";
import { AuditReadView, MarketReadView, observedSymbols } from "./ReadViews";
import { PrivatePaper } from "./PrivatePaper";
import { FunctionalView } from "./FunctionalViews";

type Route =
  | "overview"
  | "market"
  | "symbol"
  | "opportunities"
  | "recommendation"
  | "risk"
  | "ticket"
  | "orders"
  | "positions"
  | "account"
  | "calendar"
  | "data"
  | "universe"
  | "strategies"
  | "certification"
  | "performance"
  | "health"
  | "audit";
type Order = {
  intent_id: string;
  symbol: string;
  status: string;
  filled_quantity: number;
  bracket_status: string;
  group_id?: string | null;
};
type Status = {
  mode: string;
  readiness: string;
  blockers: string[];
  gates: Record<string, boolean>;
  risk: {
    equity_minor: number;
    daily_loss_minor: number;
    weekly_loss_minor: number;
    drawdown_minor: number;
    kill_switch: boolean;
  };
  limits: Record<string, number>;
  price_ceiling_usd?: number;
  oms: {
    intent_count: number;
    unknown_submission_count: number;
    bracket_issue_count: number;
    states: Order[];
  };
  data: {
    paper_sessions: number;
    paper_sessions_remaining: number;
    audit_events: number;
    stream_ready: boolean;
  };
};
type PaperReport = {
  status: string;
  captured_at: string;
  account_status: string;
  account_blocked: boolean;
  market_open: boolean;
  next_close: string;
  assets: {
    symbol: string;
    active: boolean;
    tradable: boolean;
    asset_class: string;
  }[];
  open_order_count: number;
  broker_position_count: number;
  positions_match: boolean;
  evidence_hash: string;
};
type Paper = {
  available: boolean;
  fresh: boolean;
  age_seconds: number | null;
  last_error_at: string | null;
  report: PaperReport | null;
};
type Evidence = {
  kind: string;
  status: string;
  valid: boolean;
  observed_at: string;
  expires_at: string | null;
  artifact_hash: string;
};
type EvidenceResponse = { source: string; items: Evidence[] };
type ChartSummaryItem = {
  symbol: string;
  bar_count: number;
  last_bar: { close: string; timestamp: string } | null;
};
type ChartSummary = {
  available: boolean;
  feed: string;
  captured_at: string | null;
  items: ChartSummaryItem[];
};
type QuoteItem = {
  symbol: string;
  status: "OBSERVED" | "NO_QUOTE" | "INVALID_QUOTE";
  timestamp?: string;
  bid?: string;
  ask?: string;
  bid_size?: number;
  ask_size?: number;
  spread?: string;
  spread_bps?: string;
  age_seconds?: number;
  fresh?: boolean;
};
type QuoteSnapshot = {
  available: boolean;
  feed: string;
  scope: string;
  captured_at: string | null;
  last_error_at: string | null;
  response_hash?: string;
  items: QuoteItem[];
};
type ResearchProgress = {
  observed_at: string;
  calendar: {
    status: string;
    open_now: boolean;
    session_close: string | null;
    next_open: string | null;
  };
  availability: {
    status: string;
    observation_count: number | null;
    session_count: number | null;
    symbol_count: number | null;
    required_observations: number;
    required_sessions: number;
    model_delay_seconds: number | null;
    by_symbol: { symbol: string; observations: number; sessions: number }[];
  };
  stream: {
    status: string;
    bar_count: number | null;
    open_gap_count: number | null;
    unresolved_gap_count_total: number | null;
    last_event_at: string | null;
  };
  supervisor: { state: string; fresh: boolean; error_class: string | null };
  collector: { state: string; fresh: boolean; error_class: string | null };
};
type Page = { id: Route; title: string; icon: string };
type Group = { label: string; pages: Page[] };

const groups: Group[] = [
  {
    label: "ESPACIO DE TRABAJO",
    pages: [
      { id: "overview", title: "Visión general", icon: "grid" },
      { id: "market", title: "Mercados", icon: "chart" },
      { id: "symbol", title: "Gráfico", icon: "pulse" },
      { id: "opportunities", title: "Oportunidades", icon: "spark" },
    ],
  },
  {
    label: "CARTERA Y EJECUCIÓN",
    pages: [
      { id: "positions", title: "Posiciones", icon: "layers" },
      { id: "orders", title: "Órdenes", icon: "list" },
      { id: "recommendation", title: "Recomendación", icon: "target" },
      { id: "ticket", title: "Ticket paper", icon: "ticket" },
      { id: "risk", title: "Riesgo", icon: "shield" },
      { id: "account", title: "Cuenta", icon: "wallet" },
    ],
  },
  {
    label: "INVESTIGACIÓN",
    pages: [
      { id: "universe", title: "Universo", icon: "orbit" },
      { id: "data", title: "Datos", icon: "database" },
      { id: "strategies", title: "Estrategias", icon: "spark" },
      { id: "certification", title: "Certificación", icon: "check" },
      { id: "performance", title: "Rendimiento", icon: "chart" },
      { id: "calendar", title: "Sesiones", icon: "calendar" },
    ],
  },
  {
    label: "SISTEMA",
    pages: [
      { id: "health", title: "Salud", icon: "pulse" },
      { id: "audit", title: "Auditoría", icon: "list" },
    ],
  },
];
const pages = groups.flatMap((group) => group.pages);
const pageDescriptions: Record<Route, string> = {
  overview:
    "Estado operativo, mercado y riesgo en un único espacio de trabajo.",
  market: "Explora el histórico IEX de cinco activos con procedencia visible.",
  symbol: "Navega velas, volumen y sesiones completas sin perder contexto.",
  opportunities: "Candidatos observados y razones explícitas para abstenerse.",
  positions:
    "Inventario paper, conciliación y posiciones privadas bajo acceso de operador.",
  orders: "Intents del OMS, estados de ejecución y protección bracket.",
  recommendation: "De una hipótesis cuantitativa a una decisión trazable.",
  ticket:
    "Control final de una orden paper; envío bloqueado sin permiso exacto.",
  risk: "Presupuesto de riesgo, límites y estado del kill switch.",
  account: "Separación entre el capital interno QIE y la cuenta Alpaca Paper.",
  universe:
    "Activos habilitados y observados; elegibilidad distinta de oportunidad.",
  data: "Calendario, disponibilidad por símbolo y artefactos con hash verificable.",
  strategies: "Tres hipótesis deterministas pendientes de evidencia real.",
  certification: "Gates de datos, cuantitativos y operativos para paper.",
  performance:
    "Seguimiento de sesiones paper sin resultados financieros inferidos.",
  calendar: "Horario regular, próxima sesión y calendario registrado.",
  health: "Frescura de fuentes, stream, supervisor y barreras de seguridad.",
  audit: "Eventos del ledger paper con cadena de integridad verificable.",
};
const gateNames: Record<string, string> = {
  credentials_ready: "Credenciales paper",
  fx_ready: "FX EUR/USD vigente",
  owner_authorized: "Programa paper autorizado",
  dataset_ready: "Dataset elegible",
  strategy_certified: "Estrategia certificada",
  stream_ready: "Stream de mercado",
  preflight_ready: "Preflight final",
};
const gateOrder = [
  "credentials_ready",
  "fx_ready",
  "owner_authorized",
  "dataset_ready",
  "strategy_certified",
  "stream_ready",
  "preflight_ready",
];
const money = (minor?: number) =>
  minor === undefined
    ? "—"
    : new Intl.NumberFormat("es-ES", {
        style: "currency",
        currency: "EUR",
      }).format(minor / 100);
const dateTime = (value?: string | null) =>
  value
    ? new Date(value).toLocaleString("es-ES", {
        dateStyle: "short",
        timeStyle: "short",
      })
    : "—";

function Icon({ name }: { name: string }) {
  const paths: Record<string, ReactNode> = {
    grid: (
      <>
        <rect x="3" y="3" width="7" height="7" rx="1" />
        <rect x="14" y="3" width="7" height="7" rx="1" />
        <rect x="3" y="14" width="7" height="7" rx="1" />
        <rect x="14" y="14" width="7" height="7" rx="1" />
      </>
    ),
    chart: (
      <>
        <path d="M3 19V5M3 19h18M6 15l4-4 3 2 6-7" />
        <path d="M16 6h3v3" />
      </>
    ),
    pulse: <path d="M2 12h4l3-7 4 14 3-7h6" />,
    spark: (
      <>
        <path d="m12 2 1.8 6.2L20 10l-6.2 1.8L12 18l-1.8-6.2L4 10l6.2-1.8L12 2ZM19 18l.6 1.4L21 20l-1.4.6L19 22l-.6-1.4L17 20l1.4-.6L19 18Z" />
      </>
    ),
    layers: (
      <>
        <rect x="3" y="4" width="18" height="5" rx="1" />
        <rect x="3" y="11" width="18" height="5" rx="1" />
        <path d="M6 20h12" />
      </>
    ),
    list: (
      <>
        <path d="M8 6h13M8 12h13M8 18h13M3 6h1M3 12h1M3 18h1" />
      </>
    ),
    target: (
      <>
        <circle cx="12" cy="12" r="9" />
        <circle cx="12" cy="12" r="5" />
        <circle cx="12" cy="12" r="1" />
      </>
    ),
    ticket: (
      <>
        <path d="M3 6h18v4a2 2 0 0 0 0 4v4H3v-4a2 2 0 0 0 0-4V6Z" />
        <path d="M12 6v12" strokeDasharray="2 2" />
      </>
    ),
    shield: (
      <>
        <path d="M12 2 4 5v6c0 5 3 8 8 11 5-3 8-6 8-11V5l-8-3Z" />
        <path d="m9 12 2 2 4-4" />
      </>
    ),
    wallet: (
      <>
        <rect x="3" y="5" width="18" height="15" rx="2" />
        <path d="M3 8V5a2 2 0 0 1 2-2h13M15 13h6" />
      </>
    ),
    orbit: (
      <>
        <circle cx="12" cy="12" r="3" />
        <ellipse cx="12" cy="12" rx="10" ry="5" transform="rotate(-35 12 12)" />
      </>
    ),
    database: (
      <>
        <ellipse cx="12" cy="5" rx="8" ry="3" />
        <path d="M4 5v14c0 4 16 4 16 0V5M4 12c0 4 16 4 16 0" />
      </>
    ),
    check: (
      <>
        <circle cx="12" cy="12" r="9" />
        <path d="m8 12 3 3 5-6" />
      </>
    ),
    calendar: (
      <>
        <rect x="3" y="5" width="18" height="16" rx="2" />
        <path d="M7 3v4M17 3v4M3 10h18" />
      </>
    ),
  };
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.7"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      {paths[name] || paths.grid}
    </svg>
  );
}

function useRead<T>(url: string, cadence: number) {
  const [value, setValue] = useState<T | null>(null);
  const [error, setError] = useState("");
  const [received, setReceived] = useState<number | null>(null);
  useEffect(() => {
    let active = true,
      timer = 0,
      controller: AbortController | null = null;
    async function read() {
      controller = new AbortController();
      try {
        const response = await fetch(url, {
          cache: "no-store",
          signal: controller.signal,
        });
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        const body = (await response.json()) as T;
        if (active) {
          setValue(body);
          setReceived(Date.now());
          setError("");
        }
      } catch (exc) {
        if (active)
          setError(exc instanceof Error ? exc.message : "Fuente inaccesible");
      } finally {
        if (active)
          timer = window.setTimeout(
            read,
            document.hidden ? cadence * 3 : cadence,
          );
      }
    }
    read();
    return () => {
      active = false;
      controller?.abort();
      window.clearTimeout(timer);
    };
  }, [url, cadence]);
  return { value, error, received };
}

function useWatchBars(enabled: boolean) {
  const [results, setResults] = useState<Record<string, ChartSummaryItem>>({});
  const [error, setError] = useState("");
  useEffect(() => {
    if (!enabled) {
      setError("");
      return;
    }
    let active = true,
      timer = 0,
      controller: AbortController | null = null;
    async function read() {
      controller = new AbortController();
      let cadence = 15000;
      try {
        const response = await fetch("/api/chart-summary", {
          cache: "no-store",
          signal: controller.signal,
        });
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        const body = (await response.json()) as ChartSummary;
        if (active)
          setResults(
            Object.fromEntries(body.items.map((item) => [item.symbol, item])),
          );
        if (active) setError("");
        cadence = body.available ? 60000 : 10000;
      } catch {
        if (active)
          setError(
            "El resumen histórico no responde; se muestra la última lectura.",
          );
      } finally {
        if (active)
          timer = window.setTimeout(
            read,
            document.hidden ? cadence * 3 : cadence,
          );
      }
    }
    void read();
    return () => {
      active = false;
      window.clearTimeout(timer);
      controller?.abort();
    };
  }, [enabled]);
  return { results, error };
}

function Flag({
  ok,
  yes = "Listo",
  no = "Pendiente",
}: {
  ok: boolean;
  yes?: string;
  no?: string;
}) {
  return (
    <span className={`flag ${ok ? "flag-ok" : "flag-wait"}`}>
      <span aria-hidden="true">{ok ? "✓" : "○"}</span>
      {ok ? yes : no}
    </span>
  );
}
function Panel({
  title,
  kicker,
  action,
  children,
  className = "",
}: {
  title: string;
  kicker?: string;
  action?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  return (
    <section className={`panel ${className}`}>
      <div className="panel-heading">
        <div>
          {kicker && <span className="panel-kicker">{kicker}</span>}
          <h2>{title}</h2>
        </div>
        {action}
      </div>
      <div className="panel-content">{children}</div>
    </section>
  );
}
function Empty({ title, detail }: { title: string; detail: string }) {
  return (
    <div className="empty-state">
      <span className="empty-symbol" aria-hidden="true">
        ◇
      </span>
      <strong>{title}</strong>
      <p>{detail}</p>
    </div>
  );
}
function Ring({
  value,
  total,
  label,
}: {
  value: number;
  total: number;
  label: string;
}) {
  const circumference = 2 * Math.PI * 48;
  return (
    <div
      className="ring"
      role="progressbar"
      aria-label={label}
      aria-valuenow={value}
      aria-valuemin={0}
      aria-valuemax={total}
    >
      <svg viewBox="0 0 120 120" aria-hidden="true">
        <defs>
          <linearGradient id="ring-gradient" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0" stopColor="#29ddae" />
            <stop offset="1" stopColor="#35b9ea" />
          </linearGradient>
        </defs>
        <circle className="ring-track" cx="60" cy="60" r="48" />
        <circle
          className="ring-fill"
          cx="60"
          cy="60"
          r="48"
          strokeDasharray={circumference}
          strokeDashoffset={circumference * (1 - value / Math.max(1, total))}
        />
      </svg>
      <span>
        <strong>
          {value}
          <small>/{total}</small>
        </strong>
        <em>{label}</em>
      </span>
    </div>
  );
}
function GateList({ status }: { status: Status }) {
  return (
    <div className="gate-list">
      {gateOrder.map((key) => (
        <div key={key} className="gate-item">
          <span
            className={`gate-dot ${status.gates[key] ? "done" : ""}`}
            aria-hidden="true"
          >
            {status.gates[key] ? "✓" : "·"}
          </span>
          <div>
            <strong>{gateNames[key]}</strong>
            <small>
              {status.gates[key] ? "Superado" : "Requiere evidencia"}
            </small>
          </div>
          <span className="gate-state">
            {status.gates[key] ? "OK" : "PENDIENTE"}
          </span>
        </div>
      ))}
    </div>
  );
}
function OrdersTable({ status }: { status: Status }) {
  return status.oms.states.length ? (
    <div className="table-scroll">
      <table>
        <thead>
          <tr>
            <th>Símbolo</th>
            <th>Estado</th>
            <th className="number">Cantidad</th>
            <th>Protección</th>
            <th>Intent</th>
          </tr>
        </thead>
        <tbody>
          {status.oms.states.map((order) => (
            <tr key={order.intent_id}>
              <th>{order.symbol}</th>
              <td>{order.status}</td>
              <td className="number">{order.filled_quantity}</td>
              <td>{order.bracket_status}</td>
              <td className="hash">{order.intent_id}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  ) : (
    <Empty
      title="No hay órdenes QIE"
      detail="El blotter está vacío. El navegador no envía órdenes; el OMS local exige gates y permiso exacto."
    />
  );
}
function EvidenceTable({ items }: { items: Evidence[] }) {
  return items.length ? (
    <div className="table-scroll">
      <table>
        <thead>
          <tr>
            <th>Artefacto</th>
            <th>Estado</th>
            <th>Vigencia</th>
            <th>Observado</th>
            <th>SHA-256</th>
          </tr>
        </thead>
        <tbody>
          {items.map((item) => (
            <tr key={item.kind}>
              <th>{item.kind}</th>
              <td>{item.status}</td>
              <td>
                <Flag ok={item.valid} yes="Válido" no="No vigente" />
              </td>
              <td>{dateTime(item.observed_at)}</td>
              <td className="hash" title={item.artifact_hash}>
                {item.artifact_hash.slice(0, 12)}…
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  ) : (
    <Empty
      title="Sin artefactos en esta fase"
      detail="El registro de readiness no contiene una evidencia verificable para esta vista."
    />
  );
}

function ResearchProgressPanel({
  progress,
}: {
  progress: ResearchProgress | null;
}) {
  if (!progress)
    return (
      <Empty
        title="Esperando telemetría de investigación"
        detail="El supervisor local publicará el calendario, el stream y las observaciones verificables."
      />
    );
  const availability = progress.availability;
  const slowestSymbol = availability.by_symbol.length
    ? Math.min(...availability.by_symbol.map((row) => row.observations))
    : null;
  const fewestSessions = availability.by_symbol.length
    ? Math.min(...availability.by_symbol.map((row) => row.sessions))
    : null;
  const states: Record<string, string> = {
    WAITING_FOR_CALENDAR: "Esperando calendario",
    WAITING_FOR_SESSION: "Esperando apertura",
    WAITING_FOR_CREDENTIALS: "Esperando credenciales",
    STREAM_ACTIVE: "Stream activo",
    STREAM_RETRY: "Reintentando stream",
    AVAILABILITY_ACTIVE: "Midiendo barras",
    AVAILABILITY_RETRY: "Reintentando medición",
    AVAILABILITY_PAUSED: "Medición pausada",
    NOT_RUNNING: "Sin actividad",
  };
  const availabilityStates: Record<string, string> = {
    NO_OBSERVATIONS: "Sin muestras",
    INSUFFICIENT_EVIDENCE: "Muestra insuficiente",
    EMPIRICALLY_VERIFIED: "Verificada",
    INVALID: "Evidencia inválida",
  };
  return (
    <div className="research-progress">
      <div>
        <span>Disponibilidad de barras · universo</span>
        <strong className="number">
          {slowestSymbol ?? "—"} / {availability.required_observations} por
          símbolo
        </strong>
        <small>
          {fewestSessions ?? "—"} / {availability.required_sessions} sesiones
          por símbolo ·{" "}
          {availabilityStates[availability.status] || availability.status}
        </small>
        <div className="availability-symbols" aria-label="Muestras por símbolo">
          {availability.by_symbol.map((row) => (
            <span key={row.symbol}>
              {row.symbol} <b className="number">{row.observations}</b>
            </span>
          ))}
        </div>
      </div>
      <div>
        <span>Stream IEX autenticado</span>
        <strong>
          {progress.calendar.open_now
            ? progress.stream.status === "HEALTHY"
              ? "Sano"
              : "Sin salud verificada"
            : "En espera de sesión"}
        </strong>
        <small>
          {progress.stream.bar_count ?? "—"} barras ·{" "}
          {progress.stream.open_gap_count ?? "—"} gaps hoy ·{" "}
          {progress.stream.unresolved_gap_count_total ?? "—"} sin resolver en
          ledger
        </small>
      </div>
      <div>
        <span>Próxima sesión regular</span>
        <strong>
          {progress.calendar.open_now
            ? `Abierta hasta ${dateTime(progress.calendar.session_close)}`
            : dateTime(progress.calendar.next_open)}
        </strong>
        <small>Calendario: {progress.calendar.status}</small>
      </div>
      <div>
        <span>Supervisor / capturador</span>
        <strong>
          {states[progress.supervisor.state] || progress.supervisor.state} ·{" "}
          {states[progress.collector.state] || progress.collector.state}
        </strong>
        <small>
          {progress.supervisor.fresh
            ? "Supervisor reciente"
            : "Supervisor sin pulso reciente"}
          {progress.collector.error_class
            ? ` · último error: ${progress.collector.error_class}`
            : ""}
        </small>
      </div>
      <p>
        Estas lecturas no son evidencia de rentabilidad. El historial del
        gráfico y la cuenta de observaciones no activan por sí mismos los gates
        de dataset, estrategia o preflight.
      </p>
    </div>
  );
}
function BrokerStatus({ paper }: { paper: Paper | null }) {
  const report = paper?.fresh ? paper.report : null;
  return (
    <div className="broker-grid">
      <div>
        <span>Cuenta Alpaca Paper</span>
        <strong>{report?.account_status || "Sin lectura vigente"}</strong>
      </div>
      <div>
        <span>Mercado regular US</span>
        <strong>
          {report
            ? report.market_open
              ? "Abierto"
              : "Cerrado"
            : "Sin lectura vigente"}
        </strong>
      </div>
      <div>
        <span>Órdenes abiertas</span>
        <strong className="number">{report?.open_order_count ?? "—"}</strong>
      </div>
      <div>
        <span>Posiciones broker</span>
        <strong className="number">
          {report?.broker_position_count ?? "—"}
        </strong>
      </div>
      <div>
        <span>Conciliación</span>
        <strong>
          {report
            ? report.positions_match
              ? "✓ Correcta"
              : "Revisión necesaria"
            : "Sin lectura vigente"}
        </strong>
      </div>
      <div>
        <span>Último cierre de próxima sesión</span>
        <strong>{dateTime(report?.next_close)}</strong>
      </div>
    </div>
  );
}
function Watchlist({
  paper,
  bars,
  onSymbol,
}: {
  paper: Paper | null;
  bars: Record<string, ChartSummaryItem>;
  onSymbol: (symbol: string) => void;
}) {
  const assets = paper?.fresh ? paper.report?.assets : undefined;
  return (
    <div className="watchlist">
      {observedSymbols.map((symbol) => {
        const asset = assets?.find((a) => a.symbol === symbol),
          series = bars[symbol],
          last = series?.last_bar;
        const close = last ? Number(last.close) : NaN;
        return (
          <button key={symbol} onClick={() => onSymbol(symbol)}>
            <span className="symbol-mark">{symbol.slice(0, 1)}</span>
            <span className="watch-name">
              <strong>{symbol}</strong>
              <small>
                {asset
                  ? asset.asset_class === "us_equity"
                    ? "Acción / ETF US"
                    : "Activo US"
                  : "Estado broker pendiente"}
              </small>
            </span>
            <span className="watch-value">
              <strong>
                {Number.isFinite(close)
                  ? `$${close.toLocaleString("es-ES", { minimumFractionDigits: 2, maximumFractionDigits: 4 })}`
                  : asset
                    ? asset.active && asset.tradable
                      ? "✓ Habilitado"
                      : "Revisar activo"
                    : "—"}
              </strong>
              <small>
                {last
                  ? `IEX histórico · ${dateTime(last.timestamp)}`
                  : "Historial no disponible"}
              </small>
            </span>
            <span className="watch-arrow" aria-hidden="true">
              ↗
            </span>
          </button>
        );
      })}
    </div>
  );
}
function QuotePanel({
  access,
  onAccess,
}: {
  access: string;
  onAccess: (value: string) => void;
}) {
  const [draft, setDraft] = useState("");
  const [snapshot, setSnapshot] = useState<QuoteSnapshot | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    if (!access) {
      setSnapshot(null);
      return;
    }
    let active = true;
    let timer = 0;
    let controller: AbortController | null = null;
    async function read() {
      controller = new AbortController();
      try {
        const response = await fetch("/api/quotes", {
          cache: "no-store",
          headers: { "X-QIE-Operator-Token": access },
          signal: controller.signal,
        });
        if (response.status === 401) {
          if (active) {
            onAccess("");
            setError("Código de operador incorrecto o revocado");
          }
          return;
        }
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        const body = (await response.json()) as QuoteSnapshot;
        if (active) {
          setSnapshot(body);
          setError("");
        }
      } catch (reason) {
        if (active)
          setError(
            reason instanceof Error ? reason.message : "Fuente inaccesible",
          );
      } finally {
        if (active)
          timer = window.setTimeout(read, document.hidden ? 30000 : 10000);
      }
    }
    void read();
    return () => {
      active = false;
      controller?.abort();
      window.clearTimeout(timer);
    };
  }, [access, onAccess]);
  const rows = new Map(snapshot?.items.map((item) => [item.symbol, item]));
  const price = (value?: string) =>
    value === undefined
      ? "—"
      : `$${Number(value).toLocaleString("es-ES", { minimumFractionDigits: 2, maximumFractionDigits: 4 })}`;
  return (
    <Panel
      title="Bid / ask de IEX"
      kicker="COTIZACIÓN OBSERVADA · NO ES NBBO"
      action={
        <span className="quote-source">
          GET · {dateTime(snapshot?.captured_at)}
        </span>
      }
    >
      <p className="quote-explainer">
        Precios de IEX para investigar costes. El spread se calcula con el punto
        medio de bid y ask. No representa todas las bolsas ni autoriza órdenes.
        El acceso requiere el código local del operador.
      </p>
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
          <label htmlFor="quote-operator-access">
            Código de acceso del operador
          </label>
          <div>
            <input
              id="quote-operator-access"
              type="password"
              autoComplete="off"
              value={draft}
              onChange={(event) => setDraft(event.target.value)}
              placeholder="Pega el código local"
            />
            <button type="submit">Ver quotes IEX</button>
          </div>
        </form>
      )}
      {error && (
        <p className="quote-warning" role="status">
          Lectura interrumpida: {error}. Se conserva el último snapshot con su
          antigüedad.
        </p>
      )}
      {access && (
        <div className="table-scroll">
          <table className="quote-table">
            <thead>
              <tr>
                <th>Símbolo</th>
                <th className="number">Bid</th>
                <th className="number">Ask</th>
                <th className="number">Spread</th>
                <th className="number">bps</th>
                <th>Calidad</th>
              </tr>
            </thead>
            <tbody>
              {observedSymbols.map((symbol) => {
                const row = rows.get(symbol);
                const fresh = !!row?.fresh && !error;
                const observed = row?.status === "OBSERVED";
                const label = !observed
                  ? row?.status === "INVALID_QUOTE"
                    ? "Quote inválida"
                    : "Sin quote"
                  : fresh
                    ? `Vigente · ${row?.age_seconds}s`
                    : `Antigua · ${row?.age_seconds ?? "?"}s`;
                return (
                  <tr key={symbol}>
                    <th>{symbol}</th>
                    <td className="number">
                      {observed ? price(row?.bid) : "—"}
                    </td>
                    <td className="number">
                      {observed ? price(row?.ask) : "—"}
                    </td>
                    <td className="number">
                      {observed ? price(row?.spread) : "—"}
                    </td>
                    <td className="number">
                      {observed ? row?.spread_bps : "—"}
                    </td>
                    <td>
                      <span
                        className={`quote-quality ${fresh ? "quote-fresh" : "quote-stale"}`}
                      >
                        {label}
                      </span>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
      {access && (
        <p className="source-note">
          Fuente: Alpaca Market Data, feed IEX explícito · respuesta{" "}
          {snapshot?.response_hash?.slice(0, 12) || "—"}… · último error{" "}
          {dateTime(snapshot?.last_error_at)}. Una quote antigua nunca se
          muestra como precio actual.
        </p>
      )}
    </Panel>
  );
}
function RiskMeters({ status }: { status: Status }) {
  const limits = [
    [
      "Pérdida diaria",
      status.risk.daily_loss_minor,
      status.limits.daily_loss_minor,
    ],
    [
      "Pérdida semanal",
      status.risk.weekly_loss_minor,
      status.limits.weekly_loss_minor,
    ],
    [
      "Drawdown",
      status.risk.drawdown_minor,
      status.limits.drawdown_pause_minor,
    ],
  ] as const;
  return (
    <div className="risk-meters">
      {limits.map(([name, value, max]) => (
        <div key={name}>
          <div>
            <span>{name}</span>
            <strong className="number">
              {money(value)} <small>/ {money(max)}</small>
            </strong>
          </div>
          <progress
            value={Math.min(Math.max(value, 0), max)}
            max={Math.max(max, 1)}
          />
        </div>
      ))}
    </div>
  );
}

function Overview({
  status,
  paper,
  bars,
  evidence,
  onNavigate,
  onSymbol,
}: {
  status: Status;
  paper: Paper | null;
  bars: Record<string, ChartSummaryItem>;
  evidence: Evidence[];
  onNavigate: (route: Route) => void;
  onSymbol: (symbol: string) => void;
}) {
  const ready = Object.values(status.gates).filter(Boolean).length;
  const broker = paper?.fresh ? paper.report : null;
  return (
    <div className="overview-layout">
      <div className="desk-tape" aria-label="Resumen operativo">
        <div>
          <span>Cuenta paper</span>
          <strong>{broker?.account_status || "Sin lectura"}</strong>
          <small>
            {paper?.fresh
              ? `GET hace ${paper.age_seconds ?? 0}s`
              : "Dato no vigente"}
          </small>
        </div>
        <div>
          <span>Posiciones broker</span>
          <strong className="number">
            {broker?.broker_position_count ?? "—"}
          </strong>
          <small>
            {broker?.positions_match
              ? "Conciliación correcta"
              : "Sin conciliación vigente"}
          </small>
        </div>
        <div>
          <span>Órdenes abiertas</span>
          <strong className="number">{broker?.open_order_count ?? "—"}</strong>
          <small>Alpaca Paper</small>
        </div>
        <div>
          <span>Stream de mercado</span>
          <strong>
            {status.gates.stream_ready ? "Gate listo" : "Pendiente"}
          </strong>
          <small>
            {status.gates.stream_ready
              ? "Evidencia registrada"
              : "Sin gate de frescura"}
          </small>
        </div>
      </div>
      <div className="overview-top">
        <section className="balance-hero" aria-labelledby="balance-title">
          <div className="orb orb-one" />
          <div className="orb orb-two" />
          <div className="hero-content">
            <span className="hero-tag">QIE · CAPITAL DE REFERENCIA</span>
            <h2 id="balance-title">Capital interno</h2>
            <strong className="hero-value number">
              {money(status.risk.equity_minor)}
            </strong>
            <p>Ledger de riesgo QIE. No es el poder de compra de Alpaca.</p>
            <div className="hero-bottom">
              <span>
                <b>1,00 €</b> riesgo máximo por operación
              </span>
              <button onClick={() => onNavigate("risk")}>
                Ver límites <span aria-hidden="true">↗</span>
              </button>
            </div>
          </div>
        </section>
        <section className="readiness-card">
          <span className="card-overline">PREPARACIÓN PAPER</span>
          <Ring
            value={ready}
            total={Object.keys(status.gates).length}
            label="gates listos"
          />
          <strong>
            {status.readiness === "READY"
              ? "Preparado para evaluar"
              : "Operación bloqueada"}
          </strong>
          <p>
            {status.blockers.length} bloqueos vigentes. Cada orden requiere
            permiso propio.
          </p>
          <button
            className="text-action"
            onClick={() => onNavigate("certification")}
          >
            Ver certificación <span aria-hidden="true">→</span>
          </button>
        </section>
        <section className="session-card">
          <span className="card-overline">ALPACA PAPER</span>
          <div className={`session-orb ${broker?.market_open ? "open" : ""}`}>
            <Icon name="pulse" />
          </div>
          <h2>
            {broker
              ? broker.market_open
                ? "Mercado abierto"
                : "Mercado cerrado"
              : "Reloj no vigente"}
          </h2>
          <p>
            {broker
              ? `Cuenta ${broker.account_status} · lectura vigente`
              : "Esperando observación GET en segundo plano"}
          </p>
          <div className="session-foot">
            <span>Próximo cierre</span>
            <strong>{dateTime(broker?.next_close)}</strong>
          </div>
        </section>
      </div>
      <div className="overview-body">
        <div className="overview-main">
          <Panel
            className="watch-panel"
            title="Universo observado"
            kicker="ALPACA IEX · HISTORIAL"
            action={
              <button
                className="text-action"
                onClick={() => onNavigate("market")}
              >
                Abrir mercado →
              </button>
            }
          >
            <Watchlist paper={paper} bars={bars} onSymbol={onSymbol} />
          </Panel>
          <Panel
            className="orders-panel"
            title="Órdenes QIE"
            kicker="OMS LOCAL"
            action={
              <button
                className="text-action"
                onClick={() => onNavigate("orders")}
              >
                Ver blotter →
              </button>
            }
          >
            <OrdersTable status={status} />
          </Panel>
        </div>
        <div className="overview-side">
          <Panel
            className="risk-panel"
            title="Riesgo en control"
            kicker={`PRESUPUESTO · ${money(status.limits.capital_minor)}`}
            action={
              <button
                className="text-action"
                onClick={() => onNavigate("risk")}
              >
                Detalle →
              </button>
            }
          >
            <RiskMeters status={status} />
            <div className="inline-alert">
              Kill switch{" "}
              <strong>{status.risk.kill_switch ? "ACTIVO" : "Inactivo"}</strong>
            </div>
          </Panel>
          <Panel
            className="path-panel"
            title="Camino a paper"
            kicker="EVIDENCIA Y PERMISOS"
          >
            <div className="path-list">
              {status.blockers.length ? (
                status.blockers.map((key, index) => (
                  <div key={key}>
                    <span>{String(index + 1).padStart(2, "0")}</span>
                    <strong>{gateNames[key] || key}</strong>
                    <small>Pendiente</small>
                  </div>
                ))
              ) : (
                <p>
                  Sin bloqueos generales. Cada recomendación necesita su propio
                  permiso.
                </p>
              )}
            </div>
            <div className="evidence-foot">
              {evidence.filter((item) => item.valid).length} artefactos válidos
              en el registro{" "}
              <button onClick={() => onNavigate("data")}>Ver datos →</button>
            </div>
          </Panel>
        </div>
      </div>
    </div>
  );
}

function getRoute(): Route {
  const hash = window.location.hash.slice(1);
  return pages.find((page) => page.id === hash)?.id || "overview";
}
function HeaderFreshness({
  received,
  error,
}: {
  received: number | null;
  error: string;
}) {
  const [now, setNow] = useState(Date.now());
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, []);
  const age =
    received === null ? null : Math.max(0, Math.floor((now - received) / 1000));
  const stale = !!error || age === null || age > 12;
  return (
    <span className={`header-fresh ${stale ? "stale" : ""}`}>
      <i />
      {error
        ? "Sin conexión"
        : stale
          ? "Lectura desactualizada"
          : `Actualizado hace ${age}s`}
    </span>
  );
}

export function TerminalApp() {
  const statusRead = useRead<Status>("/api/status", 5000);
  const paperRead = useRead<Paper>("/api/paper", 20000);
  const evidenceRead = useRead<EvidenceResponse>("/api/evidence", 60000);
  const researchRead = useRead<ResearchProgress>(
    "/api/research-progress",
    15000,
  );
  const [route, setRoute] = useState<Route>(getRoute);
  const [operatorAccess, setOperatorAccess] = useState("");
  const [symbol, setSymbol] = useState(() => {
    const saved = window.localStorage.getItem("qie:observed-symbol");
    return observedSymbols.find((item) => item === saved) || "SPY";
  });
  const [menuOpen, setMenuOpen] = useState(false);
  const [commandOpen, setCommandOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [selected, setSelected] = useState(0);
  const searchRef = useRef<HTMLButtonElement>(null);
  const menuRef = useRef<HTMLButtonElement>(null);
  const restoreCommand = useRef(false),
    restoreMenu = useRef(false),
    navigated = useRef(false);
  useEffect(() => {
    const onHash = () => {
      navigated.current = true;
      setRoute(getRoute());
    };
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setCommandOpen((value) => !value);
      }
      if (event.key === "Escape") {
        setCommandOpen(false);
        setMenuOpen(false);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);
  useEffect(() => {
    if (!commandOpen && restoreCommand.current) searchRef.current?.focus();
    restoreCommand.current = commandOpen;
  }, [commandOpen]);
  useEffect(() => {
    if (!menuOpen && restoreMenu.current) menuRef.current?.focus();
    restoreMenu.current = menuOpen;
  }, [menuOpen]);
  useEffect(() => {
    if (navigated.current) document.getElementById("page-title")?.focus();
  }, [route]);
  const filtered = useMemo(
    () =>
      pages.filter((page) =>
        page.title.toLowerCase().includes(query.toLowerCase()),
      ),
    [query],
  );
  const status = statusRead.value,
    paper = paperRead.value?.fresh ? paperRead.value : null,
    evidence = evidenceRead.value?.items || [];
  const watchBarRead = useWatchBars(
    route === "overview" ||
      route === "universe" ||
      route === "opportunities" ||
      route === "market",
  );
  const watchBars = watchBarRead.results;
  const current = pages.find((page) => page.id === route)!;
  function navigate(next: Route) {
    navigated.current = true;
    restoreMenu.current = false;
    restoreCommand.current = false;
    window.location.hash = next;
    setRoute(next);
    setMenuOpen(false);
    setCommandOpen(false);
    setQuery("");
    setSelected(0);
    window.scrollTo(0, 0);
  }
  function chooseSymbol(next: string) {
    if (observedSymbols.some((item) => item === next)) {
      setSymbol(next as (typeof observedSymbols)[number]);
      window.localStorage.setItem("qie:observed-symbol", next);
      navigate("symbol");
    }
  }
  const content = () => {
    if (!status)
      return (
        <div className="loading-grid" aria-label="Cargando estado de QIE">
          <div />
          <div />
          <div />
        </div>
      );
    if (route === "overview")
      return (
        <Overview
          status={status}
          paper={paper}
          bars={watchBars}
          evidence={evidence}
          onNavigate={navigate}
          onSymbol={chooseSymbol}
        />
      );
    if (
      route === "opportunities" ||
      route === "recommendation" ||
      route === "ticket" ||
      route === "strategies" ||
      route === "certification" ||
      route === "performance"
    )
      return (
        <FunctionalView
          route={route}
          symbolLimit={money(status.limits.symbol_exposure_minor)}
          priceCeilingUsd={status.price_ceiling_usd}
          gates={status.gates}
          evidence={evidence}
          symbols={observedSymbols.map((item) => ({
            symbol: item,
            bar_count: watchBars[item]?.bar_count ?? null,
          }))}
          paperSessions={status.data.paper_sessions}
          paperSessionsRemaining={status.data.paper_sessions_remaining}
          orderCount={status.oms.intent_count}
          onNavigate={navigate}
          onSymbol={chooseSymbol}
        />
      );
    if (route === "market")
      return (
        <>
          <QuotePanel access={operatorAccess} onAccess={setOperatorAccess} />
          <Panel title="Mercado observado" kicker="BARRAS HISTÓRICAS · IEX">
            <Watchlist paper={paper} bars={watchBars} onSymbol={chooseSymbol} />
          </Panel>
          <MarketReadView
            symbol={symbol}
            onSymbol={(value) => {
              setSymbol(value as (typeof observedSymbols)[number]);
              window.localStorage.setItem("qie:observed-symbol", value);
            }}
          />
        </>
      );
    if (route === "symbol")
      return (
        <MarketReadView
          symbol={symbol}
          onSymbol={(value) => {
            setSymbol(value as (typeof observedSymbols)[number]);
            window.localStorage.setItem("qie:observed-symbol", value);
          }}
        />
      );
    if (route === "audit")
      return (
        <>
          <div className="stat-row">
            <Metric
              label="Eventos auditados"
              value={String(status.data.audit_events)}
              note="Ledger local"
            />
            <Metric
              label="Integridad"
              value="SHA-256"
              note="Cadena verificada al leer"
            />
            <Metric label="Alcance" value="Paper" note="Sin payload privado" />
          </div>
          <AuditReadView />
        </>
      );
    if (route === "risk")
      return (
        <>
          <div className="stat-row">
            <Metric
              label="Capital interno"
              value={money(status.risk.equity_minor)}
              note="Ledger QIE"
            />
            <Metric
              label="Límite diario"
              value={money(status.limits.daily_loss_minor)}
              note={`Usado: ${money(status.risk.daily_loss_minor)}`}
            />
            <Metric
              label="Pausa drawdown"
              value={money(status.limits.drawdown_pause_minor)}
              note={`Actual: ${money(status.risk.drawdown_minor)}`}
            />
          </div>
          <div className="two-column">
            <Panel title="Presupuesto de riesgo" kicker="CONTROL DETERMINISTA">
              <RiskMeters status={status} />
              <div className="limit-list">
                {Object.entries(status.limits).map(([key, value]) => (
                  <div key={key}>
                    <span>{limitNames[key] || key}</span>
                    <strong className="number">{money(value)}</strong>
                  </div>
                ))}
              </div>
            </Panel>
            <Panel
              title="Gates de autorización"
              kicker="ORDENES BLOQUEADAS HASTA CUMPLIRLOS"
            >
              <GateList status={status} />
            </Panel>
          </div>
        </>
      );
    if (route === "orders")
      return (
        <>
          <div className="stat-row">
            <Metric
              label="Intents QIE"
              value={String(status.oms.intent_count)}
              note="Persistidos por OMS"
            />
            <Metric
              label="Envío desconocido"
              value={String(status.oms.unknown_submission_count)}
              note="Requiere conciliación"
            />
            <Metric
              label="Incidencias bracket"
              value={String(status.oms.bracket_issue_count)}
              note="Protección de posición"
            />
          </div>
          <Panel
            title="Blotter de órdenes"
            kicker="ESTADOS LOCALES · SOLO LECTURA"
          >
            <OrdersTable status={status} />
          </Panel>
        </>
      );
    if (route === "account" || route === "positions")
      return (
        <>
          <div className="stat-row">
            <Metric
              label="Estado cuenta paper"
              value={paper?.fresh ? paper.report?.account_status || "—" : "—"}
              note={paper?.fresh ? "GET vigente" : "Sin lectura vigente"}
            />
            <Metric
              label="Posiciones broker"
              value={String(
                (paper?.fresh ? paper.report?.broker_position_count : null) ??
                  "—",
              )}
              note={
                paper?.fresh && paper.report?.positions_match
                  ? "Conciliadas"
                  : "Sin conciliación vigente"
              }
            />
            <Metric
              label="Órdenes broker abiertas"
              value={String(
                (paper?.fresh ? paper.report?.open_order_count : null) ?? "—",
              )}
              note="Alpaca Paper"
            />
          </div>
          <div className="two-column">
            <Panel
              title="Estado del broker"
              kicker="ALPACA PAPER · GET EN SEGUNDO PLANO"
            >
              <BrokerStatus paper={paper} />
              <p className="source-note">
                Observado {dateTime(paper?.report?.captured_at)} ·{" "}
                {paper?.fresh ? "Vigente" : "Dato antiguo o ausente"} ·
                Evidencia {paper?.report?.evidence_hash.slice(0, 12) || "—"}…
              </p>
            </Panel>
            <Panel
              title={
                route === "positions"
                  ? "Posiciones y conciliación"
                  : "Capital QIE"
              }
              kicker="SEPARACIÓN DE FUENTES"
            >
              {route === "positions" ? (
                <>
                  <p className="large-statement">
                    {(paper?.fresh
                      ? paper.report?.broker_position_count
                      : null) ?? "—"}{" "}
                    posiciones en Alpaca Paper
                  </p>
                  <p>
                    El informe redactado confirma el recuento y la conciliación.
                    Los detalles de cada posición no se exponen por el túnel
                    actual.
                  </p>
                </>
              ) : (
                <>
                  <p className="large-statement number">
                    {money(status.risk.equity_minor)}
                  </p>
                  <p>
                    Capital del ledger QIE. El poder de compra del broker no
                    forma parte del informe público.
                  </p>
                </>
              )}
              <div className="inline-alert">
                Mercado regular{" "}
                <strong>
                  {paper?.fresh
                    ? paper.report?.market_open
                      ? "Abierto"
                      : "Cerrado"
                    : "Sin lectura vigente"}
                </strong>
              </div>
            </Panel>
          </div>
          <Panel
            title="Detalle privado de Alpaca Paper"
            kicker="ACCESO DE OPERADOR · SOLO GET"
          >
            <PrivatePaper
              access={operatorAccess}
              onAccess={setOperatorAccess}
            />
          </Panel>
        </>
      );
    if (route === "universe")
      return (
        <>
          <div className="stat-row">
            <Metric
              label="Activos observados"
              value={String(
                (paper?.fresh ? paper.report?.assets.length : null) ?? "—",
              )}
              note="GET de Alpaca Paper"
            />
            <Metric
              label="Habilitados"
              value={String(
                (paper?.fresh
                  ? paper.report?.assets.filter(
                      (asset) => asset.active && asset.tradable,
                    ).length
                  : null) ?? "—",
              )}
              note="Activo y tradable"
            />
            <Metric
              label="Universo certificado"
              value={status.gates.dataset_ready ? "Sí" : "Pendiente"}
              note="Gate distinto del broker"
            />
          </div>
          <Panel
            title="Lista de observación"
            kicker="NO IMPLICA OPORTUNIDAD NI RENTABILIDAD"
          >
            <Watchlist paper={paper} bars={watchBars} onSymbol={chooseSymbol} />
          </Panel>
        </>
      );
    if (route === "calendar")
      return (
        <div className="two-column">
          <Panel title="Sesión bursátil" kicker="RELOJ ALPACA PAPER">
            <BrokerStatus paper={paper} />
          </Panel>
          <Panel title="Calendario verificado" kicker="REGISTRO DE EVIDENCIAS">
            <EvidenceTable
              items={evidence.filter((item) => item.kind === "CALENDAR")}
            />
          </Panel>
        </div>
      );
    if (route === "data")
      return (
        <>
          <div className="stat-row">
            <Metric
              label="Evidencias registradas"
              value={String(evidence.length)}
              note="Readiness registry"
            />
            <Metric
              label="Válidas ahora"
              value={String(evidence.filter((item) => item.valid).length)}
              note="Hash y vigencia"
            />
            <Metric
              label="Gate cuantitativo"
              value={status.gates.strategy_certified ? "PASS" : "Pendiente"}
              note="No se infiere rentabilidad"
            />
          </div>
          <Panel
            title="Captura verificable"
            kicker="PROGRESO REAL · SIN GATES FICTICIOS"
          >
            <ResearchProgressPanel progress={researchRead.value} />
          </Panel>
          <Panel title="Dataset y procedencia" kicker="EVIDENCIA VERIFICADA">
            <EvidenceTable items={evidence} />
          </Panel>
        </>
      );
    if (route === "health")
      return (
        <div className="two-column">
          <Panel title="Fuentes y frescura" kicker="CONTROL DE OBSERVABILIDAD">
            <div className="health-lines">
              <div>
                <span>Consola QIE</span>
                <Flag
                  ok={!statusRead.error}
                  yes="Conectada"
                  no="Sin conexión"
                />
              </div>
              <div>
                <span>Alpaca Paper GET</span>
                <Flag
                  ok={!!paper?.fresh}
                  yes="Vigente"
                  no="Antigua / ausente"
                />
              </div>
              <div>
                <span>Stream IEX</span>
                <Flag
                  ok={status.gates.stream_ready}
                  yes="Gate listo"
                  no="Gate pendiente"
                />
              </div>
              <div>
                <span>Kill switch</span>
                <Flag
                  ok={!status.risk.kill_switch}
                  yes="Inactivo"
                  no="ACTIVO"
                />
              </div>
            </div>
          </Panel>
          <Panel title="Gates" kicker="VERIFICACIÓN OPERATIVA">
            <GateList status={status} />
          </Panel>
          <Panel
            title="Observación de mercado"
            kicker="CALENDARIO · STREAM · DISPONIBILIDAD"
          >
            <ResearchProgressPanel progress={researchRead.value} />
          </Panel>
        </div>
      );
    return <div role="alert">Vista no disponible.</div>;
  };
  return (
    <div className="terminal">
      <button
        className="skip-link"
        onClick={() => document.getElementById("page-title")?.focus()}
      >
        Saltar al contenido
      </button>
      <aside className={`sidebar ${menuOpen ? "menu-open" : ""}`}>
        <div className="brand">
          <div className="brand-glyph">
            Q<span>.</span>
          </div>
          <div>
            <strong>QIE</strong>
            <small>QUANT INTELLIGENCE ENGINE</small>
          </div>
          <button
            ref={menuRef}
            className="mobile-menu"
            aria-expanded={menuOpen}
            aria-controls="main-navigation"
            onClick={() => setMenuOpen((open) => !open)}
          >
            {menuOpen ? "Cerrar" : "Menú"}
          </button>
        </div>
        <div className="paper-chip">
          <i /> ALPACA <b>PAPER</b>
          <span>LIVE OFF</span>
        </div>
        <nav id="main-navigation" aria-label="Navegación principal">
          {groups.map((group) => (
            <div
              className="nav-group"
              role="group"
              aria-label={group.label}
              key={group.label}
            >
              <span className="nav-label">{group.label}</span>
              {group.pages.map((page) => (
                <button
                  key={page.id}
                  className={route === page.id ? "active" : ""}
                  aria-current={route === page.id ? "page" : undefined}
                  onClick={() => navigate(page.id)}
                >
                  <Icon name={page.icon} />
                  {page.title}
                </button>
              ))}
            </div>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <span className="sidebar-indicator" /> RESEARCH FIRST
          <br />
          <small>OPERACIONES LIVE DESHABILITADAS</small>
        </div>
      </aside>
      <div className="work-area">
        <header className="topbar">
          <div className="top-left">
            <span className="workspace-label">WORKSPACE / QIE</span>
            <span className="top-divider" />
            <strong>{current.title}</strong>
          </div>
          <div className="top-right">
            <span className="market-pill">
              <i className={paper?.report?.market_open ? "open" : ""} />
              {paper?.report
                ? paper.report.market_open
                  ? "Regular abierto"
                  : "Regular cerrado"
                : "Reloj pendiente"}
            </span>
            <HeaderFreshness
              received={statusRead.received}
              error={statusRead.error}
            />
            <button
              ref={searchRef}
              className="search-trigger"
              aria-keyshortcuts="Control+K Meta+K"
              onClick={() => setCommandOpen(true)}
            >
              <Icon name="target" /> Buscar <kbd>⌘ K</kbd>
            </button>
          </div>
        </header>
        <main id="main-content" aria-labelledby="page-title">
          <div className="page-intro">
            <div>
              <span className="eyebrow">
                {
                  groups.find((group) =>
                    group.pages.some((page) => page.id === route),
                  )?.label
                }
              </span>
              <h1 id="page-title" tabIndex={-1}>
                {current.title}
              </h1>
              <p>{pageDescriptions[route]}</p>
            </div>
            <div className="page-context">
              <span>QIE · {status?.mode || "CARGANDO"}</span>
              <small>
                Lectura{" "}
                {statusRead.received
                  ? new Date(statusRead.received).toLocaleTimeString("es-ES")
                  : "pendiente"}
              </small>
            </div>
          </div>
          {statusRead.error && (
            <div className="notice critical" role="alert">
              Conexión perdida: {statusRead.error}. Los valores pueden estar
              desactualizados.
            </div>
          )}
          {paperRead.error && (
            <div className="notice" role="status">
              Observación Alpaca temporalmente inaccesible: {paperRead.error}.
              La última lectura se conserva, pero no se usa como dato vigente.
            </div>
          )}
          {evidenceRead.error && (
            <div className="notice" role="status">
              Registro de evidencias temporalmente inaccesible:{" "}
              {evidenceRead.error}. Se muestra la última lectura recibida.
            </div>
          )}
          {researchRead.error && (
            <div className="notice" role="status">
              Progreso de investigación temporalmente inaccesible:{" "}
              {researchRead.error}. Se muestra la última lectura recibida.
            </div>
          )}
          {watchBarRead.error && (
            <div className="notice" role="status">
              {watchBarRead.error}
            </div>
          )}
          {content()}
        </main>
      </div>
      {commandOpen && (
        <div
          className="command-overlay"
          onMouseDown={() => setCommandOpen(false)}
        >
          <div
            className="command"
            role="dialog"
            aria-modal="true"
            aria-label="Ir a una vista"
            onMouseDown={(event) => event.stopPropagation()}
            onKeyDown={(event) => {
              if (event.key !== "Tab") return;
              const controls = Array.from(
                event.currentTarget.querySelectorAll<HTMLElement>(
                  "input,button",
                ),
              );
              const first = controls[0],
                last = controls.at(-1);
              if (event.shiftKey && document.activeElement === first) {
                event.preventDefault();
                last?.focus();
              } else if (!event.shiftKey && document.activeElement === last) {
                event.preventDefault();
                first?.focus();
              }
            }}
          >
            <input
              autoFocus
              aria-label="Buscar vista"
              placeholder="Escribe una vista…"
              value={query}
              onChange={(event) => {
                setQuery(event.target.value);
                setSelected(0);
              }}
              onKeyDown={(event) => {
                if (event.key === "ArrowDown") {
                  event.preventDefault();
                  setSelected((index) =>
                    Math.min(index + 1, filtered.length - 1),
                  );
                }
                if (event.key === "ArrowUp") {
                  event.preventDefault();
                  setSelected((index) => Math.max(0, index - 1));
                }
                if (event.key === "Enter" && filtered[selected])
                  navigate(filtered[selected].id);
              }}
            />
            <div>
              {filtered.map((page, index) => (
                <button
                  className={index === selected ? "selected" : ""}
                  key={page.id}
                  onMouseEnter={() => setSelected(index)}
                  onClick={() => navigate(page.id)}
                >
                  <Icon name={page.icon} />
                  {page.title}
                  <span>↵</span>
                </button>
              ))}
              {!filtered.length && <p>No hay vistas con ese nombre.</p>}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

const limitNames: Record<string, string> = {
  capital_minor: "Capital interno",
  trade_risk_minor: "Riesgo por operación",
  open_risk_minor: "Riesgo abierto máximo",
  gross_exposure_minor: "Exposición bruta máxima",
  sector_exposure_minor: "Exposición por sector",
  symbol_exposure_minor: "Exposición por símbolo",
  daily_loss_minor: "Pérdida diaria",
  weekly_loss_minor: "Pérdida semanal",
  drawdown_pause_minor: "Pausa por drawdown",
  hard_stop_minor: "Hard stop",
};
function Metric({
  label,
  value,
  note,
}: {
  label: string;
  value: string;
  note: string;
}) {
  return (
    <section className="metric">
      <span>{label}</span>
      <strong className="number">{value}</strong>
      <small>{note}</small>
    </section>
  );
}
