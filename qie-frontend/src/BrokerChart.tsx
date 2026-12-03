import { useEffect, useMemo, useRef, useState } from "react";
import {
  CandlestickSeries,
  ColorType,
  CrosshairMode,
  HistogramSeries,
  LineSeries,
  createChart,
  type CandlestickData,
  type IChartApi,
  type ISeriesApi,
  type LineData,
  type HistogramData,
  type Time,
  type UTCTimestamp,
} from "lightweight-charts";
import "./broker-chart.css";

export const observedSymbols = ["SPY", "AAPL", "MSFT", "NVDA", "QQQ"] as const;
type Range = "1D" | "5D" | "1M" | "3M" | "1Y";
type ChartBar = {
  symbol: string;
  timestamp: string;
  open: string;
  high: string;
  low: string;
  close: string;
  volume: string;
};
type ChartResponse = {
  available: boolean;
  symbol: string;
  timeframe: "5Min" | "1Day";
  feed?: string;
  captured_at: string | null;
  last_error_at: string | null;
  start?: string;
  end?: string;
  source_hash?: string;
  page_count?: number;
  bar_count?: number;
  bars: ChartBar[];
};
type Point = CandlestickData<UTCTimestamp> & {
  volume: number;
  timestamp: string;
};

const ranges: Range[] = ["1D", "5D", "1M", "3M", "1Y"];
const rangeDays: Record<Range, number> = {
  "1D": 1,
  "5D": 7,
  "1M": 31,
  "3M": 93,
  "1Y": 370,
};
const money = (value: number) =>
  value.toLocaleString("es-ES", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 4,
  });
const quantity = (value: number) =>
  value.toLocaleString("es-ES", { maximumFractionDigits: 0 });
const nyDate = (time: number, daily = false) =>
  new Date(time * 1000).toLocaleString("es-ES", {
    timeZone: "America/New_York",
    year: "numeric",
    month: "short",
    day: "numeric",
    ...(daily
      ? {}
      : { hour: "2-digit", minute: "2-digit", hourCycle: "h23" as const }),
  });
const nyClock = new Intl.DateTimeFormat("en-US", {
  timeZone: "America/New_York",
  hour: "2-digit",
  minute: "2-digit",
  hourCycle: "h23",
});
function isRegularBar(point: Point) {
  const parts = nyClock.formatToParts(new Date((point.time as number) * 1000));
  const hour = Number(parts.find((part) => part.type === "hour")?.value);
  const minute = Number(parts.find((part) => part.type === "minute")?.value);
  const clock = hour * 60 + minute;
  return clock >= 9 * 60 + 30 && clock < 16 * 60;
}

function parsePoints(bars: ChartBar[]): Point[] {
  const points: Point[] = [];
  let previous = -Infinity;
  for (const bar of bars) {
    const time = Date.parse(bar.timestamp) / 1000;
    const open = Number(bar.open),
      high = Number(bar.high),
      low = Number(bar.low);
    const close = Number(bar.close),
      volume = Number(bar.volume);
    if (
      ![time, open, high, low, close, volume].every(Number.isFinite) ||
      time <= previous ||
      low <= 0 ||
      high < Math.max(open, close) ||
      low > Math.min(open, close) ||
      volume < 0
    )
      return [];
    points.push({
      time: time as UTCTimestamp,
      open,
      high,
      low,
      close,
      volume,
      timestamp: bar.timestamp,
    });
    previous = time;
  }
  return points;
}

