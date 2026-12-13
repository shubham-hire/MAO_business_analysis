import { useCallback, useEffect, useRef, useState, type MouseEvent as ReactMouseEvent } from "react";
import { ParticleFieldCanvas, type FieldConfig, type FieldTelemetry } from "./ParticleFieldCanvas";
import { SwarmSection } from "./SwarmSection";
import { TelemetryDashboard } from "./TelemetryDashboard";
import "./landingPage.css";

export interface LandingPageProps {
  onOpenApp: () => void;
}

interface ConduitState {
  visible: boolean;
  path: string;
  length: number;
  progress: number;
  tipX: number;
  tipY: number;
  linked: boolean;
  pulseX: number;
  pulseY: number;
}

const DEFAULT_FIELD_CONFIG: FieldConfig = {
  maxDistance: 155,
  particleCount: 115,
  particleSize: 2.2,
  driftSpeed: 0.28,
  lineWidth: 3,
  showRadiusRing: false,
};

function cubicPoint(
  t: number,
  x0: number,
  y0: number,
  cx1: number,
  cy1: number,
  cx2: number,
  cy2: number,
  x1: number,
  y1: number,
): { x: number; y: number } {
  const u = 1 - t;
  const tt = t * t;
  const uu = u * u;
  const uuu = uu * u;
  const ttt = tt * t;
  return {
    x: uuu * x0 + 3 * uu * t * cx1 + 3 * u * tt * cx2 + ttt * x1,
    y: uuu * y0 + 3 * uu * t * cy1 + 3 * u * tt * cy2 + ttt * y1,
  };
}

