import type { ReactNode } from "react";

export type FunctionalRoute =
  | "opportunities"
  | "recommendation"
  | "ticket"
  | "strategies"
  | "certification"
  | "performance";

type EvidenceItem = {
  kind: string;
  status: string;
  valid: boolean;
  observed_at: string;
  artifact_hash: string;
};

type SymbolItem = {
  symbol: string;
  bar_count: number | null;
};

type Props = {
  route: FunctionalRoute;
  symbolLimit: string;
  priceCeilingUsd?: number;
  gates: Record<string, boolean>;
  evidence: EvidenceItem[];
  symbols: SymbolItem[];
  paperSessions: number;
  paperSessionsRemaining: number;
  orderCount: number;
  onNavigate: (
    route:
      "data" | "strategies" | "certification" | "risk" | "account" | "orders",
  ) => void;
  onSymbol: (symbol: string) => void;
};

const gateLabels: Record<string, string> = {
  credentials_ready: "Credenciales paper",
  owner_authorized: "Autorización del programa",
  dataset_ready: "Dataset certificado",
  strategy_certified: "Estrategia certificada",
  stream_ready: "Stream vigente",
  preflight_ready: "Preflight exacto",
};

const strategyDescriptions = [
  {
    code: "01",
    name: "Opening Range Breakout",
    short: "ORB",
    summary: "Ruptura de rango de apertura con filtros de contexto y costes.",
  },
  {
    code: "02",
    name: "VWAP Pullback",
    short: "VWAP",
    summary: "Retroceso hacia VWAP con estructura y control del régimen.",
  },
  {
    code: "03",
    name: "Mean Reversion",
    short: "MR",
    summary: "Reversión intradía bajo condiciones explícitas de volatilidad.",
  },
];

function Pill({ ok, children }: { ok?: boolean; children: ReactNode }) {
  return (
    <span className={`fv-pill ${ok ? "fv-pill-ok" : "fv-pill-wait"}`}>
      <i aria-hidden="true" />
      {children}
    </span>
  );
}

function Section({
  eyebrow,
  title,
  children,
  aside,
  className = "",
}: {
  eyebrow: string;
  title: string;
  children: ReactNode;
  aside?: ReactNode;
  className?: string;
}) {
  return (
    <section className={`fv-section ${className}`}>
      <header className="fv-section-head">
        <div>
          <span className="fv-eyebrow">{eyebrow}</span>
          <h2>{title}</h2>
        </div>
        {aside}
      </header>
      <div className="fv-section-body">{children}</div>
    </section>
  );
}

function Hero({
  index,
  title,
  description,
  status,
  children,
}: {
  index: string;
  title: string;
  description: string;
  status: string;
  children?: ReactNode;
}) {
  return (
    <section className="fv-hero">
      <div className="fv-hero-orb" aria-hidden="true" />
      <div className="fv-hero-content">
        <span className="fv-hero-index">QIE / {index}</span>
        <Pill>{status}</Pill>
        <h2>{title}</h2>
        <p>{description}</p>
        {children}
      </div>
    </section>
  );
}

function GateMatrix({ gates }: { gates: Props["gates"] }) {
  return (
    <div className="fv-gate-grid">
      {Object.entries(gateLabels).map(([key, label], index) => (
        <div className="fv-gate" key={key}>
          <span className="fv-gate-index">
            {String(index + 1).padStart(2, "0")}
          </span>
          <div>
            <strong>{label}</strong>
            <small>
              {gates[key] ? "Evidencia registrada" : "Aún no superado"}
            </small>
          </div>
          <Pill ok={gates[key]}>{gates[key] ? "Listo" : "Pendiente"}</Pill>
        </div>
      ))}
    </div>
  );
}

function EvidenceList({ evidence }: { evidence: EvidenceItem[] }) {
  const relevant = evidence.filter((item) =>
    ["DATASET", "QUANT_GATE", "AVAILABILITY"].includes(item.kind),
  );
  if (!relevant.length)
    return (
      <div className="fv-inset">
        <strong>Sin artefacto cuantitativo certificable</strong>
        <p>
          El registro todavía no contiene dataset, disponibilidad o gate
          cuantitativo para una estrategia real.
        </p>
      </div>
    );
  return (
    <ul className="fv-evidence-list">
      {relevant.map((item) => (
        <li key={`${item.kind}-${item.artifact_hash}`}>
          <div>
            <strong>{item.kind}</strong>
            <small>
              {new Date(item.observed_at).toLocaleString("es-ES")} · SHA-256{" "}
              {item.artifact_hash.slice(0, 12)}…
            </small>
          </div>
          <Pill ok={item.valid}>{item.status}</Pill>
        </li>
      ))}
    </ul>
  );
}