function InteractiveChart({
  points,
  range,
  daily,
  symbol,
}: {
  points: Point[];
  range: Range;
  daily: boolean;
  symbol: string;
}) {
  const containerRef = useRef<HTMLDivElement>(null);
  const chartRef = useRef<IChartApi | null>(null);
  const candleRef = useRef<ISeriesApi<"Candlestick"> | null>(null);
  const lineRef = useRef<ISeriesApi<"Line"> | null>(null);
  const volumeRef = useRef<ISeriesApi<"Histogram"> | null>(null);
  const spacingRef = useRef(7);
  const [hover, setHover] = useState<Point | null>(null);
  const [lineMode, setLineMode] = useState(false);
  const [showVolume, setShowVolume] = useState(true);
  const [expanded, setExpanded] = useState(false);
  const last = points.at(-1) ?? null;

  useEffect(() => {
    const element = containerRef.current;
    if (!element) return;
    const chart = createChart(element, {
      autoSize: true,
      layout: {
        background: { type: ColorType.Solid, color: "#11181e" },
        textColor: "#9bb2ba",
        fontFamily: '"Segoe UI Variable", "Segoe UI", sans-serif',
        fontSize: 11,
      },
      grid: {
        vertLines: { color: "#1c2a30" },
        horzLines: { color: "#23313a" },
      },
      crosshair: {
        mode: CrosshairMode.Magnet,
        vertLine: { color: "#73cbd2", labelBackgroundColor: "#24565a" },
        horzLine: { color: "#73cbd2", labelBackgroundColor: "#24565a" },
      },
      rightPriceScale: {
        borderColor: "#33434b",
        scaleMargins: { top: 0.06, bottom: 0.28 },
      },
      timeScale: {
        borderColor: "#33434b",
        timeVisible: !daily,
        secondsVisible: false,
        rightOffset: 4,
        tickMarkFormatter: (time: Time) => {
          const value = Number(time);
          if (!Number.isFinite(value)) return "";
          return new Date(value * 1000).toLocaleString(
            "es-ES",
            daily
              ? { timeZone: "America/New_York", month: "short", day: "numeric" }
              : {
                  timeZone: "America/New_York",
                  hour: "2-digit",
                  minute: "2-digit",
                  hourCycle: "h23",
                },
          );
        },
      },
      localization: {
        locale: "es-ES",
        timeFormatter: (time: Time) => nyDate(Number(time), daily),
      },
      handleScroll: {
        mouseWheel: true,
        pressedMouseMove: true,
        horzTouchDrag: true,
        vertTouchDrag: false,
      },
      handleScale: {
        axisPressedMouseMove: true,
        mouseWheel: true,
        pinch: true,
        axisDoubleClickReset: true,
      },
    });
    const candles = chart.addSeries(CandlestickSeries, {
      upColor: "#55d8b7",
      downColor: "#f18b98",
      borderVisible: false,
      wickUpColor: "#55d8b7",
      wickDownColor: "#f18b98",
      priceLineColor: "#69dbbd",
    });
    const line = chart.addSeries(LineSeries, {
      color: "#55d8d0",
      lineWidth: 2,
      visible: false,
      priceLineVisible: false,
      crosshairMarkerVisible: true,
    });
    const volume = chart.addSeries(HistogramSeries, {
      priceScaleId: "",
      priceFormat: { type: "volume" },
      lastValueVisible: false,
      priceLineVisible: false,
    });
    volume
      .priceScale()
      .applyOptions({ scaleMargins: { top: 0.76, bottom: 0 } });
    const pointByTime = new Map(
      points.map((point) => [point.time as number, point]),
    );
    chart.subscribeCrosshairMove((parameter) => {
      const time = Number(parameter.time);
      const found = pointByTime.get(time);
      setHover(found ?? null);
    });
    chartRef.current = chart;
    candleRef.current = candles;
    lineRef.current = line;
    volumeRef.current = volume;
    return () => {
      chart.remove();
      chartRef.current = null;
      candleRef.current = null;
      lineRef.current = null;
      volumeRef.current = null;
    };
  }, [daily, points]);

  useEffect(() => {
    const chart = chartRef.current;
    if (
      !chart ||
      !candleRef.current ||
      !lineRef.current ||
      !volumeRef.current ||
      !points.length
    )
      return;
    candleRef.current.setData(
      points.map(({ time, open, high, low, close }) => ({
        time,
        open,
        high,
        low,
        close,
      })),
    );
    lineRef.current.setData(
      points.map(({ time, close }): LineData<UTCTimestamp> => ({
        time,
        value: close,
      })),
    );
    volumeRef.current.setData(
      points.map(
        ({ time, volume, close, open }): HistogramData<UTCTimestamp> => ({
          time,
          value: volume,
          color: close >= open ? "#245f54" : "#6e3c48",
        }),
      ),
    );
    const end = points.at(-1)!.time as number;
    chart.timeScale().setVisibleRange({
      from: Math.max(
        points[0].time as number,
        end - rangeDays[range] * 86400,
      ) as UTCTimestamp,
      to: end as UTCTimestamp,
    });
  }, [points, range]);

  useEffect(() => {
    candleRef.current?.applyOptions({ visible: !lineMode });
    lineRef.current?.applyOptions({ visible: lineMode });
  }, [lineMode]);
  useEffect(() => {
    volumeRef.current?.applyOptions({ visible: showVolume });
  }, [showVolume]);
  useEffect(() => {
    if (!expanded) return;
    const listener = (event: KeyboardEvent) => {
      if (event.key === "Escape") setExpanded(false);
    };
    window.addEventListener("keydown", listener);
    return () => window.removeEventListener("keydown", listener);
  }, [expanded]);

  function zoom(direction: 1 | -1) {
    spacingRef.current = Math.max(
      2,
      Math.min(28, spacingRef.current * (direction > 0 ? 1.3 : 1 / 1.3)),
    );
    chartRef.current
      ?.timeScale()
      .applyOptions({ barSpacing: spacingRef.current });
  }
  const active = hover ?? last;
  return (
    <section
      className={`broker-chart-shell ${expanded ? "broker-chart-expanded" : ""}`}
      aria-label={`Gráfico interactivo de ${symbol}`}
    >
      <div className="broker-chart-heading">
        <div className="broker-chart-legend">
          <strong>{symbol}</strong>
          <span>
            {active ? nyDate(active.time as number, daily) : "Sin barras"} ·
            Nueva York
          </span>
          <div className="broker-chart-ohlc" aria-live="off">
            {active && (
              <>
                <span>
                  O <b>{money(active.open)}</b>
                </span>
                <span>
                  H <b>{money(active.high)}</b>
                </span>
                <span>
                  L <b>{money(active.low)}</b>
                </span>
                <span>
                  C <b>{money(active.close)}</b>
                </span>
                <span>
                  Vol <b>{quantity(active.volume)}</b>
                </span>
              </>
            )}
          </div>
        </div>
        <div className="broker-chart-actions">
          <button
            onClick={() => setLineMode((value) => !value)}
            aria-pressed={lineMode}
          >
            {lineMode ? "Línea" : "Velas"}
          </button>
          <button
            onClick={() => setShowVolume((value) => !value)}
            aria-pressed={showVolume}
          >
            Volumen
          </button>
          <button onClick={() => chartRef.current?.timeScale().fitContent()}>
            Ajustar
          </button>
          <button
            onClick={() => chartRef.current?.timeScale().scrollToRealTime()}
          >
            Último
          </button>
          <button aria-label="Alejar gráfico" onClick={() => zoom(-1)}>
            −
          </button>
          <button aria-label="Acercar gráfico" onClick={() => zoom(1)}>
            +
          </button>
          <button onClick={() => setExpanded((value) => !value)}>
            {expanded ? "Cerrar" : "Pantalla completa"}
          </button>
        </div>
      </div>
      <div
        ref={containerRef}
        className="broker-chart-canvas"
        tabIndex={0}
        role="img"
        aria-label={`${symbol}, ${points.length} barras históricas. Arrastra para navegar y usa la rueda o pellizca para ampliar. Hay una tabla de datos debajo.`}
        onKeyDown={(event) => {
          if (event.key === "ArrowLeft" || event.key === "ArrowRight") {
            event.preventDefault();
            const timeScale = chartRef.current?.timeScale();
            if (timeScale)
              timeScale.scrollToPosition(
                timeScale.scrollPosition() +
                  (event.key === "ArrowLeft" ? -20 : 20),
                false,
              );
          }
        }}
      />
      <div className="broker-chart-footer">
        <span>
          Arrastrar: navegar · rueda/pellizco: zoom · flechas: desplazar
        </span>
        <a
          href="https://www.tradingview.com/"
          target="_blank"
          rel="noopener noreferrer"
        >
          Gráficos por TradingView
        </a>
      </div>
    </section>
  );
}

