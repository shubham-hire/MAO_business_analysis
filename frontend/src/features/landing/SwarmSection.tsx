import { useCallback, useEffect, useRef, useState, type PointerEvent as ReactPointerEvent, type RefObject } from "react";

interface AgentSpec {
  id: string;
  label: string;
  tag: string;
  commands: string[];
}

interface NodePos {
  x: number; // percentage 0..100 inside arena
  y: number; // percentage 0..100 inside arena
}

interface SwarmCursorState {
  id: string;
  tag: string;
  x: number;
  y: number;
  visible: boolean;
}

interface PulsePacket {
  id: number;
  agentId: string;
  progress: number;
  reverse: boolean;
}

interface AgentWindowState {
  minimized: boolean;
  expanded: boolean;
  closed: boolean;
  visible: boolean;
  building: boolean;
  lines: string[];
  status: string;
}

interface SwarmSectionProps {
  sectionRef: RefObject<HTMLElement | null>;
  orchPortRef: RefObject<HTMLSpanElement | null>;
  rebuildTrigger: number;
  onLayoutMove: () => void;
}

const AGENTS: AgentSpec[] = [
  {
    id: "market",
    label: "01 // MARKET",
    tag: "CUR-01",
    commands: [
      "$ fetch tavily --scope market_size",
      "-> base_year=2026 cagr=14.2% [ok]",
      "$ retain 8 primary snapshots",
      "-> claim#11 verified (region=IN)",
      "$ audit unit_context --strict",
    ],
  },
  {
    id: "compete",
    label: "02 // COMPETE",
    tag: "CUR-02",
    commands: [
      "$ scan competitors --direct --alt",
      "-> 6 players mapped, 4 pricing tiers",
      "$ flag unpublished_pricing -> unknown",
      "-> diff features vs intake spec",
      "$ emit competitor_matrix.json",
    ],
  },
  {
    id: "voice",
    label: "03 // VOICE",
    tag: "CUR-03",
    commands: [
      "$ cluster public_feedback --min 3",
      "-> theme: onboarding_friction (4 refs)",
      "$ verify mentions against raw_text",
      "-> low_sample_theme refused [policy]",
      "$ publish voice_signals -> orch",
    ],
  },
  {
    id: "verify",
    label: "04 // VERIFY",
    tag: "CUR-04",
    commands: [
      "$ run deterministic_verifier.py",
      "-> 19/21 claims grounded [2 gaps]",
      "$ score 7_feasibility_dimensions",
      "-> zero fabricated numbers [pass]",
      "$ sign immutable_snapshot sha256",
    ],
  },
];

const DIRECTIVES = [
  "DISPATCH :: MARKET_FEASIBILITY_RUN",
  "SYNC :: PARALLEL EVIDENCE VERIFY",
  "AUDIT :: ZERO-GUESS POLICY CHECK",
  "STREAM :: PUSH TO TELEMETRY PORT",
];

function generateScatteredPositions(): { orch: NodePos; agents: Record<string, NodePos> } {
  const orch: NodePos = {
    x: 45 + Math.random() * 10,
    y: 44 + Math.random() * 10,
  };

  // Unstructured scattered zones around the orchestrator with randomness & no grid alignment
  const zones: Array<{ xMin: number; xMax: number; yMin: number; yMax: number }> = [
    { xMin: 14, xMax: 30, yMin: 14, yMax: 32 },
    { xMin: 68, xMax: 85, yMin: 13, yMax: 33 },
    { xMin: 15, xMax: 33, yMin: 65, yMax: 84 },
    { xMin: 66, xMax: 85, yMin: 64, yMax: 84 },
  ];

  const shuffled = [...zones].sort(() => Math.random() - 0.5);
  const agents: Record<string, NodePos> = {};
  AGENTS.forEach((agent, idx) => {
    const z = shuffled[idx];
    agents[agent.id] = {
      x: z.xMin + Math.random() * (z.xMax - z.xMin),
      y: z.yMin + Math.random() * (z.yMax - z.yMin),
    };
  });

  return { orch, agents };
}