export function FunctionalView({
  route,
  symbolLimit,
  priceCeilingUsd,
  gates,
  evidence,
  symbols,
  paperSessions,
  paperSessionsRemaining,
  orderCount,
  onNavigate,
  onSymbol,
}: Props) {
  const ready = Object.values(gates).filter(Boolean).length;
  if (route === "opportunities")
    return (
      <div className="fv-layout">
        <Hero
          index="EXPLORACIÓN"
          title="La oportunidad empieza con evidencia."
          description="Cinco activos bajo observación. El historial visible no demuestra ventaja neta y todavía no existe una fuente de recomendaciones publicadas para este panel."
          status="Sin candidatos publicados"
        >
          <div className="fv-hero-stats">
            <span>
              <b>—</b> recomendaciones publicadas
            </span>
            <span>
              <b>{symbols.length}</b> activos observados
            </span>
            <span>
              <b>{ready}/6</b> gates generales
            </span>
          </div>
        </Hero>
        <Section eyebrow="RADAR · HISTORIAL IEX" title="Universo observado">
          <div className="fv-symbol-grid">
            {symbols.map((item) => (
              <button key={item.symbol} onClick={() => onSymbol(item.symbol)}>
                <span className="fv-symbol-mark">
                  {item.symbol.slice(0, 1)}
                </span>
                <span>
                  <strong>{item.symbol}</strong>
                  <small>
                    {item.bar_count === null
                      ? "Historial no disponible"
                      : `${item.bar_count} barras históricas`}
                  </small>
                </span>
                <span className="fv-symbol-arrow" aria-hidden="true">
                  ↗
                </span>
              </button>
            ))}
          </div>
          <p className="fv-footnote">
            Una barra histórica no es un precio en vivo ni una señal de entrada.
          </p>
        </Section>
        <Section
          eyebrow="CRITERIO DE PUBLICACIÓN"
          title="Por qué el radar se abstiene"
        >
          <GateMatrix gates={gates} />
          <button className="fv-link" onClick={() => onNavigate("data")}>
            Ver origen de datos →
          </button>
        </Section>
      </div>
    );

  if (route === "recommendation")
    return (
      <div className="fv-layout">
        <Hero
          index="DECISIÓN"
          title="Ninguna recomendación sin una tesis medible."
          description="No hay una propuesta publicada. Cuando exista, esta vista mostrará hipótesis, evidencia, riesgo, caducidad y hash exacto antes de pedir permiso."
          status="Sin recomendación"
        >
          <button
            className="fv-hero-action"
            onClick={() => onNavigate("certification")}
          >
            Examinar certificación ↗
          </button>
        </Hero>
        <div className="fv-columns">
          <Section eyebrow="CADENA DE DECISIÓN" title="De señal a permiso">
            <ol className="fv-steps">
              <li>
                <b>01</b>
                <span>
                  <strong>Señal y régimen</strong>
                  <small>Sin candidato real liberado.</small>
                </span>
              </li>
              <li>
                <b>02</b>
                <span>
                  <strong>Ventaja neta</strong>
                  <small>Falta un QUANT_GATE_PASS trazable.</small>
                </span>
              </li>
              <li>
                <b>03</b>
                <span>
                  <strong>Sizing y reserva</strong>
                  <small>Se calculan para una propuesta exacta.</small>
                </span>
              </li>
              <li>
                <b>04</b>
                <span>
                  <strong>Permiso del propietario</strong>
                  <small>Breve y vinculado al hash de recomendación.</small>
                </span>
              </li>
            </ol>
          </Section>
          <Section eyebrow="EVIDENCIA" title="Registro disponible">
            <EvidenceList evidence={evidence} />
          </Section>
        </div>
      </div>
    );

  if (route === "ticket")
    return (
      <div className="fv-layout">
        <Hero
          index="EJECUCIÓN PAPER"
          title="Una orden solo después del último control."
          description="El ticket permanece bloqueado hasta recibir una recomendación vigente, reserva durable, preflight paper y permiso exacto. No existe acceso live."
          status="Envío deshabilitado"
        />
        <div className="fv-columns">
          <Section eyebrow="CONFIGURACIÓN AUTORIZADA" title="Ticket paper v1">
            <div className="fv-ticket">
              <div>
                <span>Instrumento</span>
                <strong>Esperando recomendación</strong>
              </div>
              <div>
                <span>Dirección</span>
                <strong>Compra · long only</strong>
              </div>
              <div>
                <span>Cantidad</span>
                <strong>1 acción entera</strong>
              </div>
              <div>
                <span>Orden</span>
                <strong>Limit bracket · sesión regular</strong>
              </div>
              <div>
                <span>Riesgo máximo</span>
                <strong>1,00 €</strong>
              </div>
              <div>
                <span>Exposición por símbolo</span>
                <strong>{symbolLimit}</strong>
              </div>
              <div>
                <span>Tope adicional por acción</span>
                <strong>
                  {priceCeilingUsd ? `${priceCeilingUsd} USD` : "Sin verificar"}
                </strong>
              </div>
              <button disabled title="Faltan recomendación y preflight">
                Esperando autorización verificable
              </button>
            </div>
          </Section>
          <Section
            eyebrow="BARRERA OPERATIVA"
            title="Comprobaciones antes de enviar"
          >
            <GateMatrix gates={gates} />
            <button className="fv-link" onClick={() => onNavigate("risk")}>
              Ver límites de riesgo →
            </button>
          </Section>
        </div>
      </div>
    );

  if (route === "strategies")
    return (
      <div className="fv-layout">
        <Hero
          index="INVESTIGACIÓN"
          title="Tres hipótesis. Cero ventajas asumidas."
          description="Las estrategias MVP tienen lógica determinista y replay, pero aún no hay resultados certificados con dataset real congelado."
          status={
            gates.strategy_certified
              ? "Gate global registrado"
              : "Evaluación pendiente"
          }
        />
        <div className="fv-strategy-grid">
          {strategyDescriptions.map((strategy) => (
            <article key={strategy.code} className="fv-strategy">
              <span className="fv-strategy-code">
                {strategy.code} / {strategy.short}
              </span>
              <div className="fv-strategy-symbol" aria-hidden="true">
                ↗
              </div>
              <h2>{strategy.name}</h2>
              <p>{strategy.summary}</p>
              <Pill>Sin desglose individual</Pill>
            </article>
          ))}
        </div>
        <Section eyebrow="TRAZABILIDAD" title="Evidencia de evaluación">
          <EvidenceList evidence={evidence} />
          <button
            className="fv-link"
            onClick={() => onNavigate("certification")}
          >
            Ver reglas de certificación →
          </button>
        </Section>
      </div>
    );

  if (route === "certification")
    return (
      <div className="fv-layout">
        <Hero
          index="CERTIFICACIÓN"
          title={`${ready} de 6 gates generales superados.`}
          description="Un gate cuantitativo PASS tampoco autoriza por sí solo una orden. El dataset, el stream y el preflight deben ser válidos para cada propuesta concreta."
          status={ready === 6 ? "Gates generales completos" : "Paper bloqueado"}
        />
        <div className="fv-columns">
          <Section eyebrow="ESTADO ACTUAL" title="Puertas operativas">
            <GateMatrix gates={gates} />
          </Section>
          <Section
            eyebrow="PROTOCOLO CUANTITATIVO"
            title="Condiciones de aprobación"
          >
            <ul className="fv-checks">
              <li>Protocolo, datos y código con hash inmutable.</li>
              <li>Walk-forward y holdout único con esperanza neta positiva.</li>
              <li>
                Intervalos de confianza, 300 trades efectivos y factor ≥ 1,3.
              </li>
              <li>
                Costes bajo estrés, drawdown y parámetros vecinos aceptables.
              </li>
              <li>Experimentos negativos y corrección de múltiples pruebas.</li>
            </ul>
            <p className="fv-footnote">
              La ausencia de evidencia produce INSUFFICIENT_EVIDENCE; una
              estrategia que falla se rechaza.
            </p>
          </Section>
        </div>
        <Section eyebrow="ARTEFACTOS" title="Evidencia registrada">
          <EvidenceList evidence={evidence} />
        </Section>
      </div>
    );

  const progress = Math.min(100, (paperSessions / 60) * 100);
  return (
    <div className="fv-layout">
      <Hero
        index="PERFORMANCE"
        title="La calidad se demuestra en paper."
        description="La revisión requiere sesiones y operaciones conciliadas. No se muestran curvas de equity ni PnL inventados."
        status={paperSessions > 0 ? "Muestra en curso" : "Sin muestra paper"}
      >
        <div className="fv-hero-stats">
          <span>
            <b>{paperSessions}</b> sesiones observadas
          </span>
          <span>
            <b>{orderCount}</b> intents QIE
          </span>
          <span>
            <b>{paperSessionsRemaining}</b> sesiones restantes
          </span>
        </div>
      </Hero>
      <div className="fv-columns">
        <Section eyebrow="PROGRAMA PAPER" title="Revisión de 60 sesiones">
          <div className="fv-progress">
            <span style={{ width: `${progress}%` }} />
          </div>
          <p className="fv-footnote">
            {paperSessions} de 60 sesiones registradas. El recuento no certifica
            rentabilidad.
          </p>
          <button className="fv-link" onClick={() => onNavigate("orders")}>
            Abrir órdenes y conciliación →
          </button>
        </Section>
        <Section eyebrow="MÉTRICAS" title="Resultados por estrategia">
          <div className="fv-inset">
            <strong>Esperando ejecuciones verificadas</strong>
            <p>
              El PnL realizado, slippage y diferencia entre replay y paper
              aparecerán cuando existan fills conciliados y atribución válida.
            </p>
          </div>
        </Section>
      </div>
    </div>
  );
}
