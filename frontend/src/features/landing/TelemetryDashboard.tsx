import { useCallback, useEffect, useMemo, useState, type RefObject } from "react";

interface TelemetryDashboardProps {
  sectionRef: RefObject<HTMLElement | null>;
  dashPortRef: RefObject<HTMLSpanElement | null>;
  conduitLinked: boolean;
  onOpenApp: () => void;
}

interface KpiItem {
  label: string;
  value: number;
  unit: string;
  delta: string;
  history: number[];
}

interface TelemetryState {
  kpis: KpiItem[];
  orchWave: number[];
  agentWave: number[];
  rings: [number, number, number];
  spectrum: number[];
  peaks: number[];
  heatmap: number[];
  radar: number[];
  radarAngle: number;
  ticker: string;
  tickCount: number;
}

const TICKER_MESSAGES = [
  "ORCH -> TELEMETRY :: 19 primary claims verified across 4 active agents",
  "VERIFY -> PORT :: 2 missing pricing figures marked explicit_gap (0 guesses)",
  "MARKET -> STREAM :: Base year 2026 sizing synchronized (regional delta +1.4%)",
  "COMPETE -> MATRIX :: 6 direct + discovered players normalized on ACV tiers",
  "VOICE -> CLUSTER :: 4 public feedback themes passed >=3 source sample gate",
];

const RADAR_AXES = ["DEMAND", "PRICE", "MOAT", "PAIN", "DIST", "REG"];

function clamp(v: number, min: number, max: number): number {
  return Math.max(min, Math.min(max, v));
}

function createInitialTelemetry(): TelemetryState {
  return {
    kpis: [
      { label: "SOURCE THROUGHPUT", value: 48.6, unit: "docs/s", delta: "+4.2%", history: [36, 42, 40, 45, 44, 49, 46, 51, 48, 49] },
      { label: "SWARM LATENCY", value: 184, unit: "ms", delta: "-11ms", history: [220, 210, 205, 198, 202, 190, 188, 195, 186, 184] },
      { label: "CLAIM VELOCITY", value: 312, unit: "clm/m", delta: "+9.1%", history: [250, 268, 274, 281, 290, 286, 298, 304, 308, 312] },
      { label: "EVIDENCE GRADE", value: 94.2, unit: "%", delta: "+0.8%", history: [89, 90, 91, 90.5, 92, 92.8, 93, 93.4, 94, 94.2] },
    ],
    orchWave: [42, 54, 48, 63, 59, 71, 66, 78, 72, 81, 75, 84, 79, 86, 82, 88],
    agentWave: [34, 40, 46, 52, 48, 60, 58, 66, 62, 70, 68, 74, 71, 76, 72, 79],
    rings: [84, 72, 91],
    spectrum: [48, 74, 62, 86, 54, 79, 68, 59],
    peaks: [58, 82, 70, 92, 64, 85, 76, 68],
    heatmap: Array.from({ length: 72 }, (_, idx) => 0.1 + ((idx * 17) % 10) * 0.08),
    radar: [0.84, 0.66, 0.78, 0.91, 0.58, 0.72],
    radarAngle: 0,
    ticker: TICKER_MESSAGES[0],
    tickCount: 1,
  };
}

