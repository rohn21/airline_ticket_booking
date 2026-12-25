import React, { useEffect, useState } from 'react';
import { useParams, Link } from 'react-router-dom';
import { CheckCircle2, XCircle, Plane, Calendar, MapPin, ShieldCheck } from 'lucide-react';
import { ticketsApi } from '../lib/api';

function formatDateTime(iso) {
  if (!iso) return 'TBD';
  const d = new Date(iso);
  return d.toLocaleString([], {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}

export default function BoardingPassVerifyPage() {
  const { pnr } = useParams();
  const [pass, setPass] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError('');
    ticketsApi
      .verifyPass(pnr)
      .then((data) => {
        if (active) setPass(data);
      })
      .catch((err) => {
        if (active) setError(err.message || 'Boarding pass could not be verified.');
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [pnr]);

  if (loading) {
    return (
      <div className="max-w-lg mx-auto px-5 py-12">
        <div className="h-80 rounded-3xl bg-surface border border-border animate-pulse" />
      </div>
    );
  }

  if (error || !pass) {
    return (
      <div className="max-w-lg mx-auto px-5 py-12">
        <div className="rounded-3xl border border-error/25 bg-surface p-8 text-center shadow-sm space-y-3">
          <XCircle className="w-10 h-10 text-error mx-auto" />
          <h1 className="font-headline text-xl font-bold text-primary-navy">
            Invalid Boarding Pass
          </h1>
          <p className="text-sm text-secondary-text">{error || `PNR ${pnr} was not found.`}</p>
          <Link
            to="/manage"
            className="inline-flex items-center px-5 py-2.5 rounded-xl bg-action-blue text-white text-xs font-semibold"
          >
            Look Up Booking
          </Link>
        </div>
      </div>
    );
  }

  return (
    <div className="max-w-lg mx-auto px-5 py-10">
      <div className="rounded-3xl overflow-hidden border border-border bg-surface shadow-xl">
        {/* Top Aviation Header */}
        <div className="bg-[#071831] text-white px-6 py-6">
          <div className="flex items-center justify-between gap-3">
            <div className="inline-flex items-center gap-1.5 text-xs font-mono uppercase tracking-[0.18em] text-sky-300">
              <ShieldCheck className="w-4 h-4 text-accent-teal" />
              AeroWay E-Boarding Pass
            </div>
            <span
              className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-[11px] font-mono font-semibold uppercase ${
                pass.verified
                  ? 'bg-emerald-500/20 text-emerald-300 border border-emerald-400/30'
                  : 'bg-amber-500/20 text-amber-300 border border-amber-400/30'
              }`}
            >
              {pass.verified ? (
                <>
                  <CheckCircle2 className="w-3.5 h-3.5" />
                  Verified
                </>
              ) : (
                pass.booking_status
              )}
            </span>
          </div>

          <div className="mt-6 flex items-center justify-between">
            <div>
              <div className="font-mono text-3xl font-bold tracking-tight">{pass.origin?.code}</div>
              <div className="text-xs text-slate-300">{pass.origin?.city}</div>
            </div>
            <div className="flex flex-col items-center px-3">
              <Plane className="w-5 h-5 text-sky-300" />
              <span className="mt-1 font-mono text-[11px] text-sky-200">{pass.flight_number}</span>
            </div>
            <div className="text-right">
              <div className="font-mono text-3xl font-bold tracking-tight">
                {pass.destination?.code}
              </div>
              <div className="text-xs text-slate-300">{pass.destination?.city}</div>
            </div>
          </div>
        </div>

        {/* Perforation Divider */}
        <div className="border-t-2 border-dashed border-border" />

        {/* Boarding Details */}
        <div className="p-6 space-y-5">
          <div className="grid grid-cols-3 gap-3 text-center">
            <div className="rounded-xl bg-surface-subtle border border-border p-3">
              <div className="font-mono text-[10px] uppercase text-secondary-text">PNR</div>
              <div className="mt-0.5 font-mono text-base font-bold text-action-blue">
                {pass.pnr}
              </div>
            </div>
            <div className="rounded-xl bg-surface-subtle border border-border p-3">
              <div className="font-mono text-[10px] uppercase text-secondary-text">Terminal</div>
              <div className="mt-0.5 font-mono text-base font-bold text-primary-navy">
                {pass.terminal}
              </div>
            </div>
            <div className="rounded-xl bg-surface-subtle border border-border p-3">
              <div className="font-mono text-[10px] uppercase text-secondary-text">Gate</div>
              <div className="mt-0.5 font-mono text-base font-bold text-primary-navy">
                {pass.gate}
              </div>
            </div>
          </div>

          <div className="space-y-2 text-sm">
            <div className="flex items-center justify-between py-2 border-b border-border">
              <span className="text-secondary-text inline-flex items-center gap-1.5 text-xs">
                <Calendar className="w-3.5 h-3.5 text-action-blue" />
                Departure
              </span>
              <span className="font-mono text-xs font-semibold text-primary-navy">
                {formatDateTime(pass.departure_time)}
              </span>
            </div>
            <div className="flex items-center justify-between py-2 border-b border-border">
              <span className="text-secondary-text inline-flex items-center gap-1.5 text-xs">
                <MapPin className="w-3.5 h-3.5 text-action-blue" />
                Cabin Class
              </span>
              <span className="text-xs font-semibold text-primary-navy">
                {pass.fare_class} · {pass.airline}
              </span>
            </div>
          </div>

          <div>
            <div className="font-mono text-[10px] uppercase tracking-wider text-secondary-text mb-2">
              Passengers &amp; Assigned Seats
            </div>
            <div className="space-y-2">
              {(pass.passengers || []).map((p, idx) => (
                <div
                  key={`${p.name}-${idx}`}
                  className="rounded-xl bg-secondary-blue/50 border border-action-blue/20 px-4 py-2.5 flex items-center justify-between"
                >
                  <div>
                    <div className="text-sm font-semibold text-primary-navy">{p.name}</div>
                    <div className="text-[11px] text-secondary-text">{p.passenger_type}</div>
                  </div>
                  <div className="text-right">
                    <div className="font-mono text-[10px] uppercase text-secondary-text">Seat</div>
                    <div className="font-mono text-base font-bold text-action-blue">
                      {p.seat_number}
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
