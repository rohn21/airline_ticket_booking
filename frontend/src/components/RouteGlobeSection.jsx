import React, { useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { flightsApi, unwrapList } from '../lib/api';

const HUBS = [
  { code: 'DEL', city: 'New Delhi', lat: 28.5562, lng: 77.1 },
  { code: 'BOM', city: 'Mumbai', lat: 19.0896, lng: 72.8656 },
  { code: 'DXB', city: 'Dubai', lat: 25.2532, lng: 55.3657 },
  { code: 'LHR', city: 'London', lat: 51.47, lng: -0.4543 },
  { code: 'SIN', city: 'Singapore', lat: 1.3644, lng: 103.9915 },
  { code: 'JFK', city: 'New York', lat: 40.6413, lng: -73.7781 },
];

const CORRIDORS = [
  {
    id: 'DEL-LHR',
    from: 'DEL',
    to: 'LHR',
    label: 'New Delhi to London',
    duration: '9h 15m',
    price: '$620',
    color: '#38BDF8',
    type: 'international',
  },
  {
    id: 'DEL-BOM',
    from: 'DEL',
    to: 'BOM',
    label: 'New Delhi to Mumbai',
    duration: '2h 15m',
    price: '$68',
    color: '#3B9EFF',
    type: 'domestic',
  },
  {
    id: 'BOM-DXB',
    from: 'BOM',
    to: 'DXB',
    label: 'Mumbai to Dubai',
    duration: '3h 10m',
    price: '$210',
    color: '#F59E0B',
    type: 'international',
  },
  {
    id: 'DEL-SIN',
    from: 'DEL',
    to: 'SIN',
    label: 'New Delhi to Singapore',
    duration: '5h 45m',
    price: '$340',
    color: '#2DD4BF',
    type: 'international',
  },
  {
    id: 'LHR-JFK',
    from: 'LHR',
    to: 'JFK',
    label: 'London to New York',
    duration: '7h 50m',
    price: '$540',
    color: '#F59E0B',
    type: 'international',
  },
];

function latLngToVec(lat, lng) {
  const phi = (90 - lat) * (Math.PI / 180);
  const theta = (lng + 180) * (Math.PI / 180);
  return {
    x: -Math.sin(phi) * Math.cos(theta),
    y: Math.cos(phi),
    z: Math.sin(phi) * Math.sin(theta),
  };
}

export default function RouteGlobeSection() {
  const navigate = useNavigate();
  const canvasRef = useRef(null);
  const [mode, setMode] = useState('3d');
  const [routeFilter, setRouteFilter] = useState('all');
  const [activeCorridor, setActiveCorridor] = useState('DEL-LHR');
  const [hubs, setHubs] = useState(HUBS);

  const modeRef = useRef(mode);
  const activeCorridorRef = useRef(activeCorridor);
  const hubsRef = useRef(hubs);

  useEffect(() => {
    modeRef.current = mode;
  }, [mode]);

  useEffect(() => {
    activeCorridorRef.current = activeCorridor;
  }, [activeCorridor]);

  useEffect(() => {
    hubsRef.current = hubs;
  }, [hubs]);

  useEffect(() => {
    let active = true;
    flightsApi
      .listAirports()
      .then((res) => {
        if (!active) return;
        const apiAirports = unwrapList(res).filter(
          (a) => a.latitude !== null && a.latitude !== undefined && a.longitude !== null && a.longitude !== undefined
        );
        if (apiAirports.length === 0) return;
        const merged = new Map(HUBS.map((h) => [h.code, h]));
        for (const ap of apiAirports) {
          merged.set(ap.code, {
            code: ap.code,
            city: ap.city,
            lat: Number(ap.latitude),
            lng: Number(ap.longitude),
          });
        }
        setHubs(Array.from(merged.values()));
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, []);

  const originHub = hubs.find((h) => h.code === activeCorridor.split('-')[0]) || hubs[0];
  const visibleCorridors = CORRIDORS.filter(
    (c) => routeFilter === 'all' || c.type === routeFilter
  ).slice(0, 3);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return undefined;
    const ctx = canvas.getContext('2d');

    let rotY = -1.1;
    let rotX = 0.28;
    let dragging = false;
    let lastX = 0;
    let lastY = 0;
    let animId = null;

    // Fibonacci sphere dots
    const dots = [];
    const N = 900;
    const golden = Math.PI * (3 - Math.sqrt(5));
    for (let i = 0; i < N; i += 1) {
      const y = 1 - (i / (N - 1)) * 2;
      const r = Math.sqrt(1 - y * y);
      const theta = golden * i;
      dots.push({ x: Math.cos(theta) * r, y, z: Math.sin(theta) * r });
    }

    const rotateVec = (v) => {
      const cosY = Math.cos(rotY);
      const sinY = Math.sin(rotY);
      const x1 = v.x * cosY - v.z * sinY;
      const z1 = v.x * sinY + v.z * cosY;
      const cosX = Math.cos(rotX);
      const sinX = Math.sin(rotX);
      const y2 = v.y * cosX - z1 * sinX;
      const z2 = v.y * sinX + z1 * cosX;
      return { x: x1, y: y2, z: z2 };
    };

    const resize = () => {
      const rect = canvas.parentElement.getBoundingClientRect();
      const dpr = window.devicePixelRatio || 1;
      canvas.width = rect.width * dpr;
      canvas.height = rect.height * dpr;
    };

    resize();
    window.addEventListener('resize', resize);

    const onPointerDown = (e) => {
      dragging = true;
      lastX = e.clientX;
      lastY = e.clientY;
    };
    const onPointerUp = () => {
      dragging = false;
    };
    const onPointerMove = (e) => {
      if (!dragging) return;
      rotY += (e.clientX - lastX) * 0.005;
      rotX = Math.max(-0.8, Math.min(0.8, rotX + (e.clientY - lastY) * 0.005));
      lastX = e.clientX;
      lastY = e.clientY;
    };

    canvas.addEventListener('pointerdown', onPointerDown);
    window.addEventListener('pointerup', onPointerUp);
    window.addEventListener('pointermove', onPointerMove);

    const draw = () => {
      const currentMode = modeRef.current;
      const currentActive = activeCorridorRef.current;

      if (!dragging && currentMode === '3d') rotY += 0.0025;
      const w = canvas.width;
      const h = canvas.height;
      ctx.clearRect(0, 0, w, h);

      if (currentMode === '3d') {
        const cx = w / 2;
        const cy = h / 2;
        const R = Math.min(w, h) * 0.34;

        // Atmosphere glow
        const grad = ctx.createRadialGradient(cx, cy, R * 0.75, cx, cy, R * 1.25);
        grad.addColorStop(0, 'rgba(13, 47, 102, 0.75)');
        grad.addColorStop(0.7, 'rgba(59, 158, 255, 0.22)');
        grad.addColorStop(1, 'rgba(5, 14, 30, 0)');
        ctx.fillStyle = grad;
        ctx.beginPath();
        ctx.arc(cx, cy, R * 1.25, 0, Math.PI * 2);
        ctx.fill();

        // Sphere body
        ctx.fillStyle = '#091B3A';
        ctx.beginPath();
        ctx.arc(cx, cy, R, 0, Math.PI * 2);
        ctx.fill();
        ctx.strokeStyle = 'rgba(56, 189, 248, 0.35)';
        ctx.lineWidth = 1.5;
        ctx.stroke();

        // Dot matrix
        for (const d of dots) {
          const p = rotateVec(d);
          if (p.z > -0.1) {
            ctx.fillStyle = `rgba(125, 195, 255, ${0.12 + Math.max(0, p.z) * 0.45})`;
            ctx.beginPath();
            ctx.arc(cx + p.x * R, cy - p.y * R, 1.4, 0, Math.PI * 2);
            ctx.fill();
          }
        }

        // Flight arcs
        const currentHubs = hubsRef.current;
        for (const c of CORRIDORS) {
          const h1 = currentHubs.find((x) => x.code === c.from);
          const h2 = currentHubs.find((x) => x.code === c.to);
          if (!h1 || !h2) continue;
          const v1 = latLngToVec(h1.lat, h1.lng);
          const v2 = latLngToVec(h2.lat, h2.lng);
          const steps = 28;
          ctx.beginPath();
          let started = false;
          for (let s = 0; s <= steps; s += 1) {
            const f = s / steps;
            const ix = v1.x * (1 - f) + v2.x * f;
            const iy = v1.y * (1 - f) + v2.y * f;
            const iz = v1.z * (1 - f) + v2.z * f;
            const len = Math.hypot(ix, iy, iz) || 1;
            const arcLift = 1 + Math.sin(f * Math.PI) * 0.18;
            const rv = rotateVec({
              x: (ix / len) * arcLift,
              y: (iy / len) * arcLift,
              z: (iz / len) * arcLift,
            });
            if (rv.z > -0.15) {
              const px = cx + rv.x * R;
              const py = cy - rv.y * R;
              if (!started) {
                ctx.moveTo(px, py);
                started = true;
              } else {
                ctx.lineTo(px, py);
              }
            }
          }
          ctx.strokeStyle = c.id === currentActive ? '#38BDF8' : c.color;
          ctx.globalAlpha = c.id === currentActive ? 0.95 : 0.45;
          ctx.lineWidth = c.id === currentActive ? 2.6 : 1.4;
          ctx.stroke();
          ctx.globalAlpha = 1;
        }

        // Airport pins & badges
        for (const hub of currentHubs) {
          const rv = rotateVec(latLngToVec(hub.lat, hub.lng));
          if (rv.z > 0.05) {
            const px = cx + rv.x * R;
            const py = cy - rv.y * R;
            ctx.fillStyle = '#38BDF8';
            ctx.beginPath();
            ctx.arc(px, py, 4, 0, Math.PI * 2);
            ctx.fill();
            ctx.font = '600 12px "Red Hat Mono", monospace';
            ctx.fillStyle = '#E0F2FE';
            ctx.fillText(hub.code, px + 8, py + 4);
          }
        }
      } else {
        // 2D Equirectangular view
        const pad = 56;
        const gw = w - pad * 2;
        const gh = h - pad * 2;
        ctx.strokeStyle = 'rgba(148,163,184,0.14)';
        for (let i = 0; i <= 4; i += 1) {
          const yy = pad + (gh / 4) * i;
          ctx.beginPath();
          ctx.moveTo(pad, yy);
          ctx.lineTo(pad + gw, yy);
          ctx.stroke();
        }
        const currentHubs = hubsRef.current;
        for (const c of CORRIDORS) {
          const h1 = currentHubs.find((x) => x.code === c.from);
          const h2 = currentHubs.find((x) => x.code === c.to);
          if (!h1 || !h2) continue;
          const x1 = ((h1.lng + 180) / 360) * gw + pad;
          const y1 = ((90 - h1.lat) / 180) * gh + pad;
          const x2 = ((h2.lng + 180) / 360) * gw + pad;
          const y2 = ((90 - h2.lat) / 180) * gh + pad;
          ctx.beginPath();
          ctx.moveTo(x1, y1);
          ctx.quadraticCurveTo((x1 + x2) / 2, Math.min(y1, y2) - 45, x2, y2);
          ctx.strokeStyle = c.id === currentActive ? '#38BDF8' : c.color;
          ctx.lineWidth = c.id === currentActive ? 2.5 : 1.4;
          ctx.stroke();
        }
        for (const hub of currentHubs) {
          const px = ((hub.lng + 180) / 360) * gw + pad;
          const py = ((90 - hub.lat) / 180) * gh + pad;
          ctx.fillStyle = '#38BDF8';
          ctx.beginPath();
          ctx.arc(px, py, 4.5, 0, Math.PI * 2);
          ctx.fill();
          ctx.font = '600 12px "Red Hat Mono", monospace';
          ctx.fillStyle = '#E0F2FE';
          ctx.fillText(hub.code, px + 8, py + 4);
        }
      }

      animId = requestAnimationFrame(draw);
    };

    draw();

    return () => {
      cancelAnimationFrame(animId);
      window.removeEventListener('resize', resize);
      canvas.removeEventListener('pointerdown', onPointerDown);
      window.removeEventListener('pointerup', onPointerUp);
      window.removeEventListener('pointermove', onPointerMove);
    };
  }, []);

  return (
    <section
      id="route-globe"
      className="relative overflow-hidden border-t border-white/10 bg-[#061124] py-16 text-white"
    >
      <div
        className="pointer-events-none absolute inset-0"
        style={{
          background:
            'radial-gradient(circle at 68% 50%, rgba(59, 158, 255, 0.16), transparent 55%)',
        }}
      />
      <div className="swiss-grid-dark pointer-events-none absolute inset-0 opacity-50" />

      <div className="relative max-w-[1280px] mx-auto px-6">
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-10 items-center">
          {/* Left 5 cols: Interactive Corridors */}
          <div className="lg:col-span-5 space-y-5">
            <div>
              <div className="inline-flex items-center gap-2 font-mono text-[11px] uppercase tracking-[0.2em] text-sky-300">
                <span className="w-2 h-2 rounded-full bg-emerald-400" />
                Global Network / Interactive
              </div>
              <h2 className="mt-2 font-display text-3xl sm:text-[40px] leading-[1.06] font-bold tracking-[-0.03em] text-white">
                From Any Hub
                <br />
                to Anywhere.
              </h2>
              <p className="mt-3 text-sm text-slate-300 leading-relaxed">
                Explore real-time corridors across domestic and international hubs. Click a route to
                focus its animated arc on the 3D globe.
              </p>
            </div>

            {/* Route Filter Pills */}
            <div className="inline-flex rounded-full border border-white/15 bg-white/[0.04] p-1">
              {[
                { id: 'all', label: 'All Routes' },
                { id: 'domestic', label: 'Domestic' },
                { id: 'international', label: 'International' },
              ].map((pill) => (
                <button
                  key={pill.id}
                  type="button"
                  onClick={() => setRouteFilter(pill.id)}
                  className={`rounded-full px-4 py-1.5 text-xs font-medium transition ${
                    routeFilter === pill.id
                      ? 'bg-sky-500/25 text-sky-200 border border-sky-400/40'
                      : 'text-slate-400 hover:text-white'
                  }`}
                >
                  {pill.label}
                </button>
              ))}
            </div>

            {/* Live Corridor Cards */}
            <div className="space-y-2.5">
              {visibleCorridors.map((c) => {
                const isActive = activeCorridor === c.id;
                return (
                  <div
                    key={c.id}
                    onClick={() => setActiveCorridor(c.id)}
                    className={`cursor-pointer rounded-2xl border p-4 transition ${
                      isActive
                        ? 'border-sky-400/50 bg-sky-500/10'
                        : 'border-white/10 bg-white/[0.03] hover:border-white/25'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-3">
                      <div>
                        <div className="flex items-center gap-2 font-mono text-sm font-semibold text-white">
                          <span>{c.from}</span>
                          <span className="text-sky-400">→</span>
                          <span>{c.to}</span>
                          <span className="rounded-full border border-emerald-400/30 bg-emerald-500/15 px-2 py-0.5 text-[10px] text-emerald-300">
                            LIVE
                          </span>
                        </div>
                        <div className="mt-1 text-xs text-slate-400">
                          {c.label} · {c.duration} · From {c.price}
                        </div>
                      </div>
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          navigate(`/flights?search=${encodeURIComponent(c.to)}`);
                        }}
                        className="inline-flex items-center gap-1 rounded-full border border-white/15 bg-white/10 px-3 py-1.5 text-xs font-medium hover:bg-white/20 transition"
                      >
                        Flights →
                      </button>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>

          {/* Right 7 cols: Interactive 3D Dot-Matrix Globe Stage */}
          <div className="lg:col-span-7">
            <div className="relative h-[340px] sm:h-[420px] lg:h-[470px] w-full rounded-3xl border border-white/10 bg-[#050E1E]/85 overflow-hidden shadow-2xl">
              <div className="absolute top-4 left-4 right-4 z-10 flex items-center justify-between gap-3">
                <div className="rounded-full border border-white/10 bg-[#071831]/85 px-3.5 py-1.5 text-[11px] font-mono text-sky-200 backdrop-blur-md">
                  LAT {originHub.lat.toFixed(4)}° · LON {originHub.lng.toFixed(4)}°
                </div>
                <div className="inline-flex rounded-full border border-white/15 bg-[#071831]/85 p-1 backdrop-blur-md text-[11px] font-mono">
                  <button
                    type="button"
                    onClick={() => setMode('3d')}
                    className={`rounded-full px-3 py-1 transition ${
                      mode === '3d' ? 'bg-sky-500/30 text-white' : 'text-slate-400 hover:text-white'
                    }`}
                  >
                    3D GLOBE
                  </button>
                  <button
                    type="button"
                    onClick={() => setMode('2d')}
                    className={`rounded-full px-3 py-1 transition ${
                      mode === '2d' ? 'bg-sky-500/30 text-white' : 'text-slate-400 hover:text-white'
                    }`}
                  >
                    2D MAP
                  </button>
                </div>
              </div>

              <canvas
                ref={canvasRef}
                className="w-full h-full block cursor-grab active:cursor-grabbing"
              />

              <div className="pointer-events-none absolute bottom-4 left-4 right-4 flex items-center justify-between text-[11px] font-mono text-slate-400">
                <span>DRAG TO ROTATE · LIVE ARCS</span>
                <span className="rounded-full border border-white/10 bg-[#071831]/85 px-3 py-1 text-sky-200">
                  {CORRIDORS.length} Active Corridors
                </span>
              </div>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