function mutateTelemetry(prev: TelemetryState): TelemetryState {
  const nextTick = prev.tickCount + 1;

  const kpis = prev.kpis.map((item, idx) => {
    const jitter = idx === 1 ? (Math.random() - 0.5) * 26 : idx === 3 ? (Math.random() - 0.45) * 1.6 : (Math.random() - 0.46) * (idx === 0 ? 7.5 : 22);
    const bounds: [number, number] = idx === 0 ? [22, 84] : idx === 1 ? [115, 290] : idx === 2 ? [180, 460] : [86, 99.4];
    const nextVal = Number(clamp(item.value + jitter, bounds[0], bounds[1]).toFixed(idx === 1 || idx === 2 ? 0 : 1));
    const diff = nextVal - item.value;
    const sign = diff >= 0 ? "+" : "";
    const delta = idx === 1 ? `${sign}${Math.round(diff)}ms` : `${sign}${diff.toFixed(1)}%`;
    return {
      ...item,
      value: nextVal,
      delta,
      history: [...item.history.slice(1), nextVal],
    };
  });

  const lastOrch = prev.orchWave[prev.orchWave.length - 1];
  const lastAgent = prev.agentWave[prev.agentWave.length - 1];
  const nextOrch = clamp(lastOrch + (Math.random() - 0.48) * 18, 26, 95);
  const nextAgent = clamp(lastAgent + (Math.random() - 0.48) * 16, 20, 88);

  const spectrum = prev.spectrum.map((val) => clamp(Math.round(val + (Math.random() - 0.5) * 34), 16, 96));
  const peaks = spectrum.map((val, i) => Math.max(val + 3, prev.peaks[i] - 4));

  const heatmap = prev.heatmap.map((cell) => {
    if (Math.random() < 0.28) {
      return Number(clamp(0.08 + Math.random() * 0.9, 0.08, 0.98).toFixed(2));
    }
    return Number(clamp(cell * 0.94, 0.08, 0.95).toFixed(2));
  });

  const radar = prev.radar.map((val) => Number(clamp(val + (Math.random() - 0.5) * 0.14, 0.34, 0.96).toFixed(2)));
  const rings: [number, number, number] = [
    Math.round(clamp(prev.rings[0] + (Math.random() - 0.5) * 12, 48, 97)),
    Math.round(clamp(prev.rings[1] + (Math.random() - 0.5) * 14, 42, 95)),
    Math.round(clamp(prev.rings[2] + (Math.random() - 0.5) * 8, 68, 99)),
  ];

  return {
    kpis,
    orchWave: [...prev.orchWave.slice(1), nextOrch],
    agentWave: [...prev.agentWave.slice(1), nextAgent],
    rings,
    spectrum,
    peaks,
    heatmap,
    radar,
    radarAngle: (prev.radarAngle + 36) % 360,
    ticker: TICKER_MESSAGES[nextTick % TICKER_MESSAGES.length],
    tickCount: nextTick,
  };
}

