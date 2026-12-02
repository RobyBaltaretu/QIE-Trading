import { useEffect, useRef, useState } from 'react';

type Bar = { timestamp: string; open: string; high: string; low: string; close: string; volume: string; source: string; minute: number };
type BarResult = { symbol: string; source: string; verified: boolean; head_hash: string | null; unrepaired_gap_count: number; bars: Bar[] };
type AuditEvent = { sequence: number; run_id: string; component: string; severity: string; code: string; occurred_at: string; event_hash: string };
type AuditResult = { source: string; verified: boolean; head_hash: string | null; events: AuditEvent[]; next_before: number | null };
export const observedSymbols = ['SPY', 'AAPL', 'MSFT', 'NVDA', 'QQQ'] as const;

function price(value: string) { return Number(value).toLocaleString('es-ES', { minimumFractionDigits: 2, maximumFractionDigits: 4 }); }

function CandleCanvas({ bars, symbol }: { bars: Bar[]; symbol: string }) {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const canvas = ref.current;
    if (!canvas || bars.length === 0) return;
    const draw = () => {
      const bounds = canvas.getBoundingClientRect();
      const width = Math.max(1, bounds.width), height = Math.max(1, bounds.height);
      const ratio = Math.min(window.devicePixelRatio || 1, 2);
      canvas.width = Math.round(width * ratio);
      canvas.height = Math.round(height * ratio);
      const ctx = canvas.getContext('2d');
      if (!ctx) return;
      ctx.scale(ratio, ratio);
      const left = 18, right = 76, top = 18, bottom = 39;
      const plotWidth = width - left - right, plotHeight = height - top - bottom;
      const lows = bars.map(b => Number(b.low)), highs = bars.map(b => Number(b.high));
      const minimum = Math.min(...lows), maximum = Math.max(...highs);
      if (!Number.isFinite(minimum) || !Number.isFinite(maximum) || plotWidth <= 0) return;
      const range = Math.max(maximum - minimum, 0.01);
      const low = minimum - range * .08, high = maximum + range * .08;
      const y = (value: number) => top + (high - value) / (high - low) * plotHeight;
      ctx.clearRect(0, 0, width, height);
      ctx.font = '11px ui-monospace, Consolas, monospace';
      for (let i = 0; i <= 4; i++) {
        const value = low + (high - low) * (4 - i) / 4;
        const lineY = top + plotHeight * i / 4;
        ctx.strokeStyle = '#294258'; ctx.lineWidth = 1;
        ctx.beginPath(); ctx.moveTo(left, lineY + .5); ctx.lineTo(width - right + 8, lineY + .5); ctx.stroke();
        ctx.fillStyle = '#b2c4d5'; ctx.fillText(price(String(value)), width - right + 15, lineY + 4);
      }
      const step = plotWidth / bars.length;
      const bodyWidth = Math.max(2, Math.min(12, step * .58));
      bars.forEach((bar, index) => {
        const x = left + step * (index + .5);
        const open = Number(bar.open), close = Number(bar.close);
        if (!Number.isFinite(open) || !Number.isFinite(close)) return;
        const up = close >= open;
        ctx.strokeStyle = up ? '#77d7b3' : '#ff8f9d';
        ctx.fillStyle = ctx.strokeStyle;
        ctx.lineWidth = 1.5;
        ctx.beginPath(); ctx.moveTo(x, y(Number(bar.high))); ctx.lineTo(x, y(Number(bar.low))); ctx.stroke();
        ctx.fillRect(x - bodyWidth / 2, Math.min(y(open), y(close)), bodyWidth, Math.max(2, Math.abs(y(open) - y(close))));
      });
      ctx.fillStyle = '#b2c4d5';
      const first = new Date(bars[0].timestamp), last = new Date(bars[bars.length - 1].timestamp);
      ctx.fillText(first.toLocaleString('es-ES', { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' }), left, height - 12);
      const end = last.toLocaleString('es-ES', { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' });
      ctx.fillText(end, Math.max(left, width - right - ctx.measureText(end).width), height - 12);
    };
    const observer = new ResizeObserver(() => requestAnimationFrame(draw));
    observer.observe(canvas);
    const frame = requestAnimationFrame(draw);
    return () => { observer.disconnect(); cancelAnimationFrame(frame); };
  }, [bars]);
  return <canvas ref={ref} className="candle-canvas" role="img" aria-label={`${symbol}: gráfico de ${bars.length} barras de minuto persistidas; los valores están en la tabla adjunta`} />;
}

export function MarketReadView({ symbol, onSymbol }: { symbol: string; onSymbol: (value: string) => void }) {
  const [result, setResult] = useState<BarResult | null>(null);
  const [error, setError] = useState('');
  useEffect(() => {
    let active = true; let timer = 0; let controller: AbortController | null = null;
    async function read() {
      controller = new AbortController();
      try {
        const response = await fetch(`/api/bars?symbol=${encodeURIComponent(symbol)}`, { cache: 'no-store', signal: controller.signal });
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        const body = await response.json() as BarResult;
        if (active) { setResult(body); setError(''); }
      } catch (e) { if (active) setError(e instanceof Error ? e.message : 'Fuente inaccesible'); }
      finally { if (active) timer = window.setTimeout(read, document.hidden ? 30000 : 15000); }
    }
    setResult(null); read();
    return () => { active = false; controller?.abort(); window.clearTimeout(timer); };
  }, [symbol]);
  const bars = result?.bars ?? [];
  const last = bars.at(-1);
  return <div className="market-layout">
    <section className="card market-main" aria-labelledby="chart-title">
      <div className="card-head"><h2 id="chart-title">Barras de minuto · {symbol}</h2><span>Alpaca IEX / ledger local</span></div>
      <div className="card-body">
        <div className="market-toolbar"><label htmlFor="symbol-select">Símbolo observado</label><select id="symbol-select" value={symbol} onChange={e => onSymbol(e.target.value)}>{observedSymbols.map(s => <option key={s}>{s}</option>)}</select><span className="market-tag">LECTURA · NO ELEGIBILIDAD</span></div>
        {error && <div role="alert" className="notice critical">No se pudieron leer las barras verificadas: {error}</div>}
        {result && result.unrepaired_gap_count > 0 && <div role="status" className="notice critical">{result.unrepaired_gap_count} gap(s) sin reparar en {symbol}. La serie puede ser discontinua y no es apta para decisiones de trading.</div>}
        {!result && !error && <div className="chart-skeleton" aria-label="Cargando barras" />}
        {result && bars.length === 0 && <div className="empty"><span aria-hidden="true">⌁</span><strong>Sin barras persistidas para {symbol}</strong><p>El gráfico se activará cuando el servicio de streams registre datos verificables. No se dibuja una curva sintética.</p></div>}
        {bars.length > 0 && <><div className="chart-meta"><div><span>Último cierre observado</span><strong className="numeric">${price(last!.close)}</strong></div><div><span>Última barra</span><strong>{new Date(last!.timestamp).toLocaleString('es-ES')}</strong></div><div><span>Integridad</span><strong>{result?.verified ? '✓ Cadena verificada' : 'Pendiente'}</strong></div></div><CandleCanvas bars={bars} symbol={symbol}/><details className="raw-bars"><summary>Ver las últimas barras en tabla</summary><div className="table-wrap"><table><thead><tr><th>Hora</th><th className="numeric">Apertura</th><th className="numeric">Máximo</th><th className="numeric">Mínimo</th><th className="numeric">Cierre</th><th className="numeric">Volumen</th><th>Fuente</th></tr></thead><tbody>{bars.slice(-12).reverse().map(b => <tr key={b.minute}><td>{new Date(b.timestamp).toLocaleString('es-ES')}</td><td className="numeric">{price(b.open)}</td><td className="numeric">{price(b.high)}</td><td className="numeric">{price(b.low)}</td><td className="numeric">{price(b.close)}</td><td className="numeric">{Number(b.volume).toLocaleString('es-ES')}</td><td>{b.source}</td></tr>)}</tbody></table></div></details></>}
      </div>
    </section>
    <aside className="market-aside"><section className="card"><div className="card-head"><h2>Contexto de la fuente</h2></div><div className="card-body"><p>Hasta 240 barras por lectura. Solo incluye registros locales del stream y reparaciones históricas; la cadena se verifica antes de mostrarlos.</p><p>La presencia de barras no supera los gates de disponibilidad, certificación o stream actual.</p><p>Gaps sin reparar: <strong>{result?.unrepaired_gap_count ?? '—'}</strong></p>{result?.head_hash && <div className="source-hash">Head SHA-256 <code>{result.head_hash.slice(0, 20)}…</code></div>}</div></section></aside>
  </div>;
}

export function AuditReadView() {
  const [events, setEvents] = useState<AuditEvent[]>([]);
  const [next, setNext] = useState<number | null>(null);
  const [verified, setVerified] = useState<boolean | null>(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  async function load(before?: number) {
    setBusy(true);
    try {
      const url = before ? `/api/audit?before=${before}` : '/api/audit';
      const response = await fetch(url, { cache: 'no-store' });
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const body = await response.json() as AuditResult;
      setEvents(previous => before ? [...previous, ...body.events] : body.events);
      setNext(body.next_before); setVerified(body.verified); setError('');
    } catch (e) { setError(e instanceof Error ? e.message : 'Fuente inaccesible'); }
    finally { setBusy(false); }
  }
  useEffect(() => { void load(); }, []);
  return <section className="card"><div className="card-head"><h2>Timeline de auditoría paper</h2><span>{verified ? '✓ Cadena verificada' : 'Ledger local'}</span></div><div className="card-body">
    {error && <div role="alert" className="notice critical">No se pudo verificar el ledger: {error}</div>}
    {!events.length && !busy && !error && <div className="empty"><span aria-hidden="true">◇</span><strong>Sin eventos de auditoría</strong><p>Los eventos aparecerán cuando los componentes paper registren actividad.</p></div>}
    {!!events.length && <ol className="audit-list">{events.map(event => <li key={event.sequence}><span className={`severity severity-${event.severity.toLowerCase()}`}>{event.severity}</span><div><strong>{event.code}</strong><span>{event.component} · {new Date(event.occurred_at).toLocaleString('es-ES')}</span><code>{event.event_hash.slice(0, 16)}…</code></div><small>#{event.sequence}</small></li>)}</ol>}
    {next && <button className="secondary-action" disabled={busy} onClick={() => void load(next)}>{busy ? 'Cargando…' : 'Ver eventos anteriores'}</button>}
  </div></section>;
}