export function MarketReadView({
  symbol,
  onSymbol,
}: {
  symbol: string;
  onSymbol: (value: string) => void;
}) {
  const [range, setRange] = useState<Range>("5D");
  const [regularOnly, setRegularOnly] = useState(true);
  const symbolTabsRef = useRef<HTMLDivElement>(null);
  const [result, setResult] = useState<ChartResponse | null>(null);
  const [error, setError] = useState("");
  const timeframe = range === "3M" || range === "1Y" ? "1Day" : "5Min";
  useEffect(() => {
    const tabs = symbolTabsRef.current;
    const selected = tabs?.querySelector<HTMLButtonElement>("button.selected");
    if (tabs && selected && tabs.scrollWidth > tabs.clientWidth) {
      tabs.scrollTo({
        left:
          selected.offsetLeft -
          tabs.offsetLeft -
          tabs.clientWidth / 2 +
          selected.clientWidth / 2,
      });
    }
  }, [symbol]);
  useEffect(() => {
    let active = true,
      timer = 0,
      controller: AbortController | null = null;
    async function read() {
      controller = new AbortController();
      let cadence = 15000;
      try {
        const response = await fetch(
          `/api/chart?symbol=${encodeURIComponent(symbol)}&timeframe=${timeframe}`,
          { cache: "no-store", signal: controller.signal },
        );
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        const body = (await response.json()) as ChartResponse;
        if (active) {
          setResult((previous) =>
            previous?.source_hash &&
            previous.source_hash === body.source_hash &&
            previous.symbol === body.symbol &&
            previous.timeframe === body.timeframe
              ? previous
              : body,
          );
          setError("");
        }
        cadence = body.available ? 60000 : 10000;
      } catch (reason) {
        if (active)
          setError(
            reason instanceof Error ? reason.message : "Fuente inaccesible",
          );
      } finally {
        if (active)
          timer = window.setTimeout(
            read,
            document.hidden ? cadence * 3 : cadence,
          );
      }
    }
    setResult(null);
    void read();
    return () => {
      active = false;
      controller?.abort();
      window.clearTimeout(timer);
    };
  }, [symbol, timeframe]);
  const rawPoints = useMemo(() => parsePoints(result?.bars ?? []), [result]);
  const points = useMemo(
    () =>
      timeframe === "1Day" || !regularOnly
        ? rawPoints
        : rawPoints.filter(isRegularBar),
    [rawPoints, regularOnly, timeframe],
  );
  const last = points.at(-1);
  const dataError = !!result?.bars.length && rawPoints.length === 0;
  const ageMinutes = result?.captured_at
    ? Math.max(
        0,
        Math.round((Date.now() - Date.parse(result.captured_at)) / 60000),
      )
    : null;
  return (
    <div className="broker-workspace">
      <section className="broker-chart-card">
        <div className="broker-chart-topline">
          <div>
            <span className="panel-kicker">MERCADO US · HISTORIAL IEX</span>
            <h2>
              {symbol}{" "}
              <small>
                {timeframe === "1Day" ? "Velas diarias" : "Velas de 5 minutos"}
              </small>
            </h2>
          </div>
          <span className="broker-chart-source">
            Alpaca IEX · solo lectura · consulta con corte ≥20 min
          </span>
        </div>
        <div
          ref={symbolTabsRef}
          className="broker-symbol-tabs"
          role="group"
          aria-label="Seleccionar activo"
        >
          {observedSymbols.map((item) => (
            <button
              key={item}
              aria-pressed={item === symbol}
              className={item === symbol ? "selected" : ""}
              onClick={() => onSymbol(item)}
            >
              {item}
            </button>
          ))}
        </div>
        <div className="broker-range-row">
          <div
            className="broker-range-tabs"
            role="group"
            aria-label="Intervalo del gráfico"
          >
            {ranges.map((item) => (
              <button
                key={item}
                aria-pressed={item === range}
                className={item === range ? "selected" : ""}
                onClick={() => setRange(item)}
              >
                {item}
              </button>
            ))}
          </div>
          {timeframe === "5Min" && (
            <div
              className="broker-session-tabs"
              role="group"
              aria-label="Sesión bursátil del gráfico"
            >
              <button
                aria-pressed={regularOnly}
                className={regularOnly ? "selected" : ""}
                onClick={() => setRegularOnly(true)}
              >
                Regular
              </button>
              <button
                aria-pressed={!regularOnly}
                className={!regularOnly ? "selected" : ""}
                onClick={() => setRegularOnly(false)}
              >
                Todas las sesiones
              </button>
            </div>
          )}
          <span>
            {points.length} de {result?.bar_count ?? "—"} barras ·{" "}
            {result?.page_count ?? "—"} páginas · hora Nueva York
          </span>
        </div>
        {error && (
          <div className="notice critical" role="alert">
            No se pudo actualizar el historial: {error}.{" "}
            {result?.available ? "Se conserva la última lectura." : ""}
          </div>
        )}
        {!result && !error && (
          <div
            className="chart-skeleton"
            aria-label="Cargando historial del gráfico"
          />
        )}
        {result && !result.available && (
          <div className="empty">
            <strong>Preparando historial</strong>
            <p>
              El servicio está descargando y verificando todas las páginas de
              los cinco activos. La vista se actualizará automáticamente.
            </p>
          </div>
        )}
        {result?.available && !points.length && (
          <div className="empty">
            <strong>
              {dataError
                ? "Serie inválida"
                : `Sin barras de ${symbol} en la sesión seleccionada`}
            </strong>
            <p>
              {dataError
                ? "Los datos no superaron la validación del gráfico."
                : "No hay barras para este activo y sesión. Prueba «Todas las sesiones». No se dibujan datos sintéticos."}
            </p>
          </div>
        )}
        {points.length > 0 && (
          <InteractiveChart
            key={`${symbol}:${timeframe}`}
            points={points}
            range={range}
            daily={timeframe === "1Day"}
            symbol={symbol}
          />
        )}
        <div className="broker-chart-meta">
          <div>
            <span>Último cierre de barra</span>
            <strong>{last ? `$${money(last.close)}` : "—"}</strong>
          </div>
          <div>
            <span>Última barra · Nueva York</span>
            <strong>
              {last ? nyDate(last.time as number, timeframe === "1Day") : "—"}
            </strong>
          </div>
          <div>
            <span>Cache histórico</span>
            <strong>
              {ageMinutes === null
                ? "Pendiente"
                : `Actualizado hace ${ageMinutes} min`}
            </strong>
          </div>
          <div>
            <span>Uso operativo</span>
            <strong>No certifica estrategia ni stream</strong>
          </div>
        </div>
      </section>
      <aside className="broker-chart-aside">
        <section className="panel">
          <div className="panel-heading">
            <div>
              <span className="panel-kicker">PROCEDENCIA</span>
              <h2>Datos del gráfico</h2>
            </div>
          </div>
          <div className="panel-content">
            <div className="broker-source-list">
              <div>
                <span>Feed</span>
                <strong>Alpaca IEX</strong>
              </div>
              <div>
                <span>Historial disponible</span>
                <strong>
                  {timeframe === "1Day"
                    ? "≈ 1 año · diario"
                    : "≈ 45 días · 5 min"}
                </strong>
              </div>
              <div>
                <span>Sesiones visibles</span>
                <strong>
                  {timeframe === "1Day"
                    ? "Velas diarias"
                    : regularOnly
                      ? "Regular · 09:30–16:00 NY"
                      : "Regular y extendida"}
                </strong>
              </div>
              <div>
                <span>Corte máximo</span>
                <strong>
                  {result?.end
                    ? nyDate(Date.parse(result.end) / 1000)
                    : "Pendiente"}
                </strong>
              </div>
              <div>
                <span>SHA-256 cache</span>
                <code>{result?.source_hash?.slice(0, 20) ?? "—"}…</code>
              </div>
            </div>
            <p>
              El feed IEX representa una bolsa, no todo el mercado US. La
              historia visual no supera los gates cuantitativos ni sustituye una
              cotización en tiempo real.
            </p>
            {result?.last_error_at && (
              <p className="chart-source-warning">
                La última actualización falló; se conserva el historial
                capturado anteriormente.
              </p>
            )}
          </div>
        </section>
      </aside>
      {points.length > 0 && (
        <details className="broker-bar-table">
          <summary>Ver las últimas 30 barras en tabla</summary>
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>Hora Nueva York</th>
                  <th className="number">Apertura</th>
                  <th className="number">Máximo</th>
                  <th className="number">Mínimo</th>
                  <th className="number">Cierre</th>
                  <th className="number">Volumen IEX</th>
                </tr>
              </thead>
              <tbody>
                {points
                  .slice(-30)
                  .reverse()
                  .map((point) => (
                    <tr key={point.time}>
                      <td>
                        {nyDate(point.time as number, timeframe === "1Day")}
                      </td>
                      <td className="number">{money(point.open)}</td>
                      <td className="number">{money(point.high)}</td>
                      <td className="number">{money(point.low)}</td>
                      <td className="number">{money(point.close)}</td>
                      <td className="number">{quantity(point.volume)}</td>
                    </tr>
                  ))}
              </tbody>
            </table>
          </div>
        </details>
      )}
    </div>
  );
}
