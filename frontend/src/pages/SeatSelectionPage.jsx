import React, { useEffect, useState } from 'react';
import { useParams, useNavigate, Link } from 'react-router-dom';
import { ArrowLeft, AlertCircle, CheckCircle2, Armchair } from 'lucide-react';
import { flightsApi, bookingsApi } from '../lib/api';
import { useAuth } from '../context/AuthContext';
import { useWebSocket } from '../hooks/useWebSocket';

export default function SeatSelectionPage() {
  const { flightId } = useParams();
  const navigate = useNavigate();
  const { isAuthenticated, user } = useAuth();

  const [flight, setFlight] = useState(null);
  const [seatMap, setSeatMap] = useState(null);
  const [selectedFareRuleId, setSelectedFareRuleId] = useState('');
  const [selectedSeat, setSelectedSeat] = useState('');
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');

  const [passenger, setPassenger] = useState({
    first_name: '',
    last_name: '',
    email: '',
    phone_number: '+919876543210',
    date_of_birth: '1995-05-15',
    gender: 'male',
    passenger_type: 'adult',
    nationality: 'India',
    passport_number: 'P1234567',
    passport_expiry: '2030-12-31',
  });

  useEffect(() => {
    if (user) {
      setPassenger((prev) => ({
        ...prev,
        first_name: prev.first_name || user.first_name || '',
        last_name: prev.last_name || user.last_name || '',
        email: prev.email || user.email || '',
      }));
    }
  }, [user]);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError('');
    Promise.all([flightsApi.getFlight(flightId), flightsApi.getSeatMap(flightId)])
      .then(([flightData, mapData]) => {
        if (!active) return;
        setFlight(flightData);
        setSeatMap(mapData);
        if (flightData?.fare_rules?.length > 0) {
          setSelectedFareRuleId(flightData.fare_rules[0].id);
        }
      })
      .catch((err) => {
        if (active) setError(err.message || 'Failed to load flight details.');
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [flightId]);

  const { status: wsStatus } = useWebSocket({
    path: flightId ? `/ws/flights/${flightId}/` : '',
    enabled: Boolean(flightId),
    onMessage: (data) => {
      if (!data?.flight_id || String(data.flight_id) !== String(flightId)) return;

      if (data.type === 'flight_update') {
        setFlight((prev) =>
          prev
            ? {
                ...prev,
                status: data.status ?? prev.status,
                gate: data.gate ?? prev.gate,
                terminal: data.terminal ?? prev.terminal,
                seats_available:
                  typeof data.seats_available === 'number'
                    ? data.seats_available
                    : prev.seats_available,
              }
            : prev
        );
      }

      if (data.type === 'seat_map_update') {
        flightsApi
          .getSeatMap(flightId)
          .then((mapData) => {
            setSeatMap(mapData);
            if (selectedSeat && Array.isArray(data.seats_changed) && data.seats_changed.includes(selectedSeat)) {
              const rows = mapData?.seat_map || [];
              const target = rows.flatMap((r) => r.seats || []).find((s) => s.seat_number === selectedSeat);
              if (target && !target.is_available) {
                setSelectedSeat('');
                setError(`Seat ${selectedSeat} was just taken by another passenger. Please choose another seat.`);
              }
            }
          })
          .catch(() => {});
      }
    },
  });

  const handleBook = async (e) => {
    e.preventDefault();
    if (!isAuthenticated) {
      navigate(`/login?next=/flights/${flightId}/seats`);
      return;
    }
    if (!selectedFareRuleId) {
      setError('Please select a fare class.');
      return;
    }
    setSubmitting(true);
    setError('');
    try {
      const booking = await bookingsApi.createBooking({
        flight_id: flightId,
        fare_rule_id: selectedFareRuleId,
        contact_email: passenger.email,
        contact_phone: passenger.phone_number,
        passengers: [
          {
            ...passenger,
            ...(selectedSeat ? { seat_number: selectedSeat } : {}),
          },
        ],
      });
      navigate(`/checkout/${booking.id}`);
    } catch (err) {
      setError(err.message || 'Could not create booking.');
    } finally {
      setSubmitting(false);
    }
  };

  if (loading) {
    return (
      <div className="max-w-[1280px] mx-auto px-6 py-12">
        <div className="h-64 rounded-2xl bg-surface border border-border animate-pulse" />
      </div>
    );
  }

  if (!flight) {
    return (
      <div className="max-w-[1280px] mx-auto px-6 py-12">
        <div className="rounded-2xl border border-error/25 bg-error-surface p-6 text-error">
          {error || 'Flight not found.'}
        </div>
      </div>
    );
  }

  const rows = seatMap?.seat_map || seatMap?.rows || [];
  const summary = seatMap?.summary || null;
  const selectedFare = flight.fare_rules?.find((r) => r.id === selectedFareRuleId);

  return (
    <div className="max-w-[1280px] mx-auto px-6 py-10">
      <Link
        to="/flights"
        className="inline-flex items-center gap-1.5 text-sm font-medium text-action-blue hover:underline mb-6"
      >
        <ArrowLeft className="w-4 h-4" />
        Back to Flights
      </Link>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-8 items-start">
        {/* Left 7 cols: Interactive Aircraft Seat Map */}
        <div className="lg:col-span-7 bg-surface border border-border rounded-2xl p-6 shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-4 pb-5 border-b border-border">
            <div>
              <div className="flex flex-wrap items-center gap-2 font-mono text-xs uppercase tracking-wider text-secondary-text">
                <span>
                  {flight.flight_number} · {flight.aircraft?.model || 'Cabin Layout'}
                  {summary ? ` · ${summary.available_seats}/${summary.total_seats} available` : ''}
                </span>
                <span
                  className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] ${
                    wsStatus === 'connected'
                      ? 'bg-success-surface text-success'
                      : 'bg-surface-subtle text-secondary-text border border-border'
                  }`}
                >
                  <span
                    className={`w-1.5 h-1.5 rounded-full ${
                      wsStatus === 'connected' ? 'bg-success animate-pulse' : 'bg-slate-400'
                    }`}
                  />
                  {wsStatus === 'connected' ? 'Live Sync' : 'Syncing'}
                </span>
              </div>
              <h1 className="font-headline text-2xl font-bold text-primary-navy">
                {flight.route?.origin?.code} → {flight.route?.destination?.code} Seat Map
              </h1>
            </div>
            <div className="flex items-center gap-4 text-xs">
              <span className="inline-flex items-center gap-1.5">
                <span className="w-3.5 h-3.5 rounded bg-secondary-blue border border-action-blue/40" />
                Available
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="w-3.5 h-3.5 rounded bg-action-blue" />
                Selected
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="w-3.5 h-3.5 rounded bg-slate-200 border border-slate-300" />
                Occupied
              </span>
            </div>
          </div>

          {/* Column header labels */}
          {rows.length > 0 && (
            <div className="mt-4 flex items-center justify-center gap-2 text-[11px] font-mono text-secondary-text">
              <span className="w-7 mr-1" />
              {['A', 'B', 'C'].map((col) => (
                <span key={col} className="w-10 text-center font-semibold">
                  {col}
                </span>
              ))}
              <span className="w-6 text-center text-[10px]">AISLE</span>
              {['D', 'E', 'F'].map((col) => (
                <span key={col} className="w-10 text-center font-semibold">
                  {col}
                </span>
              ))}
            </div>
          )}

          <div className="mt-3 max-h-[520px] overflow-y-auto pr-2 space-y-2">
            {rows.length === 0 ? (
              <p className="text-sm text-secondary-text py-8 text-center">
                Seat map rows unavailable; you can still continue with automatic seat assignment.
              </p>
            ) : (
              rows.map((row, rowIdx) => {
                const prevCabin = rowIdx > 0 ? rows[rowIdx - 1].cabin_class : null;
                const showCabinHeader = row.cabin_class && row.cabin_class !== prevCabin;

                return (
                  <React.Fragment key={row.row}>
                    {showCabinHeader && (
                      <div className="pt-3 pb-1 flex items-center gap-3">
                        <div className="h-px flex-1 bg-border" />
                        <span className="font-mono text-[10px] uppercase tracking-[0.2em] text-action-blue font-semibold">
                          {row.cabin_class} Cabin
                        </span>
                        <div className="h-px flex-1 bg-border" />
                      </div>
                    )}
                    <div className="flex items-center justify-center gap-2">
                      <span className="w-7 text-right font-mono text-xs text-secondary-text mr-1">
                        {row.row}
                      </span>
                      {(row.seats || []).map((seat, idx) => {
                        const isOccupied =
                          seat.is_available === false ||
                          (seat.status !== undefined && seat.status !== 'available');
                        const isSelected = selectedSeat === seat.seat_number;
                        const isBusiness = seat.cabin_class === 'Business';
                        const addAisle = idx === 3;

                        return (
                          <React.Fragment key={seat.seat_number}>
                            {addAisle && <span className="w-6" />}
                            <button
                              type="button"
                              disabled={isOccupied}
                              onClick={() =>
                                setSelectedSeat(isSelected ? '' : seat.seat_number)
                              }
                              title={`${seat.seat_number} · ${seat.cabin_class || 'Cabin'} · ${seat.seat_type || 'seat'} (${isOccupied ? 'Occupied' : 'Available'})`}
                              className={`w-10 h-10 rounded-lg font-mono text-xs font-semibold border transition flex items-center justify-center ${
                                isOccupied
                                  ? 'bg-slate-100 border-slate-200 text-slate-400 cursor-not-allowed'
                                  : isSelected
                                  ? 'bg-action-blue border-action-blue text-white shadow-md scale-105'
                                  : isBusiness
                                  ? 'bg-sky-50 border-sky-400/50 text-primary-navy hover:bg-sky-100 hover:border-action-blue'
                                  : 'bg-secondary-blue/60 border-action-blue/25 text-primary-navy hover:bg-secondary-blue hover:border-action-blue'
                              }`}
                            >
                              {seat.seat_number}
                            </button>
                          </React.Fragment>
                        );
                      })}
                    </div>
                  </React.Fragment>
                );
              })
            )}
          </div>
        </div>

        {/* Right 5 cols: Fare Selection & Passenger Form */}
        <div className="lg:col-span-5 bg-surface border border-border rounded-2xl p-6 shadow-sm">
          <h2 className="font-headline text-xl font-bold text-primary-navy">
            Passenger &amp; Fare Details
          </h2>

          {!isAuthenticated && (
            <div className="mt-4 rounded-xl bg-warning-surface border border-warning/25 p-3.5 text-xs text-warning">
              You will be redirected to Sign In before holding your seat.
            </div>
          )}

          {error && (
            <div className="mt-4 rounded-xl bg-error-surface border border-error/25 p-3.5 text-xs text-error flex items-start gap-2">
              <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
              <span>{error}</span>
            </div>
          )}

          <form onSubmit={handleBook} className="mt-5 space-y-4">
            {/* Fare class selection */}
            <div>
              <label className="block text-xs font-mono uppercase tracking-wider text-secondary-text mb-2">
                Select Fare Class
              </label>
              <div className="grid grid-cols-1 gap-2">
                {(flight.fare_rules || []).map((rule) => (
                  <button
                    key={rule.id}
                    type="button"
                    onClick={() => setSelectedFareRuleId(rule.id)}
                    className={`text-left rounded-xl border p-3.5 flex items-center justify-between transition ${
                      selectedFareRuleId === rule.id
                        ? 'border-action-blue bg-secondary-blue/50'
                        : 'border-border hover:border-slate-300'
                    }`}
                  >
                    <div>
                      <div className="font-semibold text-sm text-primary-navy">
                        {rule.fare_class?.name || 'Standard Fare'}
                      </div>
                      <div className="text-xs text-secondary-text">
                        {rule.seat_count} seats available
                      </div>
                    </div>
                    <div className="font-mono text-lg font-bold text-primary-navy">
                      ${Number(rule.price).toFixed(2)}
                    </div>
                  </button>
                ))}
              </div>
            </div>

            {/* Selected seat pill */}
            <div className="rounded-xl bg-surface-subtle border border-border px-4 py-3 flex items-center justify-between text-sm">
              <span className="inline-flex items-center gap-2 text-secondary-text">
                <Armchair className="w-4 h-4 text-action-blue" />
                Selected Seat
              </span>
              <span className="font-mono font-bold text-primary-navy">
                {selectedSeat || 'Auto-assign at check-in'}
              </span>
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-medium text-secondary-text mb-1">
                  First Name
                </label>
                <input
                  required
                  type="text"
                  value={passenger.first_name}
                  onChange={(e) => setPassenger({ ...passenger, first_name: e.target.value })}
                  className="w-full h-10 px-3 rounded-lg border border-border text-sm focus:outline-none focus:border-action-blue"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-secondary-text mb-1">
                  Last Name
                </label>
                <input
                  required
                  type="text"
                  value={passenger.last_name}
                  onChange={(e) => setPassenger({ ...passenger, last_name: e.target.value })}
                  className="w-full h-10 px-3 rounded-lg border border-border text-sm focus:outline-none focus:border-action-blue"
                />
              </div>
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-medium text-secondary-text mb-1">
                  Email
                </label>
                <input
                  required
                  type="email"
                  value={passenger.email}
                  onChange={(e) => setPassenger({ ...passenger, email: e.target.value })}
                  className="w-full h-10 px-3 rounded-lg border border-border text-sm focus:outline-none focus:border-action-blue"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-secondary-text mb-1">
                  Phone
                </label>
                <input
                  required
                  type="text"
                  value={passenger.phone_number}
                  onChange={(e) => setPassenger({ ...passenger, phone_number: e.target.value })}
                  className="w-full h-10 px-3 rounded-lg border border-border text-sm focus:outline-none focus:border-action-blue"
                />
              </div>
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-medium text-secondary-text mb-1">
                  Date of Birth
                </label>
                <input
                  required
                  type="date"
                  value={passenger.date_of_birth}
                  onChange={(e) => setPassenger({ ...passenger, date_of_birth: e.target.value })}
                  className="w-full h-10 px-3 rounded-lg border border-border text-sm focus:outline-none focus:border-action-blue"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-secondary-text mb-1">
                  Passport Number
                </label>
                <input
                  required
                  type="text"
                  value={passenger.passport_number}
                  onChange={(e) => setPassenger({ ...passenger, passport_number: e.target.value })}
                  className="w-full h-10 px-3 rounded-lg border border-border text-sm font-mono focus:outline-none focus:border-action-blue"
                />
              </div>
            </div>

            <div className="pt-3 border-t border-border flex items-center justify-between">
              <span className="text-sm text-secondary-text">Total Payable</span>
              <span className="font-mono text-2xl font-bold text-primary-navy">
                {selectedFare ? `$${Number(selectedFare.price).toFixed(2)}` : '—'}
              </span>
            </div>

            <button
              type="submit"
              disabled={submitting}
              className="w-full h-12 rounded-xl bg-action-blue text-white font-semibold text-sm hover:bg-secondary-30 transition disabled:opacity-60 inline-flex items-center justify-center gap-2"
            >
              <CheckCircle2 className="w-4 h-4" />
              <span>{submitting ? 'Holding Seat...' : 'Hold Seat & Continue to Payment'}</span>
            </button>
          </form>
        </div>
      </div>
    </div>
  );
}
