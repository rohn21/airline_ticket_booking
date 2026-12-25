import React, { useState } from 'react';
import { Search, Download, CheckCircle2, XCircle, AlertCircle } from 'lucide-react';
import { bookingsApi } from '../lib/api';

export default function ManageBookingPage() {
  const [pnr, setPnr] = useState('');
  const [email, setEmail] = useState('');
  const [booking, setBooking] = useState(null);
  const [loading, setLoading] = useState(false);
  const [statusMsg, setStatusMsg] = useState('');
  const [error, setError] = useState('');

  const handleLookup = async (e) => {
    e.preventDefault();
    setLoading(true);
    setError('');
    setStatusMsg('');
    try {
      const data = await bookingsApi.guestLookup({ pnr: pnr.trim().toUpperCase(), email: email.trim() });
      setBooking(data);
    } catch (err) {
      setBooking(null);
      setError(err.message || 'Booking not found.');
    } finally {
      setLoading(false);
    }
  };

  const handleCheckIn = async () => {
    setError('');
    setStatusMsg('');
    try {
      await bookingsApi.guestCheckIn({ pnr: booking.pnr, email: email.trim() });
      setStatusMsg('Online check-in completed successfully.');
      const refreshed = await bookingsApi.guestLookup({ pnr: booking.pnr, email: email.trim() });
      setBooking(refreshed);
    } catch (err) {
      setError(err.message || 'Check-in failed.');
    }
  };

  const handleCancel = async () => {
    setError('');
    setStatusMsg('');
    try {
      await bookingsApi.guestCancel({ pnr: booking.pnr, email: email.trim() });
      setStatusMsg('Booking cancelled.');
      const refreshed = await bookingsApi.guestLookup({ pnr: booking.pnr, email: email.trim() });
      setBooking(refreshed);
    } catch (err) {
      setError(err.message || 'Cancellation failed.');
    }
  };

  return (
    <div className="max-w-3xl mx-auto px-6 py-12 space-y-6">
      <div className="bg-surface border border-border rounded-2xl p-8 shadow-sm">
        <div className="font-mono text-xs uppercase tracking-wider text-action-blue">
          Guest Self-Service
        </div>
        <h1 className="mt-1 font-headline text-2xl font-bold text-primary-navy">
          Manage Booking &amp; Online Check-in
        </h1>
        <p className="mt-1 text-sm text-secondary-text">
          Enter your 6-character PNR and booking email to check in, download your boarding pass, or
          cancel your reservation.
        </p>

        <form onSubmit={handleLookup} className="mt-6 grid grid-cols-1 sm:grid-cols-12 gap-3">
          <input
            required
            type="text"
            value={pnr}
            onChange={(e) => setPnr(e.target.value.toUpperCase())}
            placeholder="PNR (e.g. AB12CD)"
            className="sm:col-span-4 h-11 px-3.5 rounded-xl border border-border font-mono text-sm uppercase focus:outline-none focus:border-action-blue"
          />
          <input
            required
            type="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="Contact email"
            className="sm:col-span-5 h-11 px-3.5 rounded-xl border border-border text-sm focus:outline-none focus:border-action-blue"
          />
          <button
            type="submit"
            disabled={loading}
            className="sm:col-span-3 h-11 rounded-xl bg-action-blue text-white text-sm font-semibold hover:bg-secondary-30 transition inline-flex items-center justify-center gap-1.5"
          >
            <Search className="w-4 h-4" />
            <span>{loading ? 'Searching...' : 'Find'}</span>
          </button>
        </form>

        {error && (
          <div className="mt-4 rounded-xl bg-error-surface border border-error/25 p-3.5 text-xs text-error flex items-start gap-2">
            <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
            <span>{error}</span>
          </div>
        )}
        {statusMsg && (
          <div className="mt-4 rounded-xl bg-success-surface border border-success/25 p-3.5 text-xs text-success flex items-start gap-2">
            <CheckCircle2 className="w-4 h-4 shrink-0 mt-0.5" />
            <span>{statusMsg}</span>
          </div>
        )}
      </div>

      {booking && (
        <div className="bg-surface border border-border rounded-2xl p-8 shadow-sm space-y-5">
          <div className="flex items-center justify-between border-b border-border pb-4">
            <div>
              <div className="font-mono text-xs text-secondary-text">PNR</div>
              <div className="font-mono text-2xl font-bold text-primary-navy">{booking.pnr}</div>
            </div>
            <span className="px-3 py-1 rounded-full bg-secondary-blue text-action-blue font-mono text-xs uppercase font-semibold">
              {booking.booking_status}
            </span>
          </div>

          <div className="text-sm text-primary-text space-y-1">
            <div>
              <strong>Flight:</strong> {booking.flight?.flight_number} (
              {booking.flight?.route?.origin?.code} → {booking.flight?.route?.destination?.code})
            </div>
            <div>
              <strong>Passengers:</strong> {booking.total_passengers} · <strong>Total:</strong>{' '}
              {booking.currency || 'USD'} {Number(booking.total_amount).toFixed(2)}
            </div>
          </div>

          <div className="flex flex-wrap gap-3 pt-2">
            <button
              type="button"
              onClick={handleCheckIn}
              className="inline-flex items-center gap-1.5 px-4 py-2.5 rounded-xl bg-action-blue text-white text-xs font-semibold hover:bg-secondary-30 transition"
            >
              <CheckCircle2 className="w-4 h-4" />
              <span>Online Check-in</span>
            </button>

            <a
              href={bookingsApi.getGuestTicketUrl({ pnr: booking.pnr, email: email.trim() })}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1.5 px-4 py-2.5 rounded-xl bg-primary-navy text-white text-xs font-semibold hover:bg-primary-20 transition"
            >
              <Download className="w-4 h-4" />
              <span>Download PDF Ticket</span>
            </a>

            {booking.booking_status !== 'cancelled' && (
              <button
                type="button"
                onClick={handleCancel}
                className="inline-flex items-center gap-1.5 px-4 py-2.5 rounded-xl border border-error/30 text-error text-xs font-semibold hover:bg-error-surface transition"
              >
                <XCircle className="w-4 h-4" />
                <span>Cancel Booking</span>
              </button>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
