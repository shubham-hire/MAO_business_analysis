import { useEffect, useRef } from "react";

export interface FieldConfig {
  maxDistance: number;
  particleCount: number;
  particleSize: number;
  driftSpeed: number;
  lineWidth: number;
  showRadiusRing: boolean;
}

export interface FieldTelemetry {
  x: number;
  y: number;
  attached: number;
  pointerActive: boolean;
}

interface ParticleFieldCanvasProps {
  config: FieldConfig;
  scatterSeed: number;
  onTelemetry: (telemetry: FieldTelemetry) => void;
}

interface Particle {
  x: number;
  y: number;
  angle: number;
  turnSpeed: number;
  speedScale: number;
}

interface Ripple {
  x: number;
  y: number;
  radius: number;
  maxRadius: number;
  alpha: number;
}

interface Cluster {
  x: number;
  y: number;
  spread: number;
}

function randomGaussian(): number {
  let u = 0;
  let v = 0;
  while (u === 0) u = Math.random();
  while (v === 0) v = Math.random();
  return Math.sqrt(-2.0 * Math.log(u)) * Math.cos(2.0 * Math.PI * v);
}

function generateClusterCenters(width: number, height: number): Cluster[] {
  const count = 4 + Math.floor(Math.random() * 4);
  const clusters: Cluster[] = [];
  for (let i = 0; i < count; i += 1) {
    clusters.push({
      x: width * (0.1 + Math.random() * 0.8),
      y: height * (0.1 + Math.random() * 0.8),
      spread: Math.min(width, height) * (0.08 + Math.random() * 0.16),
    });
  }
  return clusters;
}

function createUnevenParticle(width: number, height: number, clusters: Cluster[]): Particle {
  let x = Math.random() * width;
  let y = Math.random() * height;

  if (clusters.length > 0 && Math.random() < 0.62) {
    const cluster = clusters[Math.floor(Math.random() * clusters.length)];
    x = cluster.x + randomGaussian() * cluster.spread;
    y = cluster.y + randomGaussian() * cluster.spread;
    x = ((x % width) + width) % width;
    y = ((y % height) + height) % height;
  }

  return {
    x,
    y,
    angle: Math.random() * Math.PI * 2,
    turnSpeed: (Math.random() - 0.5) * 0.012,
    speedScale: 0.65 + Math.random() * 0.7,
  };
}

