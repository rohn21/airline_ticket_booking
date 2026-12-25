import React from 'react';

export default function CabinWindow() {
  return (
    <div className="flex flex-col items-center justify-center">
      {/* Curved Cabin Interior Wall Panel */}
      <div
        className="relative w-full max-w-[360px] rounded-[2.75rem] border border-white/12 px-8 pt-8 pb-6 shadow-[0_32px_90px_rgba(0,0,0,0.65)]"
        style={{
          background:
            'radial-gradient(ellipse 110% 85% at 28% 18%, rgba(148, 163, 184, 0.22), rgba(30, 41, 59, 0.72) 52%, rgba(9, 17, 34, 0.96) 100%)',
        }}
      >
        {/* Subtle cabin wall contour line */}
        <div className="pointer-events-none absolute inset-x-6 top-3 h-px bg-gradient-to-r from-transparent via-white/20 to-transparent" />

        {/* Deep Recessed Outer Oval Bezel (Dreamliner / Private Jet Stadium-Oval Profile) */}
        <div
          className="relative mx-auto w-[238px] sm:w-[254px] aspect-[10/14] rounded-[9999px] p-[14px] shadow-[inset_8px_12px_22px_rgba(2,6,23,0.88),inset_-6px_-8px_18px_rgba(148,163,184,0.22),0_2px_0_rgba(255,255,255,0.12)]"
          style={{
            background:
              'linear-gradient(145deg, #1E293B 0%, #334155 45%, #475569 78%, #1E293B 100%)',
          }}
        >
          {/* Inner Molded Sill Reveal + Dark Rubber Seal */}
          <div className="relative h-full w-full rounded-[9999px] p-[6px] bg-[#0B1220] shadow-[inset_0_8px_18px_rgba(0,0,0,0.85)]">
            {/* Acrylic Double-Pane Window Aperture */}
            <div
              className="relative h-full w-full overflow-hidden rounded-[9999px] ring-1 ring-white/25"
              style={{
                background:
                  'linear-gradient(180deg, #07204D 0%, #154FA3 32%, #4B96E8 62%, #B8DCFA 84%, #F1F7FD 100%)',
              }}
            >
              <svg
                viewBox="0 0 260 364"
                className="h-full w-full"
                preserveAspectRatio="xMidYMid slice"
                aria-label="Aircraft cabin window view above the clouds"
              >
                <defs>
                  <filter id="cloudBlur" x="-20%" y="-20%" width="140%" height="140%">
                    <feGaussianBlur stdDeviation="8" />
                  </filter>
                  <radialGradient id="sunGlow" cx="76%" cy="28%" r="42%">
                    <stop offset="0%" stopColor="#FFFDF5" stopOpacity="0.72" />
                    <stop offset="35%" stopColor="#CBE6FF" stopOpacity="0.28" />
                    <stop offset="100%" stopColor="#4B96E8" stopOpacity="0" />
                  </radialGradient>
                  <linearGradient id="wingTop" x1="0%" y1="0%" x2="100%" y2="100%">
                    <stop offset="0%" stopColor="#F8FAFC" />
                    <stop offset="55%" stopColor="#CBD8EA" />
                    <stop offset="100%" stopColor="#8FA6C4" />
                  </linearGradient>
                  <linearGradient id="wingBottom" x1="0%" y1="0%" x2="100%" y2="100%">
                    <stop offset="0%" stopColor="#647B9C" />
                    <stop offset="100%" stopColor="#334766" />
                  </linearGradient>
                  <linearGradient id="glassGlare" x1="0%" y1="0%" x2="100%" y2="100%">
                    <stop offset="0%" stopColor="#FFFFFF" stopOpacity="0.22" />
                    <stop offset="32%" stopColor="#FFFFFF" stopOpacity="0.04" />
                    <stop offset="100%" stopColor="#FFFFFF" stopOpacity="0" />
                  </linearGradient>
                </defs>

                {/* High-altitude solar scatter */}
                <rect width="260" height="364" fill="url(#sunGlow)" />

                {/* Distant contrail */}
                <path
                  d="M -10 156 Q 75 166 150 176"
                  stroke="#FFFFFF"
                  strokeWidth="1.2"
                  strokeOpacity="0.55"
                  fill="none"
                />

                {/* Soft layered stratosphere cloud deck */}
                <g filter="url(#cloudBlur)">
                  <ellipse cx="62" cy="284" rx="115" ry="26" fill="#FFFFFF" opacity="0.62" />
                  <ellipse cx="195" cy="296" rx="110" ry="28" fill="#E2F0FF" opacity="0.75" />
                  <ellipse cx="115" cy="322" rx="145" ry="34" fill="#FFFFFF" opacity="0.88" />
                  <ellipse cx="170" cy="350" rx="150" ry="36" fill="#F8FBFF" opacity="0.95" />
                </g>

                {/* Realistic swept jet wing & blended winglet in perspective */}
                <path
                  d="M 272 252 L 106 208 C 94 205 88 197 84 166 L 94 168 C 100 189 107 195 121 198 L 272 222 Z"
                  fill="url(#wingTop)"
                />
                <path
                  d="M 272 252 L 106 208 L 122 214 L 272 260 Z"
                  fill="url(#wingBottom)"
                />

                {/* Subtle flap track fairings */}
                <ellipse
                  cx="176"
                  cy="231"
                  rx="7"
                  ry="2.2"
                  fill="#475E7E"
                  transform="rotate(13 176 231)"
                />
                <ellipse
                  cx="222"
                  cy="244"
                  rx="8.5"
                  ry="2.6"
                  fill="#475E7E"
                  transform="rotate(13 222 244)"
                />

                {/* Diagonal acrylic glass specular reflection */}
                <polygon points="0,0 138,0 42,364 0,364" fill="url(#glassGlare)" />
              </svg>

              {/* Partially Raised Practical Cabin Window Shade */}
              <div
                className="pointer-events-none absolute inset-x-0 top-0 h-[44px] border-b border-slate-500/50 shadow-[0_6px_14px_rgba(2,6,23,0.45)] flex items-end justify-center pb-1.5"
                style={{
                  background:
                    'linear-gradient(180deg, #CBD5E1 0%, #94A3B8 78%, #64748B 100%)',
                }}
              >
                <div className="w-12 h-1.5 rounded-full bg-slate-700/75 border border-white/25" />
              </div>

              {/* Authentic Cabin Window Pressure Breather Hole */}
              <div className="pointer-events-none absolute bottom-5 left-1/2 -translate-x-1/2 w-2 h-2 rounded-full bg-slate-900/35 ring-1 ring-white/50" />

              {/* Inner Glass Depth Vignette */}
              <div className="pointer-events-none absolute inset-0 rounded-[9999px] shadow-[inset_0_10px_22px_rgba(2,6,23,0.45),inset_0_-10px_18px_rgba(2,6,23,0.22)]" />
            </div>
          </div>
        </div>

        {/* Flush Fuselage Telemetry Strip */}
        <div className="mt-5 flex items-center justify-between rounded-full border border-white/12 bg-[#071831]/80 px-4 py-1.5 text-[10px] font-mono text-slate-200 backdrop-blur-md">
          <span className="inline-flex items-center gap-1.5">
            <span className="w-1.5 h-1.5 rounded-full bg-accent-teal" />
            CRUISE · 38,000 FT
          </span>
          <span className="text-sky-300">MACH 0.84</span>
        </div>
      </div>
    </div>
  );
}
