import React, { useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { Plane, Clock, Search, ArrowRight, AlertCircle } from 'lucide-react';
import { flightsApi, unwrapList } from '../lib/api';
import { useWebSocket } from '../hooks/useWebSocket';

function formatTime(iso) {
  if (!iso) return '--:--';
  const d = new Date(iso);
  return d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
}

function formatDate(iso) {
  if (!iso) return '';
  const d = new Date(iso);
  return d.toLocaleDateString([], { day: '2-digit', month: 'short', year: 'numeric' });
}

export default function FlightsPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const [flights, setFlights] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [queryText, setQueryText] = useState(searchParams.get('search') || '');
  const [departureDate, setDepartureDate] = useState(searchParams.get('departure_date') || '');

  const origin = searchParams.get('origin') || '';
  const destination = searchParams.get('destination') || '';
  const search = searchParams.get('search') || '';
  const depDate = searchParams.get('departure_date') || '';

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError('');
    flightsApi
      .listFlights({
        origin,
        destination,
        search,
        departure_date: depDate,
      })
      .then((res) => {
        if (active) setFlights(unwrapList(res));
      })
      .catch((err) => {
        if (active) setError(err.message || 'Unable to load flights from backend.');
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [origin, destination, search, depDate]);

  const { status: wsStatus } = useWebSocket({
    path: '/ws/flights/',
    enabled: true,
    onMessage: (data) => {
      if (!data?.flight_id) return;
      if (data.type === 'flight_update') {
        setFlights((prev) =>
          prev.map((f) =>
            String(f.id) === String(data.flight_id)
              ? {
                  ...f,
                  status: data.status ?? f.status,
                  gate: data.gate ?? f.gate,
                  terminal: data.terminal ?? f.terminal,
                  departure_time: data.departure_time ?? f.departure_time,
                  arrival_time: data.arrival_time ?? f.arrival_time,
                  seats_available:
                    typeof data.seats_available === 'number'
                      ? data.seats_available
                      : f.seats_available,
                  total_seats:
                    typeof data.total_seats === 'number' ? data.total_seats : f.total_seats,
                }
              : f
          )
        );
      } else if (data.type === 'seat_map_update') {
        setFlights((prev) =>
          prev.map((f) =>
            String(f.id) === String(data.flight_id)
              ? {
                  ...f,
                  seats_available:
                    typeof data.seats_available === 'number'
                      ? data.seats_available
                      : f.seats_available,
                }
              : f
          )
        );
      }
    },
  });

  const handleFilterSubmit = (e) => {
    e.preventDefault();
    const next = {};
    if (queryText.trim()) next.search = queryText.trim();
    if (departureDate) next.departure_date = departureDate;
    setSearchParams(next);
  };

  return (
    <div className="min-h-[70vh]">
      {/* Dark top banner */}
      <div className="bg-[#071831] text-white border-b border-white/10">
        <div className="max-w-[1280px] mx-auto px-6 py-8">
          <div className="flex flex-wrap items-center gap-3">
            <div className="font-mono text-[11px] uppercase tracking-[0.2em] text-sky-300">
              Live Flight Inventory
            </div>
            <span
              className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full font-mono text-[10px] uppercase border ${
                wsStatus === 'connected'
                  ? 'border-emerald-400/35 bg-emerald-500/15 text-emerald-300'
                  : 'border-white/15 bg-white/5 text-slate-400'
              }`}
            >
              <span
                className={`w-1.5 h-1.5 rounded-full ${
                  wsStatus === 'connected' ? 'bg-emerald-400 animate-pulse' : 'bg-slate-400'
                }`}
              />
              {wsStatus === 'connected' ? 'Live Feed' : 'Connecting'}
            </span>
          </div>
          <h1 className="mt-1 font-display text-3xl font-bold tracking-tight">
            Available Flights
          </h1>
          <form
            onSubmit={handleFilterSubmit}
            className="mt-5 grid grid-cols-1 sm:grid-cols-12 gap-3 max-w-3xl"
          >
            <div className="sm:col-span-6 relative">
              <Search className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
              <input
                type="text"
                value={queryText}
                onChange={(e) => setQueryText(e.target.value)}
                placeholder="Search flight number, airport code (DEL, BOM, LHR)..."
                className="w-full h-11 pl-10 pr-3.5 rounded-xl bg-white/10 border border-white/15 text-sm text-white placeholder:text-slate-400 focus:outline-none focus:border-sky-400"
              />
            </div>
            <div className="sm:col-span-3">
              <input
                type="date"
                value={departureDate}
                onChange={(e) => setDepartureDate(e.target.value)}
                className="w-full h-11 px-3.5 rounded-xl bg-white/10 border border-white/15 text-sm text-white focus:outline-none focus:border-sky-400 [color-scheme:dark]"
              />
            </div>
            <div className="sm:col-span-3 flex gap-2">
              <button
                type="submit"
                className="flex-1 h-11 rounded-xl bg-white text-[#071831] text-sm font-semibold hover:bg-sky-100 transition"
              >
                Filter
              </button>
              {(search || depDate || origin || destination) && (
                <button
                  type="button"
                  onClick={() => {
                    setQueryText('');
                    setDepartureDate('');
                    setSearchParams({});
                  }}
                  className="px-3 h-11 rounded-xl border border-white/20 text-xs text-slate-200 hover:bg-white/10 transition"
                >
                  Clear
                </button>
              )}
            </div>
          </form>
        </div>
      </div>

      {/* Results list */}
      <div className="max-w-[1280px] mx-auto px-6 py-10">
        {loading && (
          <div className="space-y-4">
            {[1, 2, 3].map((i) => (
              <div
                key={i}
                className="h-32 rounded-2xl bg-surface border border-border animate-pulse"
              />
            ))}
          </div>
        )}

        {!loading && error && (
          <div className="rounded-2xl border border-error/25 bg-error-surface p-6 flex items-start gap-3 text-error">
            <AlertCircle className="w-5 h-5 mt-0.5 shrink-0" />
            <div>
              <div className="font-semibold text-sm">Could not load flights</div>
              <p className="text-xs mt-1 text-slate-700">
                {error}. Make sure the Django server is running on port 8000 (`daphne
                config.asgi:application` or `python manage.py runserver`).
              </p>
            </div>
          </div>
        )}

        {!loading && !error && flights.length === 0 && (
          <div className="rounded-2xl border border-border bg-surface p-10 text-center">
            <Plane className="w-8 h-8 mx-auto text-secondary-text" />
            <h2 className="mt-3 font-headline text-lg font-semibold text-primary-text">
              No flights matched your search
            </h2>
            <p className="mt-1 text-sm text-secondary-text">
              Try clearing your filters or run `python manage.py seed_flights` on the backend.
            </p>
          </div>
        )}

        {!loading && !error && flights.length > 0 && (
          <div className="space-y-4">
            <div className="text-xs font-mono uppercase tracking-wider text-secondary-text">
              Showing {flights.length} flight{flights.length === 1 ? '' : 's'}
            </div>
            {flights.map((flight) => {
              const originCode = flight.route?.origin?.code || 'ORG';
              const destCode = flight.route?.destination?.code || 'DST';
              const originCity = flight.route?.origin?.city || '';
              const destCity = flight.route?.destination?.city || '';
              const minFare =
                flight.fare_rules && flight.fare_rules.length > 0
                  ? Math.min(...flight.fare_rules.map((r) => Number(r.price)))
                  : null;

              return (
                <article
                  key={flight.id}
                  className="rounded-2xl border border-border bg-surface p-6 shadow-sm hover:border-primary-blue/40 transition"
                >
                  <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-center">
                    <div className="lg:col-span-3">
                      <div className="flex items-center gap-2">
                        <span className="font-mono text-sm font-bold text-primary-navy">
                          {flight.flight_number}
                        </span>
                        <span className="px-2 py-0.5 rounded-full text-[11px] font-medium bg-secondary-blue text-action-blue uppercase">
                          {flight.status || 'scheduled'}
                        </span>
                      </div>
                      <div className="mt-1 text-sm font-medium text-primary-text">
                        {flight.airline?.name || 'AeroWay Airlines'}
                      </div>
                      <div className="text-xs text-secondary-text">
                        {flight.aircraft?.model || 'Aircraft'} · {flight.seats_available} seats left
                      </div>
                    </div>

                    <div className="lg:col-span-5 flex items-center justify-between gap-4">
                      <div>
                        <div className="font-mono text-2xl font-bold tabular-nums text-primary-navy">
                          {formatTime(flight.departure_time)}
                        </div>
                        <div className="font-mono text-xs font-semibold text-primary-text">
                          {originCode}
                        </div>
                        <div className="text-xs text-secondary-text">{originCity}</div>
                      </div>

                      <div className="flex-1 flex flex-col items-center px-2">
                        <div className="text-[11px] font-mono text-secondary-text flex items-center gap-1">
                          <Clock className="w-3 h-3" />
                          <span>{formatDate(flight.departure_time)}</span>
                        </div>
                        <div className="w-full h-px bg-border my-2 relative">
                          <Plane className="w-3.5 h-3.5 text-primary-blue absolute left-1/2 -translate-x-1/2 -translate-y-1/2 bg-surface" />
                        </div>
                        <div className="text-[11px] text-secondary-text">Direct</div>
                      </div>

                      <div className="text-right">
                        <div className="font-mono text-2xl font-bold tabular-nums text-primary-navy">
                          {formatTime(flight.arrival_time)}
                        </div>
                        <div className="font-mono text-xs font-semibold text-primary-text">
                          {destCode}
                        </div>
                        <div className="text-xs text-secondary-text">{destCity}</div>
                      </div>
                    </div>

                    <div className="lg:col-span-4 flex items-center justify-between lg:justify-end gap-5 pt-4 lg:pt-0 border-t lg:border-t-0 border-border">
                      <div className="text-left lg:text-right">
                        <div className="text-[11px] uppercase tracking-wider text-secondary-text font-mono">
                          Starting From
                        </div>
                        <div className="font-mono text-2xl font-bold tabular-nums text-primary-navy">
                          {minFare !== null ? `$${minFare.toFixed(2)}` : '—'}
                        </div>
                      </div>
                      <Link
                        to={`/flights/${flight.id}/seats`}
                        className="inline-flex items-center gap-1.5 px-5 py-3 rounded-xl bg-action-blue text-white text-sm font-semibold hover:bg-secondary-30 transition whitespace-nowrap"
                      >
                        <span>Select Seat</span>
                        <ArrowRight className="w-4 h-4" />
                      </Link>
                    </div>
                  </div>
                </article>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}