export function ParticleFieldCanvas({ config, scatterSeed, onTelemetry }: ParticleFieldCanvasProps) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const configRef = useRef<FieldConfig>(config);
  const onTelemetryRef = useRef(onTelemetry);
  const particlesRef = useRef<Particle[]>([]);
  const clustersRef = useRef<Cluster[]>([]);
  const sizeRef = useRef<{ width: number; height: number }>({ width: 1280, height: 800 });

  useEffect(() => {
    configRef.current = config;
    const { width, height } = sizeRef.current;
    const target = config.particleCount;
    const current = particlesRef.current;
    if (current.length < target) {
      while (current.length < target) {
        current.push(createUnevenParticle(width, height, clustersRef.current));
      }
    } else if (current.length > target) {
      current.length = target;
    }
  }, [config]);

  useEffect(() => {
    onTelemetryRef.current = onTelemetry;
  }, [onTelemetry]);

  useEffect(() => {
    const { width, height } = sizeRef.current;
    clustersRef.current = generateClusterCenters(width, height);
    particlesRef.current = Array.from({ length: configRef.current.particleCount }, () =>
      createUnevenParticle(width, height, clustersRef.current),
    );
  }, [scatterSeed]);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;

    let ctx: CanvasRenderingContext2D | null = null;
    try {
      ctx = canvas.getContext("2d");
    } catch {
      return;
    }
    if (!ctx) return;

    const pointer = {
      x: 0,
      y: 0,
      active: false,
    };
    const ripples: Ripple[] = [];
    let rafId = 0;
    let lastTelemetryTime = 0;

    const resizeCanvas = () => {
      const width = Math.max(window.innerWidth || 1280, 320);
      const height = Math.max(window.innerHeight || 800, 320);
      const dpr = Math.min(window.devicePixelRatio || 1, 2);

      canvas.width = Math.floor(width * dpr);
      canvas.height = Math.floor(height * dpr);
      canvas.style.width = `${width}px`;
      canvas.style.height = `${height}px`;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

      const prev = sizeRef.current;
      sizeRef.current = { width, height };

      if (particlesRef.current.length === 0) {
        clustersRef.current = generateClusterCenters(width, height);
        particlesRef.current = Array.from({ length: configRef.current.particleCount }, () =>
          createUnevenParticle(width, height, clustersRef.current),
        );
      } else if (prev.width > 0 && prev.height > 0) {
        const sx = width / prev.width;
        const sy = height / prev.height;
        for (const p of particlesRef.current) {
          p.x *= sx;
          p.y *= sy;
        }
      }
    };

    const handlePointerMove = (event: MouseEvent) => {
      pointer.x = event.clientX;
      pointer.y = event.clientY;
      pointer.active = true;
    };

    const handleTouchMove = (event: TouchEvent) => {
      if (event.touches.length > 0) {
        pointer.x = event.touches[0].clientX;
        pointer.y = event.touches[0].clientY;
        pointer.active = true;
      }
    };

    const handlePointerLeave = () => {
      pointer.active = false;
    };

    const handleClick = (event: MouseEvent) => {
      const target = event.target as HTMLElement | null;
      if (target && target.closest("button, a, input, .lp-mac-win, .lp-orch-node, .lp-dash-shell, .lp-field-popover, .lp-cmd-modal")) {
        return;
      }
      ripples.push({
        x: event.clientX,
        y: event.clientY,
        radius: 4,
        maxRadius: 150,
        alpha: 0.55,
      });
    };

    resizeCanvas();
    window.addEventListener("resize", resizeCanvas);
    window.addEventListener("mousemove", handlePointerMove, { passive: true });
    window.addEventListener("touchmove", handleTouchMove, { passive: true });
    window.addEventListener("mouseleave", handlePointerLeave);
    window.addEventListener("touchend", handlePointerLeave);
    window.addEventListener("click", handleClick);

    const tick = (now: number) => {
      const { width, height } = sizeRef.current;
      const cfg = configRef.current;
      const particles = particlesRef.current;

      ctx.fillStyle = "#000000";
      ctx.fillRect(0, 0, width, height);

      // Update & draw sonar ripples
      for (let i = ripples.length - 1; i >= 0; i -= 1) {
        const r = ripples[i];
        r.radius += 2.6;
        r.alpha *= 0.96;
        if (r.radius >= r.maxRadius || r.alpha < 0.02) {
          ripples.splice(i, 1);
          continue;
        }
        ctx.beginPath();
        ctx.arc(r.x, r.y, r.radius, 0, Math.PI * 2);
        ctx.strokeStyle = `rgba(255, 255, 255, ${r.alpha.toFixed(3)})`;
        ctx.lineWidth = 1;
        ctx.stroke();
      }

      // Optional cursor radius ring
      if (pointer.active && cfg.showRadiusRing) {
        ctx.beginPath();
        ctx.arc(pointer.x, pointer.y, cfg.maxDistance, 0, Math.PI * 2);
        ctx.setLineDash([4, 6]);
        ctx.strokeStyle = "rgba(255, 255, 255, 0.22)";
        ctx.lineWidth = 1;
        ctx.stroke();
        ctx.setLineDash([]);
      }

      const maxDist = cfg.maxDistance;
      const maxDistSq = maxDist * maxDist;
      let attachedCount = 0;

      // Move particles continuously in slow independent random directions (zero cursor pull)
      for (let i = 0; i < particles.length; i += 1) {
        const p = particles[i];
        p.angle += p.turnSpeed + (Math.random() - 0.5) * 0.008;
        const step = cfg.driftSpeed * p.speedScale;
        p.x += Math.cos(p.angle) * step;
        p.y += Math.sin(p.angle) * step;

        if (p.x < -8) p.x = width + 8;
        else if (p.x > width + 8) p.x = -8;
        if (p.y < -8) p.y = height + 8;
        else if (p.y > height + 8) p.y = -8;

        // Draw crisp pure-white tether string if within maxDistance
        if (pointer.active) {
          const dx = pointer.x - p.x;
          const dy = pointer.y - p.y;
          const distSq = dx * dx + dy * dy;
          if (distSq <= maxDistSq) {
            attachedCount += 1;
            const dist = Math.sqrt(distSq);
            const alpha = Math.max(0.12, 1 - dist / maxDist);
            ctx.beginPath();
            ctx.moveTo(p.x, p.y);
            ctx.lineTo(pointer.x, pointer.y);
            ctx.strokeStyle = `rgba(255, 255, 255, ${alpha.toFixed(3)})`;
            ctx.lineWidth = cfg.lineWidth;
            ctx.lineCap = "round";
            ctx.stroke();
          }
        }
      }

      // Draw every particle in pure solid white (#FFFFFF) with uniform size
      ctx.fillStyle = "#FFFFFF";
      for (let i = 0; i < particles.length; i += 1) {
        const p = particles[i];
        ctx.beginPath();
        ctx.arc(p.x, p.y, cfg.particleSize, 0, Math.PI * 2);
        ctx.fill();
      }

      if (now - lastTelemetryTime > 90) {
        lastTelemetryTime = now;
        onTelemetryRef.current({
          x: Math.round(pointer.x),
          y: Math.round(pointer.y),
          attached: attachedCount,
          pointerActive: pointer.active,
        });
      }

      rafId = window.requestAnimationFrame(tick);
    };

    rafId = window.requestAnimationFrame(tick);

    return () => {
      window.cancelAnimationFrame(rafId);
      window.removeEventListener("resize", resizeCanvas);
      window.removeEventListener("mousemove", handlePointerMove);
      window.removeEventListener("touchmove", handleTouchMove);
      window.removeEventListener("mouseleave", handlePointerLeave);
      window.removeEventListener("touchend", handlePointerLeave);
      window.removeEventListener("click", handleClick);
    };
  }, []);

  return <canvas ref={canvasRef} className="lp-particle-canvas" aria-hidden="true" />;
}