function buildPolylinePoints(values: number[], width: number, height: number, minVal?: number, maxVal?: number): string {
  const min = minVal ?? Math.min(...values);
  const max = maxVal ?? Math.max(...values);
  const span = Math.max(max - min, 1);
  return values
    .map((v, i) => {
      const x = (i / Math.max(values.length - 1, 1)) * width;
      const y = height - ((v - min) / span) * (height - 6) - 3;
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .join(" ");
}

export function TelemetryDashboard({ sectionRef, dashPortRef, conduitLinked, onOpenApp }: TelemetryDashboardProps) {
  const [data, setData] = useState<TelemetryState>(() => createInitialTelemetry());
  const [frozen, setFrozen] = useState(false);

  const handleMutate = useCallback(() => {
    setData((prev) => mutateTelemetry(prev));
  }, []);

  useEffect(() => {
    if (frozen) return;
    const id = window.setInterval(() => {
      setData((prev) => mutateTelemetry(prev));
    }, 1150);
    return () => window.clearInterval(id);
  }, [frozen]);

  const waveGeom = useMemo(() => {
    const w = 520;
    const h = 152;
    const orchPts = buildPolylinePoints(data.orchWave, w, h, 0, 100);
    const agentPts = buildPolylinePoints(data.agentWave, w, h, 0, 100);
    const orchArea = `0,${h} ${orchPts} ${w},${h}`;
    const lastY = h - (data.orchWave[data.orchWave.length - 1] / 100) * (h - 6) - 3;
    return { w, h, orchPts, agentPts, orchArea, lastY };
  }, [data.orchWave, data.agentWave]);

  const radarPolygon = useMemo(() => {
    const cx = 74;
    const cy = 74;
    const maxR = 52;
    return data.radar
      .map((val, i) => {
        const angle = (Math.PI * 2 * i) / data.radar.length - Math.PI / 2;
        const x = cx + Math.cos(angle) * maxR * val;
        const y = cy + Math.sin(angle) * maxR * val;
        return `${x.toFixed(1)},${y.toFixed(1)}`;
      })
      .join(" ");
  }, [data.radar]);

  const compositeScore = Math.round((data.rings[0] + data.rings[1] + data.rings[2]) / 3);

  return (
    <section
      id="lp-page-telemetry"
      ref={sectionRef}
      className="lp-page-dash"
      aria-label="Live orchestrator telemetry dashboard"
    >
      <div className="lp-dash-shell">
        <span
          ref={dashPortRef}
          className={`lp-dash-port ${conduitLinked ? "lp-dash-port-linked" : ""}`}
          aria-hidden="true"
        />

        <header className="lp-dash-header">
          <div>
            <div className="lp-dash-link-badge">
              <span className="lp-orch-dot" />
              <span>{conduitLinked ? "ORCHESTRATOR LINKED // LIVE STREAM" : "AWAITING ORCHESTRATOR CONDUIT"}</span>
            </div>
            <h2 className="lp-dash-title">Live Evidence Telemetry</h2>
          </div>

          <div className="lp-dash-controls">
            <button type="button" className="lp-btn-ghost" onClick={handleMutate}>
              Mutate Pulse
            </button>
            <button type="button" className="lp-btn-ghost" onClick={() => setFrozen((f) => !f)}>
              {frozen ? "Resume Stream" : "Freeze Stream"}
            </button>
          </div>
        </header>

        {/* 4 Live KPI Cards with Scrolling Sparklines */}
        <div className="lp-kpi-grid">
          {data.kpis.map((kpi) => (
            <article key={kpi.label} className="lp-card">
              <div className="lp-kpi-top">
                <span>{kpi.label}</span>
                <span className="lp-kpi-delta">{kpi.delta}</span>
              </div>
              <div className="lp-kpi-value">
                {kpi.value}
                <span className="lp-kpi-unit">{kpi.unit}</span>
              </div>
              <svg className="lp-sparkline" viewBox="0 0 140 30" preserveAspectRatio="none" aria-hidden="true">
                <polyline
                  fill="none"
                  stroke="#FFFFFF"
                  strokeWidth="1.5"
                  points={buildPolylinePoints(kpi.history, 140, 30)}
                />
              </svg>
            </article>
          ))}
        </div>

        {/* Top Bento: Dual-Series Waveform Area Chart + Concentric Radial Saturation Gauges */}
        <div className="lp-bento-top">
          <article className="lp-card">
            <div className="lp-card-head">
              <strong>ORCHESTRATOR vs AGENT WAVEFORM</strong>
              <span>SOLID: ORCH · DASHED: AGENTS</span>
            </div>
            <svg
              className="lp-chart-svg"
              viewBox={`0 0 ${waveGeom.w} ${waveGeom.h}`}
              height="156"
              preserveAspectRatio="none"
              aria-label="Orchestrator and agent live waveform chart"
            >
              <defs>
                <linearGradient id="lpWaveFill" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stopColor="#FFFFFF" stopOpacity="0.28" />
                  <stop offset="100%" stopColor="#FFFFFF" stopOpacity="0" />
                </linearGradient>
              </defs>
              {[38, 76, 114].map((y) => (
                <line key={y} x1="0" y1={y} x2={waveGeom.w} y2={y} stroke="rgba(255,255,255,0.08)" strokeWidth="1" />
              ))}
              <polygon points={waveGeom.orchArea} fill="url(#lpWaveFill)" />
              <polyline fill="none" stroke="rgba(255,255,255,0.55)" strokeWidth="1.5" strokeDasharray="4 4" points={waveGeom.agentPts} />
              <polyline fill="none" stroke="#FFFFFF" strokeWidth="2" points={waveGeom.orchPts} />
              <circle cx={waveGeom.w} cy={waveGeom.lastY} r="4" fill="#FFFFFF" />
            </svg>
          </article>

          <article className="lp-card">
            <div className="lp-card-head">
              <strong>STAGE SATURATION</strong>
              <span>COMPOSITE {compositeScore}%</span>
            </div>
            <div className="lp-radial-wrap">
              <svg width="144" height="144" viewBox="0 0 144 144" aria-label="Stage saturation concentric gauges">
                {[
                  { r: 58, val: data.rings[0], opacity: 1 },
                  { r: 44, val: data.rings[1], opacity: 0.72 },
                  { r: 30, val: data.rings[2], opacity: 0.48 },
                ].map((ring) => {
                  const c = 2 * Math.PI * ring.r;
                  const offset = c * (1 - ring.val / 100);
                  return (
                    <g key={ring.r}>
                      <circle cx="72" cy="72" r={ring.r} fill="none" stroke="rgba(255,255,255,0.1)" strokeWidth="6" />
                      <circle
                        cx="72"
                        cy="72"
                        r={ring.r}
                        fill="none"
                        stroke="#FFFFFF"
                        strokeOpacity={ring.opacity}
                        strokeWidth="6"
                        strokeLinecap="round"
                        strokeDasharray={c}
                        strokeDashoffset={offset}
                        transform="rotate(-90 72 72)"
                        style={{ transition: "stroke-dashoffset 0.55s ease" }}
                      />
                    </g>
                  );
                })}
                <text x="72" y="76" textAnchor="middle" fill="#FFFFFF" fontSize="16" fontWeight="700" fontFamily="monospace">
                  {compositeScore}%
                </text>
              </svg>

              <div className="lp-radial-legend">
                <div className="lp-radial-row">
                  <span>MARKET</span>
                  <strong>{data.rings[0]}%</strong>
                </div>
                <div className="lp-radial-row">
                  <span>COMPETE</span>
                  <strong>{data.rings[1]}%</strong>
                </div>
                <div className="lp-radial-row">
                  <span>VERIFY</span>
                  <strong>{data.rings[2]}%</strong>
                </div>
              </div>
            </div>
          </article>
        </div>

        {/* Bottom Bento: 8-Channel Spectrum + 72-Cell Heatmap + 6-Axis Radar */}
        <div className="lp-bento-bottom">
          <article className="lp-card">
            <div className="lp-card-head">
              <strong>8-CHANNEL SIGNAL SPECTRUM</strong>
              <span>PEAK HOLD</span>
            </div>
            <div className="lp-spectrum" aria-label="8-channel live spectrum bar chart">
              {data.spectrum.map((val, idx) => (
                <div key={idx} className="lp-spec-col">
                  <div className="lp-spec-track">
                    <div className="lp-spec-bar" style={{ height: `${val}%` }} />
                    <div className="lp-spec-peak" style={{ bottom: `${Math.min(98, data.peaks[idx])}%` }} />
                  </div>
                  <span className="lp-spec-lbl">C{idx + 1}</span>
                </div>
              ))}
            </div>
          </article>

          <article className="lp-card">
            <div className="lp-card-head">
              <strong>EVIDENCE SHARD MATRIX</strong>
              <span>72 CELLS</span>
            </div>
            <div className="lp-heatmap" aria-label="72-cell evidence shard heatmap">
              {data.heatmap.map((opacity, idx) => (
                <span key={idx} className="lp-heat-cell" style={{ opacity }} />
              ))}
            </div>
          </article>

          <article className="lp-card">
            <div className="lp-card-head">
              <strong>6-AXIS FEASIBILITY RADAR</strong>
              <span>SCAN {data.radarAngle}°</span>
            </div>
            <div style={{ display: "flex", justifyContent: "center" }}>
              <svg width="148" height="148" viewBox="0 0 148 148" aria-label="6-axis feasibility balance radar">
                {[18, 35, 52].map((r) => (
                  <circle key={r} cx="74" cy="74" r={r} fill="none" stroke="rgba(255,255,255,0.12)" strokeWidth="1" />
                ))}
                {RADAR_AXES.map((label, i) => {
                  const a = (Math.PI * 2 * i) / RADAR_AXES.length - Math.PI / 2;
                  const x2 = 74 + Math.cos(a) * 52;
                  const y2 = 74 + Math.sin(a) * 52;
                  const lx = 74 + Math.cos(a) * 64;
                  const ly = 74 + Math.sin(a) * 64 + 3;
                  return (
                    <g key={label}>
                      <line x1="74" y1="74" x2={x2} y2={y2} stroke="rgba(255,255,255,0.14)" strokeWidth="1" />
                      <text x={lx} y={ly} textAnchor="middle" fill="rgba(255,255,255,0.58)" fontSize="7.5" fontFamily="monospace">
                        {label}
                      </text>
                    </g>
                  );
                })}
                <line
                  x1="74"
                  y1="74"
                  x2={74 + Math.cos(((data.radarAngle - 90) * Math.PI) / 180) * 52}
                  y2={74 + Math.sin(((data.radarAngle - 90) * Math.PI) / 180) * 52}
                  stroke="rgba(255,255,255,0.45)"
                  strokeWidth="1.2"
                />
                <polygon
                  points={radarPolygon}
                  fill="rgba(255,255,255,0.22)"
                  stroke="#FFFFFF"
                  strokeWidth="1.6"
                  style={{ transition: "all 0.45s ease" }}
                />
              </svg>
            </div>
          </article>
        </div>

        {/* Live Ticker + Direct Workspace Launch */}
        <footer className="lp-dash-footer">
          <div className="lp-dash-ticker">
            <span className="lp-orch-dot" />
            <span>{data.ticker}</span>
          </div>
          <button type="button" className="lp-dash-cta" onClick={onOpenApp}>
            Open Research Workspace ↗
          </button>
        </footer>
      </div>
    </section>
  );
}