export function LandingPage({ onOpenApp }: LandingPageProps) {
  const heroRef = useRef<HTMLElement | null>(null);
  const swarmRef = useRef<HTMLElement | null>(null);
  const dashRef = useRef<HTMLElement | null>(null);
  const orchPortRef = useRef<HTMLSpanElement | null>(null);
  const dashPortRef = useRef<HTMLSpanElement | null>(null);
  const orbWrapRef = useRef<HTMLDivElement | null>(null);

  const [activePage, setActivePage] = useState<1 | 2 | 3>(1);
  const [zenMode, setZenMode] = useState(false);
  const [fieldOpen, setFieldOpen] = useState(false);
  const [cmdOpen, setCmdOpen] = useState(false);
  const [fieldConfig, setFieldConfig] = useState<FieldConfig>(DEFAULT_FIELD_CONFIG);
  const [scatterSeed, setScatterSeed] = useState(0);
  const [rebuildTrigger, setRebuildTrigger] = useState(0);
  const [telemetry, setTelemetry] = useState<FieldTelemetry>({
    x: 0,
    y: 0,
    attached: 0,
    pointerActive: false,
  });

  const [orbOffset, setOrbOffset] = useState<{ x: number; y: number }>({ x: 0, y: 0 });

  const [conduit, setConduit] = useState<ConduitState>({
    visible: false,
    path: "",
    length: 400,
    progress: 0,
    tipX: 0,
    tipY: 0,
    linked: false,
    pulseX: 0,
    pulseY: 0,
  });
  const conduitPointsRef = useRef<{
    x0: number;
    y0: number;
    cx1: number;
    cy1: number;
    cx2: number;
    cy2: number;
    x1: number;
    y1: number;
    linked: boolean;
  } | null>(null);

  const scrollToPage = useCallback((page: 1 | 2 | 3) => {
    const target = page === 1 ? heroRef.current : page === 2 ? swarmRef.current : dashRef.current;
    if (target && typeof target.scrollIntoView === "function") {
      target.scrollIntoView({ behavior: "smooth", block: "start" });
    }
    setActivePage(page);
  }, []);

  const updateConduitAndPage = useCallback(() => {
    const vh = window.innerHeight || 800;
    const swarmEl = swarmRef.current;
    const dashEl = dashRef.current;

    if (dashEl) {
      const dashRect = dashEl.getBoundingClientRect();
      const swarmRect = swarmEl?.getBoundingClientRect();
      if (dashRect.top < vh * 0.45) {
        setActivePage(3);
      } else if (swarmRect && swarmRect.top < vh * 0.45) {
        setActivePage(2);
      } else {
        setActivePage(1);
      }
    }

    const orchEl = orchPortRef.current;
    const portEl = dashPortRef.current;
    if (!orchEl || !portEl) return;

    const a = orchEl.getBoundingClientRect();
    const b = portEl.getBoundingClientRect();
    if (a.width === 0 && b.width === 0) return;

    const x0 = a.left + a.width / 2;
    const y0 = a.top + a.height / 2;
    const x1 = b.left + b.width / 2;
    const y1 = b.top + b.height / 2;

    const progress = Math.max(0, Math.min(1, (vh * 1.08 - b.top) / (vh * 0.72)));
    const visible = progress > 0.02 && b.bottom > -200 && a.top < vh + 240;

    const dy = Math.max(120, Math.abs(y1 - y0) * 0.48);
    const cx1 = x0;
    const cy1 = y0 + dy;
    const cx2 = x1;
    const cy2 = y1 - dy;
    const path = `M ${x0.toFixed(1)} ${y0.toFixed(1)} C ${cx1.toFixed(1)} ${cy1.toFixed(1)}, ${cx2.toFixed(1)} ${cy2.toFixed(1)}, ${x1.toFixed(1)} ${y1.toFixed(1)}`;
    const approxLength = Math.hypot(x1 - x0, y1 - y0) * 1.22;
    const tip = cubicPoint(progress, x0, y0, cx1, cy1, cx2, cy2, x1, y1);
    const linked = progress >= 0.94;

    conduitPointsRef.current = { x0, y0, cx1, cy1, cx2, cy2, x1, y1, linked };

    setConduit((prev) => ({
      ...prev,
      visible,
      path,
      length: approxLength,
      progress,
      tipX: tip.x,
      tipY: tip.y,
      linked,
    }));
  }, []);

  useEffect(() => {
    updateConduitAndPage();
    window.addEventListener("scroll", updateConduitAndPage, { passive: true });
    window.addEventListener("resize", updateConduitAndPage);
    return () => {
      window.removeEventListener("scroll", updateConduitAndPage);
      window.removeEventListener("resize", updateConduitAndPage);
    };
  }, [updateConduitAndPage]);

  useEffect(() => {
    if (!conduit.linked || !conduit.visible) return;
    let rafId = 0;
    let t = 0;

    const animatePulse = () => {
      const pts = conduitPointsRef.current;
      if (pts && pts.linked) {
        t = (t + 0.014) % 1;
        const p = cubicPoint(t, pts.x0, pts.y0, pts.cx1, pts.cy1, pts.cx2, pts.cy2, pts.x1, pts.y1);
        setConduit((prev) => ({ ...prev, pulseX: p.x, pulseY: p.y }));
      }
      rafId = window.requestAnimationFrame(animatePulse);
    };

    rafId = window.requestAnimationFrame(animatePulse);
    return () => window.cancelAnimationFrame(rafId);
  }, [conduit.linked, conduit.visible]);

  useEffect(() => {
    const handleKeyDown = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setCmdOpen((open) => !open);
      } else if (event.key === "Escape") {
        setCmdOpen(false);
        setFieldOpen(false);
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, []);

  const handleOrbMove = (event: ReactMouseEvent<HTMLDivElement>) => {
    const wrap = orbWrapRef.current;
    if (!wrap) return;
    const rect = wrap.getBoundingClientRect();
    const dx = event.clientX - (rect.left + rect.width / 2);
    const dy = event.clientY - (rect.top + rect.height / 2);
    setOrbOffset({ x: dx * 0.24, y: dy * 0.24 });
  };

  const resetOrb = () => setOrbOffset({ x: 0, y: 0 });

  const signalBarsLit = Math.min(5, Math.ceil(telemetry.attached / 3));

  return (
    <div className={`lp-root ${zenMode ? "lp-zen" : ""}`}>
      {/* Continuous Pure Black & White Particle Tether Field */}
      <ParticleFieldCanvas
        config={fieldConfig}
        scatterSeed={scatterSeed}
        onTelemetry={setTelemetry}
      />

      {/* Scroll-Animated Pure-White Conduit Line: Orchestrator (Page 02) -> Dashboard (Page 03) */}
      {conduit.visible && (
        <svg className="lp-conduit-overlay" aria-hidden="true">
          <defs>
            <filter id="lpConduitGlow" x="-40%" y="-40%" width="180%" height="180%">
              <feGaussianBlur stdDeviation="3.5" result="blur" />
              <feMerge>
                <feMergeNode in="blur" />
                <feMergeNode in="SourceGraphic" />
              </feMerge>
            </filter>
          </defs>
          <path
            d={conduit.path}
            fill="none"
            stroke="#FFFFFF"
            strokeWidth="2.4"
            strokeLinecap="round"
            strokeDasharray={conduit.length}
            strokeDashoffset={conduit.length * (1 - conduit.progress)}
            filter="url(#lpConduitGlow)"
          />
          {!conduit.linked && (
            <circle cx={conduit.tipX} cy={conduit.tipY} r="5.5" fill="#FFFFFF" filter="url(#lpConduitGlow)" />
          )}
          {conduit.linked && (
            <circle cx={conduit.pulseX} cy={conduit.pulseY} r="4.5" fill="#FFFFFF" filter="url(#lpConduitGlow)" />
          )}
        </svg>
      )}

      {/* Top Spatial HUD Bar */}
      <header className="lp-hud-top">
        <button type="button" className="lp-brand" onClick={() => scrollToPage(1)} aria-label="Tracer home">
          <span className="lp-brand-name">TRACER</span>
        </button>

        <nav className="lp-hud-nav" aria-label="Landing page sections">
          <button
            type="button"
            className={`lp-nav-btn ${activePage === 1 ? "lp-nav-btn-active" : ""}`}
            onClick={() => scrollToPage(1)}
          >
            01 Index
          </button>
          <button
            type="button"
            className={`lp-nav-btn ${activePage === 2 ? "lp-nav-btn-active" : ""}`}
            onClick={() => scrollToPage(2)}
          >
            02 Agents
          </button>
          <button
            type="button"
            className={`lp-nav-btn ${activePage === 3 ? "lp-nav-btn-active" : ""}`}
            onClick={() => scrollToPage(3)}
          >
            03 Telemetry
          </button>
          <button type="button" className="lp-nav-cta" onClick={onOpenApp}>
            Open App ↗
          </button>
        </nav>
      </header>

      {/* Right-Edge Vertical 01 / 02 / 03 Page Rail */}
      <aside className="lp-page-rail" aria-label="Page navigation">
        {([1, 2, 3] as const).map((num) => (
          <button
            key={num}
            type="button"
            className={`lp-rail-step ${activePage === num ? "lp-rail-step-active" : ""}`}
            onClick={() => scrollToPage(num)}
          >
            <span>0{num}</span>
            <span className="lp-rail-line" aria-hidden="true" />
          </button>
        ))}
      </aside>

      {/* Main 3-Page Vertical Experience */}
      <main className="lp-main">
        {/* PAGE 01 — SPATIAL MONOCHROME HERO */}
        <section id="lp-page-hero" ref={heroRef} className="lp-page-hero" aria-label="Overview">
          <div className="lp-hero-stage">
            <div className="lp-hero-copy">
              <div className="lp-kicker">
                <span className="lp-kicker-bar" aria-hidden="true" />
                <span>MARKET FEASIBILITY</span>
              </div>
              <h1 className="lp-hero-title">
                Find out if your product idea has a market,
                <span className="lp-hero-title-subtle">with proof.</span>
              </h1>
              <p className="lp-hero-desc">
                Describe your product. Research agents gather primary sources, verify every figure, and keep missing
                data visible — never guessed.
              </p>
            </div>

            {/* Magnetic Orbital Primary CTA */}
            <div
              ref={orbWrapRef}
              className="lp-orb-wrap"
              onMouseMove={handleOrbMove}
              onMouseLeave={resetOrb}
            >
              <span className="lp-orb-ring" aria-hidden="true" />
              <span className="lp-orb-ring-inner" aria-hidden="true" />
              <button
                type="button"
                className="lp-orb-btn"
                style={{ transform: `translate3d(${orbOffset.x.toFixed(1)}px, ${orbOffset.y.toFixed(1)}px, 0)` }}
                onClick={onOpenApp}
              >
                <span className="lp-orb-label">Start a research run</span>
                <span className="lp-orb-arrow" aria-hidden="true">
                  ↗
                </span>
              </button>
            </div>
          </div>
        </section>

        {/* PAGE 02 — UNSTRUCTURED SCATTERED MACBOOK AGENT SWARM + MULTI-CURSOR REBUILD */}
        <SwarmSection
          sectionRef={swarmRef}
          orchPortRef={orchPortRef}
          rebuildTrigger={rebuildTrigger}
          onLayoutMove={updateConduitAndPage}
        />

        {/* PAGE 03 — LIVE MUTATING TELEMETRY DASHBOARD */}
        <TelemetryDashboard
          sectionRef={dashRef}
          dashPortRef={dashPortRef}
          conduitLinked={conduit.linked}
          onOpenApp={onOpenApp}
        />

        <footer className="lp-site-footer" aria-label="Site footer">
          <div className="lp-site-footer-inner">
            <div className="lp-footer-rule" aria-hidden="true">
              <span className="lp-footer-node" />
            </div>

            <div className="lp-footer-main">
              <div className="lp-footer-brand">
                <span className="lp-footer-kicker">04 // END OF STREAM</span>
                <h2 className="lp-footer-headline">
                  Test your market thesis <span>before building.</span>
                </h2>
                <p>
                  Primary sources linked to every claim. Missing data left visible rather than guessed.
                </p>
              </div>

              <div className="lp-footer-cta-group">
                <button type="button" className="lp-btn-ghost" onClick={() => scrollToPage(1)}>
                  Back to top ↑
                </button>
                <button type="button" className="lp-dash-cta" onClick={onOpenApp}>
                  Open Workspace ↗
                </button>
              </div>
            </div>

            <div className="lp-footer-nav" aria-label="Footer navigation">
              <button type="button" onClick={() => scrollToPage(1)}>
                01 Index
              </button>
              <button type="button" onClick={() => scrollToPage(2)}>
                02 Agents
              </button>
              <button type="button" onClick={() => scrollToPage(3)}>
                03 Telemetry
              </button>
              <button type="button" onClick={() => setScatterSeed((s) => s + 1)}>
                Re-scatter Field
              </button>
            </div>

            <div className="lp-footer-bottom">
              <div className="lp-footer-meta">
                <span>TRACER</span>
                <span>Market feasibility only</span>
                <span>Deterministic verification</span>
              </div>
              <span className="lp-footer-copy">2026</span>
            </div>
          </div>
        </footer>
      </main>

      {/* Bottom Spatial Telemetry HUD & Field Controls */}
      <div className="lp-hud-bottom" role="region" aria-label="Telemetry HUD">
        <div className="lp-hud-telemetry" aria-label="Particle tether telemetry">
          <span>
            X <strong>{String(telemetry.x).padStart(4, "0")}</strong> · Y{" "}
            <strong>{String(telemetry.y).padStart(4, "0")}</strong>
          </span>
          <span className="lp-signal-bars" aria-hidden="true">
            {[4, 6, 8, 10, 12].map((h, i) => (
              <span
                key={h}
                className={`lp-signal-bar ${i < signalBarsLit ? "lp-signal-bar-on" : ""}`}
                style={{ height: `${h}px` }}
              />
            ))}
          </span>
          <span>
            TETHER <strong>{String(telemetry.attached).padStart(2, "0")}</strong>
          </span>
        </div>

        <div className="lp-hud-controls">
          <button
            type="button"
            className={`lp-pill-btn ${zenMode ? "lp-pill-btn-active" : ""}`}
            onClick={() => setZenMode((z) => !z)}
          >
            {zenMode ? "Exit Zen" : "Zen Mode"}
          </button>

          <button
            type="button"
            className={`lp-pill-btn ${fieldOpen ? "lp-pill-btn-active" : ""}`}
            onClick={() => setFieldOpen((o) => !o)}
            aria-expanded={fieldOpen}
          >
            Field
          </button>

          {fieldOpen && (
            <div className="lp-field-popover" role="dialog" aria-label="Particle field controls">
              <div className="lp-popover-header">
                <span>PARTICLE FIELD</span>
                <button
                  type="button"
                  className="lp-nav-btn"
                  style={{ padding: "2px 6px" }}
                  onClick={() => setFieldOpen(false)}
                >
                  ×
                </button>
              </div>

              <div className="lp-slider-row">
                <label className="lp-slider-label" htmlFor="lp-dist">
                  <span>Max Distance</span>
                  <strong>{fieldConfig.maxDistance}px</strong>
                </label>
                <input
                  id="lp-dist"
                  className="lp-slider"
                  type="range"
                  min={80}
                  max={280}
                  value={fieldConfig.maxDistance}
                  onChange={(e) => setFieldConfig((c) => ({ ...c, maxDistance: Number(e.target.value) }))}
                />
              </div>

              <div className="lp-slider-row">
                <label className="lp-slider-label" htmlFor="lp-count">
                  <span>Particles</span>
                  <strong>{fieldConfig.particleCount}</strong>
                </label>
                <input
                  id="lp-count"
                  className="lp-slider"
                  type="range"
                  min={40}
                  max={240}
                  value={fieldConfig.particleCount}
                  onChange={(e) => setFieldConfig((c) => ({ ...c, particleCount: Number(e.target.value) }))}
                />
              </div>

              <div className="lp-slider-row">
                <label className="lp-slider-label" htmlFor="lp-drift">
                  <span>Drift Speed</span>
                  <strong>{fieldConfig.driftSpeed.toFixed(2)}</strong>
                </label>
                <input
                  id="lp-drift"
                  className="lp-slider"
                  type="range"
                  min={0.05}
                  max={1.2}
                  step={0.05}
                  value={fieldConfig.driftSpeed}
                  onChange={(e) => setFieldConfig((c) => ({ ...c, driftSpeed: Number(e.target.value) }))}
                />
              </div>

              <div className="lp-slider-row">
                <label className="lp-slider-label" htmlFor="lp-width">
                  <span>String Width</span>
                  <strong>{fieldConfig.lineWidth}px</strong>
                </label>
                <input
                  id="lp-width"
                  className="lp-slider"
                  type="range"
                  min={1}
                  max={6}
                  step={0.5}
                  value={fieldConfig.lineWidth}
                  onChange={(e) => setFieldConfig((c) => ({ ...c, lineWidth: Number(e.target.value) }))}
                />
              </div>

              <div className="lp-popover-footer">
                <label className="lp-check-label">
                  <input
                    type="checkbox"
                    checked={fieldConfig.showRadiusRing}
                    onChange={(e) => setFieldConfig((c) => ({ ...c, showRadiusRing: e.target.checked }))}
                  />
                  <span>Radius Ring</span>
                </label>
                <button
                  type="button"
                  className="lp-btn-ghost"
                  style={{ padding: "5px 10px" }}
                  onClick={() => setScatterSeed((s) => s + 1)}
                >
                  Re-scatter
                </button>
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Cmd+K Command Palette */}
      {cmdOpen && (
        <div
          className="lp-modal-backdrop"
          role="dialog"
          aria-modal="true"
          aria-label="Command palette"
          onClick={() => setCmdOpen(false)}
        >
          <div className="lp-cmd-modal" onClick={(e) => e.stopPropagation()}>
            <div className="lp-cmd-head">
              <span>TRACER // COMMAND PALETTE</span>
              <span>ESC</span>
            </div>
            <div className="lp-cmd-list">
              <button
                type="button"
                className="lp-cmd-item"
                onClick={() => {
                  setCmdOpen(false);
                  onOpenApp();
                }}
              >
                <span>Open Research Workspace</span>
                <span className="lp-cmd-hint">ENTER ↗</span>
              </button>
              <button
                type="button"
                className="lp-cmd-item"
                onClick={() => {
                  setCmdOpen(false);
                  scrollToPage(1);
                }}
              >
                <span>Jump to 01 // Spatial Hero</span>
                <span className="lp-cmd-hint">PAGE 01</span>
              </button>
              <button
                type="button"
                className="lp-cmd-item"
                onClick={() => {
                  setCmdOpen(false);
                  scrollToPage(2);
                  setRebuildTrigger((n) => n + 1);
                }}
              >
                <span>Jump to 02 // Trigger Swarm Rebuild</span>
                <span className="lp-cmd-hint">SWARM</span>
              </button>
              <button
                type="button"
                className="lp-cmd-item"
                onClick={() => {
                  setCmdOpen(false);
                  scrollToPage(3);
                }}
              >
                <span>Jump to 03 // Live Telemetry Dashboard</span>
                <span className="lp-cmd-hint">PAGE 03</span>
              </button>
              <button
                type="button"
                className="lp-cmd-item"
                onClick={() => {
                  setScatterSeed((s) => s + 1);
                  setCmdOpen(false);
                }}
              >
                <span>Re-scatter Particle Field</span>
                <span className="lp-cmd-hint">FIELD</span>
              </button>
              <button
                type="button"
                className="lp-cmd-item"
                onClick={() => {
                  setZenMode((z) => !z);
                  setCmdOpen(false);
                }}
              >
                <span>{zenMode ? "Exit Zen Mode" : "Enter Zen Mode"}</span>
                <span className="lp-cmd-hint">VIEW</span>
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