function initialWindowStates(): Record<string, AgentWindowState> {
  const map: Record<string, AgentWindowState> = {};
  for (const agent of AGENTS) {
    map[agent.id] = {
      minimized: false,
      expanded: false,
      closed: false,
      visible: true,
      building: false,
      lines: agent.commands.slice(0, 3),
      status: "EXEC",
    };
  }
  return map;
}

export function SwarmSection({ sectionRef, orchPortRef, rebuildTrigger, onLayoutMove }: SwarmSectionProps) {
  const arenaRef = useRef<HTMLDivElement | null>(null);
  const [positions, setPositions] = useState<{ orch: NodePos; agents: Record<string, NodePos> }>(() =>
    generateScatteredPositions(),
  );
  const [windows, setWindows] = useState<Record<string, AgentWindowState>>(() => initialWindowStates());
  const [orchVisible, setOrchVisible] = useState(true);
  const [orchBuilding, setOrchBuilding] = useState(false);
  const [directiveIdx, setDirectiveIdx] = useState(0);
  const [packetCount, setPacketCount] = useState(142);
  const [pulses, setPulses] = useState<PulsePacket[]>([]);
  const [ghosts, setGhosts] = useState<Array<{ id: string; x: number; y: number }>>([]);
  const [cursors, setCursors] = useState<SwarmCursorState[]>([]);
  const [isRebuilding, setIsRebuilding] = useState(false);

  const dragRef = useRef<{ target: "orch" | string; rect: DOMRect } | null>(null);
  const timersRef = useRef<number[]>([]);
  const hasEnteredRef = useRef(false);
  const pulseIdRef = useRef(1);
  const cmdCursorRef = useRef<Record<string, number>>({ market: 3, compete: 3, voice: 3, verify: 3 });

  const clearScheduledTimers = useCallback(() => {
    for (const t of timersRef.current) {
      window.clearTimeout(t);
    }
    timersRef.current = [];
  }, []);

  const schedule = useCallback((fn: () => void, ms: number) => {
    const id = window.setTimeout(fn, ms);
    timersRef.current.push(id);
    return id;
  }, []);

  const firePulse = useCallback((agentId: string, reverse = false) => {
    const id = pulseIdRef.current++;
    setPulses((prev) => [...prev.slice(-10), { id, agentId, progress: 0, reverse }]);
    setPacketCount((c) => c + 1);
  }, []);

  const triggerSwarmRebuild = useCallback(() => {
    clearScheduledTimers();
    setIsRebuilding(true);

    const nextLayout = generateScatteredPositions();
    setPositions(nextLayout);
    setOrchVisible(false);
    setOrchBuilding(true);

    setWindows((prev) => {
      const reset: Record<string, AgentWindowState> = {};
      for (const agent of AGENTS) {
        reset[agent.id] = {
          ...prev[agent.id],
          minimized: false,
          expanded: false,
          closed: false,
          visible: false,
          building: true,
          status: "SYNC",
        };
      }
      return reset;
    });

    const startCursors: SwarmCursorState[] = [
      { id: "orch", tag: "SWARM-00", x: 50, y: 6, visible: true },
      { id: "market", tag: "CUR-01", x: 4, y: 12, visible: true },
      { id: "compete", tag: "CUR-02", x: 95, y: 14, visible: true },
      { id: "voice", tag: "CUR-03", x: 5, y: 92, visible: true },
      { id: "verify", tag: "CUR-04", x: 94, y: 90, visible: true },
    ];
    setCursors(startCursors);

    schedule(() => {
      setCursors((prev) =>
        prev.map((c) =>
          c.id === "orch" ? { ...c, x: nextLayout.orch.x, y: nextLayout.orch.y } : { ...c, x: nextLayout.orch.x, y: nextLayout.orch.y },
        ),
      );
      setGhosts([{ id: `orch-${Date.now()}`, x: nextLayout.orch.x, y: nextLayout.orch.y }]);
    }, 90);

    schedule(() => {
      setOrchVisible(true);
      setOrchBuilding(false);
      setDirectiveIdx((d) => (d + 1) % DIRECTIVES.length);
      onLayoutMove();
    }, 420);

    AGENTS.forEach((agent, index) => {
      const targetPos = nextLayout.agents[agent.id];
      const delay = 520 + index * 170;

      schedule(() => {
        setCursors((prev) =>
          prev.map((c) => (c.id === agent.id ? { ...c, x: targetPos.x, y: targetPos.y } : c)),
        );
        setGhosts((prev) => [...prev, { id: `${agent.id}-${Date.now()}`, x: targetPos.x, y: targetPos.y }]);
        firePulse(agent.id, false);
      }, delay);

      schedule(() => {
        setWindows((prev) => ({
          ...prev,
          [agent.id]: {
            ...prev[agent.id],
            visible: true,
            building: false,
            status: "EXEC",
          },
        }));
      }, delay + 280);
    });

    schedule(() => {
      setCursors((prev) => prev.map((c) => ({ ...c, visible: false })));
      setGhosts([]);
      setIsRebuilding(false);
      onLayoutMove();
    }, 1580);
  }, [clearScheduledTimers, firePulse, onLayoutMove, schedule]);

  useEffect(() => {
    const el = sectionRef.current;
    if (!el || typeof IntersectionObserver === "undefined") return;

    const observer = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) {
          if (entry.isIntersecting && !hasEnteredRef.current) {
            hasEnteredRef.current = true;
            triggerSwarmRebuild();
          }
        }
      },
      { threshold: 0.35 },
    );

    observer.observe(el);
    return () => observer.disconnect();
  }, [sectionRef, triggerSwarmRebuild]);

  useEffect(() => {
    if (rebuildTrigger === 0) return;
    const id = window.setTimeout(() => {
      triggerSwarmRebuild();
    }, 0);
    return () => window.clearTimeout(id);
  }, [rebuildTrigger, triggerSwarmRebuild]);

  useEffect(() => clearScheduledTimers, [clearScheduledTimers]);

  useEffect(() => {
    const interval = window.setInterval(() => {
      const pick = AGENTS[Math.floor(Math.random() * AGENTS.length)];
      const nextIdx = (cmdCursorRef.current[pick.id] ?? 0) % pick.commands.length;
      cmdCursorRef.current[pick.id] = nextIdx + 1;
      const nextLine = pick.commands[nextIdx];

      setWindows((prev) => {
        const current = prev[pick.id];
        if (!current || current.closed || !current.visible) return prev;
        return {
          ...prev,
          [pick.id]: {
            ...current,
            lines: [...current.lines.slice(-2), nextLine],
            status: Math.random() > 0.35 ? "EXEC" : "SYNCED",
          },
        };
      });
      firePulse(pick.id, Math.random() > 0.65);
    }, 1650);

    return () => window.clearInterval(interval);
  }, [firePulse]);

  useEffect(() => {
    if (pulses.length === 0) return;
    let rafId = 0;

    const step = () => {
      setPulses((prev) =>
        prev
          .map((p) => ({ ...p, progress: p.progress + 0.032 }))
          .filter((p) => p.progress <= 1),
      );
      rafId = window.requestAnimationFrame(step);
    };

    rafId = window.requestAnimationFrame(step);
    return () => window.cancelAnimationFrame(rafId);
  }, [pulses.length]);

  useEffect(() => {
    const handleMove = (event: PointerEvent) => {
      const drag = dragRef.current;
      if (!drag) return;
      const { rect, target } = drag;
      const x = Math.max(8, Math.min(92, ((event.clientX - rect.left) / rect.width) * 100));
      const y = Math.max(10, Math.min(90, ((event.clientY - rect.top) / rect.height) * 100));

      setPositions((prev) => {
        if (target === "orch") {
          return { ...prev, orch: { x, y } };
        }
        return {
          ...prev,
          agents: {
            ...prev.agents,
            [target]: { x, y },
          },
        };
      });
      onLayoutMove();
    };

    const handleUp = () => {
      dragRef.current = null;
    };

    window.addEventListener("pointermove", handleMove);
    window.addEventListener("pointerup", handleUp);
    return () => {
      window.removeEventListener("pointermove", handleMove);
      window.removeEventListener("pointerup", handleUp);
    };
  }, [onLayoutMove]);

  const handleStartDrag = (target: "orch" | string, event: ReactPointerEvent) => {
    const targetEl = event.target as HTMLElement;
    if (targetEl.closest("button")) return;
    const arena = arenaRef.current;
    if (!arena) return;
    dragRef.current = { target, rect: arena.getBoundingClientRect() };
  };

  const handleCloseAgent = (agentId: string) => {
    setWindows((prev) => ({
      ...prev,
      [agentId]: { ...prev[agentId], closed: true, visible: false },
    }));
    schedule(() => {
      setWindows((prev) => ({
        ...prev,
        [agentId]: {
          ...prev[agentId],
          closed: false,
          minimized: false,
          visible: true,
          status: "RESPAWN",
        },
      }));
      firePulse(agentId, false);
    }, 1100);
  };

  const handleToggleMin = (agentId: string) => {
    setWindows((prev) => ({
      ...prev,
      [agentId]: { ...prev[agentId], minimized: !prev[agentId].minimized },
    }));
  };

  const handleToggleMax = (agentId: string) => {
    setWindows((prev) => ({
      ...prev,
      [agentId]: { ...prev[agentId], expanded: !prev[agentId].expanded, minimized: false },
    }));
  };

  return (
    <section
      id="lp-page-agents"
      ref={sectionRef}
      className="lp-page-swarm"
      aria-label="Multi-agent orchestrator swarm"
    >
      <div className="lp-swarm-bar">
        <div className="lp-section-tag">
          <span>02 // SWARM TOPOLOGY</span>
          <strong>ORCHESTRATOR + 4 AGENTS</strong>
        </div>
        <div className="lp-swarm-actions">
          <button
            type="button"
            className="lp-btn-ghost"
            onClick={() => {
              setDirectiveIdx((d) => (d + 1) % DIRECTIVES.length);
              AGENTS.forEach((a) => firePulse(a.id, false));
            }}
          >
            Ping Swarm
          </button>
          <button type="button" className="lp-btn-ghost" onClick={triggerSwarmRebuild}>
            {isRebuilding ? "Rebuilding..." : "Re-Swarm"}
          </button>
        </div>
      </div>

      <div ref={arenaRef} className="lp-swarm-arena">
        {/* Pure-White String Connections from Orchestrator to each scattered Agent */}
        <svg className="lp-swarm-svg" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
          {AGENTS.map((agent) => {
            const win = windows[agent.id];
            const cursor = cursors.find((c) => c.id === agent.id);
            const targetPos = win?.visible
              ? positions.agents[agent.id]
              : cursor && cursor.visible
                ? { x: cursor.x, y: cursor.y }
                : null;

            if (!targetPos || !orchVisible || win?.closed) return null;

            return (
              <line
                key={agent.id}
                x1={positions.orch.x}
                y1={positions.orch.y}
                x2={targetPos.x}
                y2={targetPos.y}
                stroke="#FFFFFF"
                strokeOpacity={win?.visible ? 0.72 : 0.45}
                strokeWidth="0.28"
                strokeDasharray={win?.visible ? undefined : "1 1"}
              />
            );
          })}

          {/* Traveling Pure-White Signal Pulses */}
          {pulses.map((pulse) => {
            const win = windows[pulse.agentId];
            const target = positions.agents[pulse.agentId];
            if (!win?.visible || win.closed || !target || !orchVisible) return null;
            const t = pulse.reverse ? 1 - pulse.progress : pulse.progress;
            const cx = positions.orch.x + (target.x - positions.orch.x) * t;
            const cy = positions.orch.y + (target.y - positions.orch.y) * t;
            return <circle key={pulse.id} cx={cx} cy={cy} r="0.65" fill="#FFFFFF" />;
          })}
        </svg>

        {/* Ghost Wireframes during Swarm Rebuild */}
        {ghosts.map((g) => (
          <div key={g.id} className="lp-swarm-ghost" style={{ left: `${g.x}%`, top: `${g.y}%` }} aria-hidden="true" />
        ))}

        {/* Central Orchestrator Core */}
        <div
          className={`lp-orch-node ${orchBuilding ? "lp-orch-node-building" : ""}`}
          style={{
            left: `${positions.orch.x}%`,
            top: `${positions.orch.y}%`,
            opacity: orchVisible ? 1 : 0,
          }}
          onPointerDown={(e) => handleStartDrag("orch", e)}
          onClick={() => AGENTS.forEach((a) => firePulse(a.id, false))}
        >
          <div className="lp-orch-head">
            <span className="lp-orch-pill">
              <span className="lp-orch-dot" />
              ORCHESTRATOR
            </span>
            <span>ROOT-00</span>
          </div>
          <div className="lp-orch-directive">{DIRECTIVES[directiveIdx]}</div>
          <div className="lp-orch-meta">
            <span>4 NODES LINKED</span>
            <span>PKT #{packetCount}</span>
          </div>
          <span ref={orchPortRef} className="lp-orch-port" aria-hidden="true" />
        </div>

        {/* Scattered MacBook-Style Agent Terminal Windows */}
        {AGENTS.map((agent) => {
          const pos = positions.agents[agent.id];
          const win = windows[agent.id];
          if (!pos || !win) return null;

          const winClasses = [
            "lp-mac-win",
            win.expanded ? "lp-mac-win-expanded" : "",
            win.building ? "lp-mac-win-building" : "",
            !win.visible || win.closed ? "lp-mac-win-hidden" : "",
          ]
            .filter(Boolean)
            .join(" ");

          return (
            <article
              key={agent.id}
              className={winClasses}
              style={{ left: `${pos.x}%`, top: `${pos.y}%` }}
              onClick={() => firePulse(agent.id, true)}
            >
              <header className="lp-mac-titlebar" onPointerDown={(e) => handleStartDrag(agent.id, e)}>
                <div className="lp-mac-lights">
                  <button
                    type="button"
                    className="lp-mac-dot lp-mac-dot-close"
                    aria-label={`Close ${agent.label} window`}
                    onClick={(e) => {
                      e.stopPropagation();
                      handleCloseAgent(agent.id);
                    }}
                  >
                    ×
                  </button>
                  <button
                    type="button"
                    className="lp-mac-dot lp-mac-dot-min"
                    aria-label={`Minimize ${agent.label} window`}
                    onClick={(e) => {
                      e.stopPropagation();
                      handleToggleMin(agent.id);
                    }}
                  >
                    −
                  </button>
                  <button
                    type="button"
                    className="lp-mac-dot lp-mac-dot-max"
                    aria-label={`Maximize ${agent.label} window`}
                    onClick={(e) => {
                      e.stopPropagation();
                      handleToggleMax(agent.id);
                    }}
                  >
                    +
                  </button>
                </div>
                <span className="lp-mac-title">{agent.label}</span>
                <span className="lp-mac-status">{win.status}</span>
              </header>

              {!win.minimized && (
                <div className="lp-mac-body">
                  {win.lines.map((line, lineIdx) => (
                    <div
                      key={`${agent.id}-${lineIdx}`}
                      className={`lp-mac-line ${lineIdx === 0 ? "lp-mac-line-muted" : ""}`}
                    >
                      <span>{line}</span>
                      {lineIdx === win.lines.length - 1 && <span className="lp-mac-cursor" aria-hidden="true" />}
                    </div>
                  ))}
                </div>
              )}
            </article>
          );
        })}

        {/* Autonomous Multi-Cursors for Swarm Rebuild */}
        {cursors.map((c) => (
          <div
            key={c.id}
            className="lp-swarm-cursor"
            style={{
              left: `${c.x}%`,
              top: `${c.y}%`,
              opacity: c.visible ? 1 : 0,
              transition: "left 0.42s cubic-bezier(0.22, 1, 0.36, 1), top 0.42s cubic-bezier(0.22, 1, 0.36, 1), opacity 0.25s ease",
            }}
            aria-hidden="true"
          >
            <svg width="14" height="18" viewBox="0 0 14 18" fill="none">
              <path d="M1 1L12.5 10.5L7.2 11.2L5 16.5L1 1Z" fill="#FFFFFF" stroke="#000000" strokeWidth="1" />
            </svg>
            <span className="lp-swarm-cursor-tag">{c.tag}</span>
          </div>
        ))}
      </div>
    </section>
  );
}
