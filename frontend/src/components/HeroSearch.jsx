import React, { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { ArrowLeftRight, ArrowRight, ShieldCheck } from 'lucide-react';
import { flightsApi, unwrapList } from '../lib/api';
import CabinWindow from './CabinWindow';

const FALLBACK_AIRPORTS = [
  { id: '', code: 'DEL', city: 'New Delhi', name: 'Indira Gandhi International' },
  { id: '', code: 'BOM', city: 'Mumbai', name: 'Chhatrapati Shivaji Maharaj Intl' },
  { id: '', code: 'BLR', city: 'Bengaluru', name: 'Kempegowda International' },
  { id: '', code: 'DXB', city: 'Dubai', name: 'Dubai International' },
  { id: '', code: 'LHR', city: 'London', name: 'London Heathrow' },
  { id: '', code: 'SIN', city: 'Singapore', name: 'Singapore Changi' },
  { id: '', code: 'JFK', city: 'New York', name: 'John F. Kennedy Intl' },
];

export default function HeroSearch() {
  const navigate = useNavigate();
  const [airports, setAirports] = useState(FALLBACK_AIRPORTS);
  const [tripType, setTripType] = useState('round-trip');
  const [originText, setOriginText] = useState('New Delhi (DEL)');
  const [destText, setDestText] = useState('Mumbai (BOM)');
  const [originId, setOriginId] = useState('');
  const [destId, setDestId] = useState('');
  const [departureDate, setDepartureDate] = useState(() => {
    const d = new Date();
    d.setDate(d.getDate() + 3);
    return d.toISOString().split('T')[0];
  });
  const [returnDate, setReturnDate] = useState(() => {
    const d = new Date();
    d.setDate(d.getDate() + 10);
    return d.toISOString().split('T')[0];
  });
  const [adults, setAdults] = useState(2);
  const [cabin, setCabin] = useState('Business');
  const [openDropdown, setOpenDropdown] = useState(null); // 'origin' | 'dest' | 'cabin' | null

  useEffect(() => {
    let active = true;
    flightsApi
      .listAirports()
      .then((res) => {
        const list = unwrapList(res);
        if (active && list.length > 0) {
          setAirports(list);
          const del = list.find((a) => a.code === 'DEL') || list[0];
          const bom = list.find((a) => a.code === 'BOM') || list[1] || list[0];
          if (del) {
            setOriginText(`${del.city} (${del.code})`);
            setOriginId(del.id);
          }
          if (bom) {
            setDestText(`${bom.city} (${bom.code})`);
            setDestId(bom.id);
          }
        }
      })
      .catch(() => {
        // Keep fallback airports when backend is offline
      });
    return () => {
      active = false;
    };
  }, []);

  const filterAirports = (query) => {
    const q = query.trim().toLowerCase();
    if (!q) return airports.slice(0, 8);
    return airports
      .filter(
        (a) =>
          a.code?.toLowerCase().includes(q) ||
          a.city?.toLowerCase().includes(q) ||
          a.name?.toLowerCase().includes(q)
      )
      .slice(0, 8);
  };

  const handleSwap = () => {
    setOriginText(destText);
    setDestText(originText);
    setOriginId(destId);
    setDestId(originId);
  };

  const handleSubmit = (e) => {
    e.preventDefault();
    const params = new URLSearchParams();
    if (originId) params.set('origin', originId);
    if (destId) params.set('destination', destId);
    if (!originId && originText) {
      const codeMatch = originText.match(/\(([A-Z]{3})\)/);
      params.set('search', codeMatch ? codeMatch[1] : originText);
    }
    if (departureDate) params.set('departure_date', departureDate);
    params.set('passengers', String(adults));
    params.set('cabin', cabin);
    navigate(`/flights?${params.toString()}`);
  };

  return (
    <section className="relative overflow-hidden bg-[#071831] text-white">
      {/* Layered Stratosphere Background + Swiss Grid + Trajectory Arcs + Altitude Ticks */}
      <div className="pointer-events-none absolute inset-0">
        <div
          className="absolute inset-0"
          style={{
            background:
              'radial-gradient(ellipse 75% 58% at 74% 42%, rgba(56, 145, 255, 0.24), transparent 65%), radial-gradient(ellipse 90% 48% at 24% 96%, rgba(120, 185, 255, 0.16), transparent 60%), linear-gradient(180deg, #050F21 0%, #071831 55%, #0B254B 100%)',
          }}
        />
        <div className="swiss-grid-dark absolute inset-0 opacity-80" />
        <svg
          className="absolute inset-0 w-full h-full opacity-35"
          viewBox="0 0 1280 720"
          fill="none"
          preserveAspectRatio="xMidYMid slice"
        >
          <path
            d="M 60 500 Q 430 160 980 300"
            stroke="url(#heroArc1)"
            strokeWidth="1.2"
            strokeDasharray="4 6"
          />
          <path d="M -20 390 Q 380 240 860 470" stroke="url(#heroArc2)" strokeWidth="1" />
          <circle cx="270" cy="348" r="3" fill="#60A5FA" />
          <circle cx="590" cy="252" r="3.5" fill="#93C5FD" />
          <defs>
            <linearGradient id="heroArc1" x1="60" y1="500" x2="980" y2="300" gradientUnits="userSpaceOnUse">
              <stop stopColor="#3B9EFF" stopOpacity="0" />
              <stop offset="0.5" stopColor="#7CC4FF" stopOpacity="0.85" />
              <stop offset="1" stopColor="#3B9EFF" stopOpacity="0" />
            </linearGradient>
            <linearGradient id="heroArc2" x1="-20" y1="390" x2="860" y2="470" gradientUnits="userSpaceOnUse">
              <stop stopColor="#94A3B8" stopOpacity="0" />
              <stop offset="0.5" stopColor="#94A3B8" stopOpacity="0.45" />
              <stop offset="1" stopColor="#94A3B8" stopOpacity="0" />
            </linearGradient>
          </defs>
        </svg>

        {/* Side Altitude Ruler Ticks (2xl+ so no overlap at 1280px) */}
        <div className="hidden 2xl:flex flex-col justify-between py-20 pl-4 absolute inset-y-0 left-0 opacity-35 font-mono text-[10px] text-sky-200">
          <span>FL410</span>
          <div className="h-20 w-2.5 border-l border-y border-sky-300/40" />
          <span>FL350</span>
          <div className="h-20 w-2.5 border-l border-y border-sky-300/40" />
          <span>FL280</span>
        </div>

        {/* Lower Horizon Cloud Mist */}
        <div
          className="absolute inset-x-0 bottom-0 h-36"
          style={{
            background:
              'linear-gradient(180deg, transparent 0%, rgba(160, 205, 255, 0.08) 60%, rgba(7, 24, 49, 0.96) 100%)',
          }}
        />
      </div>

      <div className="relative max-w-[1280px] mx-auto px-6 pt-12 pb-12">
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-10 items-center">
          {/* Left 7 cols: Editorial Typography + Glassmorphic Flight Search Bar */}
          <div className="lg:col-span-7 z-10">
            <div className="inline-flex items-center gap-2 rounded-full border border-sky-300/25 bg-white/5 px-3.5 py-1 text-[11px] font-mono uppercase tracking-[0.2em] text-sky-200">
              <span className="w-2 h-2 rounded-full bg-accent-teal" />
              AeroWay Precision Aviation
            </div>

            <h1 className="mt-5 font-display text-4xl sm:text-[48px] lg:text-[54px] leading-[1.02] font-bold tracking-[-0.035em] text-white">
              Altitude,
              <br />
              <span className="text-sky-200">Refined.</span>
            </h1>

            <p className="mt-4 max-w-xl text-base text-slate-300 leading-relaxed">
              Search transparent fares across global corridors, lock your exact cabin seat in real
              time, and board with instant QR &amp; PDF passes.
            </p>

            {/* Floating Glassmorphic Search Panel */}
            <div className="mt-7 rounded-2xl border border-white/15 bg-slate-900/60 p-4 shadow-2xl backdrop-blur-xl">
              <div className="flex flex-wrap items-center justify-between gap-3 pb-3 border-b border-white/10">
                <div
                  role="tablist"
                  aria-label="Travel type"
                  className="inline-flex items-center gap-1 p-1 rounded-lg bg-white/5 border border-white/10"
                >
                  {[
                    { id: 'round-trip', label: 'Round Trip' },
                    { id: 'one-way', label: 'One Way' },
                    { id: 'multi-city', label: 'Multi-City' },
                  ].map((tab) => (
                    <button
                      key={tab.id}
                      type="button"
                      role="tab"
                      aria-selected={tripType === tab.id}
                      onClick={() => setTripType(tab.id)}
                      className={`px-3.5 py-1.5 rounded-md font-label text-xs font-semibold transition ${
                        tripType === tab.id
                          ? 'bg-white text-[#071831]'
                          : 'text-slate-300 hover:text-white'
                      }`}
                    >
                      {tab.label}
                    </button>
                  ))}
                </div>
                <div className="flex items-center gap-1.5 text-xs text-sky-200/80 font-mono">
                  <ShieldCheck className="w-4 h-4 text-accent-teal" />
                  <span>Instant PNR &amp; QR E-Ticket</span>
                </div>
              </div>

              <form onSubmit={handleSubmit} className="pt-4 space-y-2.5" noValidate>
                {/* Row 1: Origin & Destination */}
                <div className="grid grid-cols-1 sm:grid-cols-[1fr_auto_1fr] gap-2.5 items-center relative">
                  <div className="relative h-[58px] flex flex-col justify-center rounded-xl border border-white/15 bg-white/[0.04] px-3.5 py-2 focus-within:border-sky-400/60 transition">
                    <label
                      htmlFor="origin-input"
                      className="block font-mono text-[10px] uppercase tracking-wider text-slate-400 leading-none mb-1"
                    >
                      From
                    </label>
                    <input
                      id="origin-input"
                      type="text"
                      value={originText}
                      onFocus={() => setOpenDropdown('origin')}
                      onChange={(e) => {
                        setOriginText(e.target.value);
                        setOriginId('');
                        setOpenDropdown('origin');
                      }}
                      autoComplete="off"
                      placeholder="City or IATA code"
                      className="w-full bg-transparent border-0 p-0 text-sm font-semibold text-white placeholder:text-slate-400 focus:outline-none leading-tight"
                    />
                    {openDropdown === 'origin' && (
                      <div className="absolute left-0 right-0 top-full mt-1.5 bg-[#0B1E3B] border border-white/15 rounded-xl shadow-2xl z-30 py-1 max-h-56 overflow-y-auto">
                        {filterAirports(originText).map((a) => (
                          <button
                            key={a.id || a.code}
                            type="button"
                            onClick={() => {
                              setOriginText(`${a.city} (${a.code})`);
                              setOriginId(a.id || '');
                              setOpenDropdown(null);
                            }}
                            className="w-full text-left px-3.5 py-2 text-xs hover:bg-white/10 flex items-center justify-between gap-2"
                          >
                            <span className="text-white font-medium truncate">
                              {a.city} — {a.name}
                            </span>
                            <span className="font-mono text-sky-300 font-semibold">{a.code}</span>
                          </button>
                        ))}
                      </div>
                    )}
                  </div>

                  <div className="flex justify-center">
                    <button
                      type="button"
                      onClick={handleSwap}
                      aria-label="Swap airports"
                      className="w-9 h-9 rounded-full border border-white/20 bg-[#0B2245] text-sky-300 flex items-center justify-center hover:bg-sky-500 hover:text-white transition shadow-md"
                    >
                      <ArrowLeftRight className="w-4 h-4" />
                    </button>
                  </div>

                  <div className="relative h-[58px] flex flex-col justify-center rounded-xl border border-white/15 bg-white/[0.04] px-3.5 py-2 focus-within:border-sky-400/60 transition">
                    <label
                      htmlFor="destination-input"
                      className="block font-mono text-[10px] uppercase tracking-wider text-slate-400 leading-none mb-1"
                    >
                      To
                    </label>
                    <input
                      id="destination-input"
                      type="text"
                      value={destText}
                      onFocus={() => setOpenDropdown('dest')}
                      onChange={(e) => {
                        setDestText(e.target.value);
                        setDestId('');
                        setOpenDropdown('dest');
                      }}
                      autoComplete="off"
                      placeholder="City or IATA code"
                      className="w-full bg-transparent border-0 p-0 text-sm font-semibold text-white placeholder:text-slate-400 focus:outline-none leading-tight"
                    />
                    {openDropdown === 'dest' && (
                      <div className="absolute left-0 right-0 top-full mt-1.5 bg-[#0B1E3B] border border-white/15 rounded-xl shadow-2xl z-30 py-1 max-h-56 overflow-y-auto">
                        {filterAirports(destText).map((a) => (
                          <button
                            key={a.id || a.code}
                            type="button"
                            onClick={() => {
                              setDestText(`${a.city} (${a.code})`);
                              setDestId(a.id || '');
                              setOpenDropdown(null);
                            }}
                            className="w-full text-left px-3.5 py-2 text-xs hover:bg-white/10 flex items-center justify-between gap-2"
                          >
                            <span className="text-white font-medium truncate">
                              {a.city} — {a.name}
                            </span>
                            <span className="font-mono text-sky-300 font-semibold">{a.code}</span>
                          </button>
                        ))}
                      </div>
                    )}
                  </div>
                </div>

                {/* Row 2: Departure, Return, Cabin & Search CTA (Uniform h-[58px] flush alignment) */}
                <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-12 gap-2.5 items-stretch relative">
                  <div className="lg:col-span-3 h-[58px] w-full flex flex-col justify-center rounded-xl border border-white/15 bg-white/[0.04] px-3.5 py-2 hover:border-white/30 transition">
                    <label
                      htmlFor="departure-date"
                      className="block font-mono text-[10px] uppercase tracking-wider text-slate-400 leading-none mb-1"
                    >
                      Departure
                    </label>
                    <input
                      id="departure-date"
                      type="date"
                      value={departureDate}
                      onChange={(e) => setDepartureDate(e.target.value)}
                      className="w-full bg-transparent border-0 p-0 text-xs font-semibold text-white tabular-nums focus:outline-none [color-scheme:dark]"
                    />
                  </div>

                  <div
                    className={`lg:col-span-3 h-[58px] w-full flex flex-col justify-center rounded-xl border border-white/15 bg-white/[0.04] px-3.5 py-2 transition ${
                      tripType === 'one-way' ? 'opacity-45' : 'hover:border-white/30'
                    }`}
                  >
                    <label
                      htmlFor="return-date"
                      className="block font-mono text-[10px] uppercase tracking-wider text-slate-400 leading-none mb-1"
                    >
                      Return
                    </label>
                    <input
                      id="return-date"
                      type="date"
                      disabled={tripType === 'one-way'}
                      value={returnDate}
                      onChange={(e) => setReturnDate(e.target.value)}
                      className="w-full bg-transparent border-0 p-0 text-xs font-semibold text-white tabular-nums focus:outline-none disabled:cursor-not-allowed [color-scheme:dark]"
                    />
                  </div>

                  {/* Passengers & Cabin */}
                  <div className="lg:col-span-3 relative">
                    <button
                      type="button"
                      onClick={() => setOpenDropdown(openDropdown === 'cabin' ? null : 'cabin')}
                      className="h-[58px] w-full flex flex-col justify-center text-left rounded-xl border border-white/15 bg-white/[0.04] px-3.5 py-2 hover:border-white/30 transition"
                    >
                      <span className="block font-mono text-[10px] uppercase tracking-wider text-slate-400 leading-none mb-1">
                        Cabin
                      </span>
                      <span className="block text-sm font-semibold text-white whitespace-nowrap truncate tabular-nums leading-tight">
                        {adults} Pax · {cabin}
                      </span>
                    </button>

                    {openDropdown === 'cabin' && (
                      <div className="absolute right-0 top-full mt-1.5 w-64 bg-[#0B1E3B] border border-white/15 rounded-xl p-3.5 shadow-2xl z-30 space-y-3 text-xs">
                        <div className="flex items-center justify-between">
                          <span className="text-slate-200 font-medium">Passengers</span>
                          <div className="flex items-center gap-2.5">
                            <button
                              type="button"
                              onClick={() => setAdults((a) => Math.max(1, a - 1))}
                              className="w-7 h-7 rounded-lg border border-white/15 hover:bg-white/10"
                            >
                              -
                            </button>
                            <span className="font-mono font-semibold w-4 text-center">{adults}</span>
                            <button
                              type="button"
                              onClick={() => setAdults((a) => Math.min(9, a + 1))}
                              className="w-7 h-7 rounded-lg border border-white/15 hover:bg-white/10"
                            >
                              +
                            </button>
                          </div>
                        </div>
                        <div className="grid grid-cols-2 gap-1.5 pt-2.5 border-t border-white/10">
                          {['Economy', 'Business'].map((c) => (
                            <button
                              key={c}
                              type="button"
                              onClick={() => {
                                setCabin(c);
                                setOpenDropdown(null);
                              }}
                              className={`px-2.5 py-1.5 rounded-lg border text-xs font-medium transition ${
                                cabin === c
                                  ? 'border-sky-400 bg-sky-500/20 text-white'
                                  : 'border-white/15 text-slate-300 hover:text-white'
                              }`}
                            >
                              {c}
                            </button>
                          ))}
                        </div>
                      </div>
                    )}
                  </div>

                  {/* Search CTA */}
                  <div className="lg:col-span-3">
                    <button
                      type="submit"
                      className="w-full h-[58px] inline-flex items-center justify-center gap-1.5 rounded-xl bg-white text-[#071831] font-label text-sm font-semibold shadow-lg hover:bg-sky-100 transition whitespace-nowrap"
                    >
                      <span>Search Flights</span>
                      <ArrowRight className="w-4 h-4" />
                    </button>
                  </div>
                </div>
              </form>
            </div>
          </div>

          {/* Right 5 cols: Realistic Sculpted Aircraft Cabin Window */}
          <div className="lg:col-span-5">
            <CabinWindow />
          </div>
        </div>

        {/* Bottom 3-Column Swiss Metric Bar */}
        <div className="mt-12 grid grid-cols-1 sm:grid-cols-3 divide-y sm:divide-y-0 sm:divide-x divide-white/10 border-t border-white/10 pt-7">
          <div className="pb-4 sm:pb-0 sm:pr-8">
            <div className="font-mono text-2xl font-semibold tabular-nums text-white">142</div>
            <div className="mt-1 text-[11px] uppercase tracking-wider text-slate-400">
              Active Daily Flights
            </div>
          </div>
          <div className="py-4 sm:py-0 sm:px-8">
            <div className="font-mono text-2xl font-semibold tabular-nums text-white">99.2%</div>
            <div className="mt-1 text-[11px] uppercase tracking-wider text-slate-400">
              On-Time Performance
            </div>
          </div>
          <div className="pt-4 sm:pt-0 sm:pl-8">
            <div className="text-2xl font-semibold text-white">Instant QR</div>
            <div className="mt-1 text-[11px] uppercase tracking-wider text-slate-400">
              Atomic Seat Lock &amp; PDF Boarding Pass
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
