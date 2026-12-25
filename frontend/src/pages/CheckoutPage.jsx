import React, { useEffect, useState } from 'react';
import { useParams, Link } from 'react-router-dom';
import {
  CreditCard,
  CheckCircle2,
  Download,
  QrCode,
  AlertCircle,
  Printer,
  Copy,
  Check,
} from 'lucide-react';
import { bookingsApi, paymentsApi, ticketsApi } from '../lib/api';

export default function CheckoutPage() {
  const { bookingId } = useParams();
  const [booking, setBooking] = useState(null);
  const [loading, setLoading] = useState(true);
  const [paying, setPaying] = useState(false);
  const [downloadingPdf, setDownloadingPdf] = useState(false);
  const [loadingQr, setLoadingQr] = useState(false);
  const [error, setError] = useState('');
  const [qrUrl, setQrUrl] = useState('');
  const [showQr, setShowQr] = useState(false);
  const [copiedPnr, setCopiedPnr] = useState(false);

  const fetchBooking = async () => {
    try {
      const data = await bookingsApi.getBooking(bookingId);
      setBooking(data);
    } catch (err) {
      setError(err.message || 'Unable to load booking.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchBooking();
  }, [bookingId]);

  useEffect(() => {
    return () => {
      if (qrUrl) URL.revokeObjectURL(qrUrl);
    };
  }, [qrUrl]);

  const handlePayNow = async () => {
    setPaying(true);
    setError('');
    try {
      const order = await paymentsApi.createOrder({ booking_id: bookingId, provider: 'mock' });
      const orderId = order.order_id || order.id;
      await paymentsApi.verifyPayment({
        order_id: orderId,
        transaction_id: `TXN-${Date.now()}`,
        payment_method: 'card',
      });
      await fetchBooking();
    } catch (err) {
      setError(err.message || 'Payment verification failed.');
    } finally {
      setPaying(false);
    }
  };

  const handleDownloadPdf = async () => {
    if (!booking?.pnr) return;
    setDownloadingPdf(true);
    setError('');
    try {
      const blob = await ticketsApi.downloadTicketBlob(booking.pnr);
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `AeroWay_${booking.pnr}.pdf`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (err) {
      setError(err.message || 'Ticket PDF download failed.');
    } finally {
      setDownloadingPdf(false);
    }
  };

  const handleToggleQr = async () => {
    if (!booking?.pnr) return;
    if (showQr) {
      setShowQr(false);
      return;
    }
    if (qrUrl) {
      setShowQr(true);
      return;
    }
    setLoadingQr(true);
    setError('');
    try {
      const blob = await ticketsApi.downloadQrBlob(booking.pnr);
      const nextUrl = URL.createObjectURL(blob);
      setQrUrl(nextUrl);
      setShowQr(true);
    } catch (err) {
      setError(err.message || 'Could not load QR code.');
    } finally {
      setLoadingQr(false);
    }
  };

  const handleDownloadQrPng = () => {
    if (!qrUrl || !booking?.pnr) return;
    const a = document.createElement('a');
    a.href = qrUrl;
    a.download = `AeroWay_QR_${booking.pnr}.png`;
    document.body.appendChild(a);
    a.click();
    a.remove();
  };

  const handleCopyPnr = async () => {
    if (!booking?.pnr) return;
    try {
      await navigator.clipboard.writeText(booking.pnr);
      setCopiedPnr(true);
      setTimeout(() => setCopiedPnr(false), 1800);
    } catch {
      // ignore clipboard errors
    }
  };

  if (loading) {
    return (
      <div className="max-w-3xl mx-auto px-6 py-12">
        <div className="h-64 rounded-2xl bg-surface border border-border animate-pulse" />
      </div>
    );
  }

  if (!booking) {
    return (
      <div className="max-w-3xl mx-auto px-6 py-12">
        <div className="rounded-2xl border border-error/25 bg-error-surface p-6 text-error">
          {error || 'Booking not found.'}
        </div>
      </div>
    );
  }

  const isConfirmed =
    booking.booking_status === 'confirmed' || booking.booking_status === 'ticketed';

  return (
    <div className="max-w-3xl mx-auto px-6 py-12">
      <div className="bg-surface border border-border rounded-2xl p-8 shadow-sm space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-4 pb-5 border-b border-border">
          <div>
            <div className="font-mono text-xs uppercase tracking-wider text-secondary-text">
              PNR Reference
            </div>
            <div className="font-mono text-3xl font-bold text-primary-navy tracking-wider">
              {booking.pnr}
            </div>
          </div>
          <span
            className={`px-3.5 py-1.5 rounded-full text-xs font-mono font-semibold uppercase ${
              isConfirmed
                ? 'bg-success-surface text-success'
                : 'bg-warning-surface text-warning'
            }`}
          >
            {booking.booking_status} · {booking.payment_status}
          </span>
        </div>

        {error && (
          <div className="rounded-xl bg-error-surface border border-error/25 p-3.5 text-xs text-error flex items-start gap-2">
            <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
            <span>{error}</span>
          </div>
        )}

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-sm">
          <div className="rounded-xl bg-surface-subtle border border-border p-4">
            <div className="text-xs font-mono uppercase text-secondary-text">Flight</div>
            <div className="mt-1 font-semibold text-primary-navy">
              {booking.flight?.flight_number} ({booking.flight?.route?.origin?.code} →{' '}
              {booking.flight?.route?.destination?.code})
            </div>
          </div>
          <div className="rounded-xl bg-surface-subtle border border-border p-4">
            <div className="text-xs font-mono uppercase text-secondary-text">Total Amount</div>
            <div className="mt-1 font-mono text-xl font-bold text-primary-navy">
              {booking.currency || 'USD'} {Number(booking.total_amount).toFixed(2)}
            </div>
          </div>
        </div>

        {!isConfirmed ? (
          <div className="pt-2 space-y-3">
            <p className="text-xs text-secondary-text">
              Your seat is currently held. Complete payment using AeroWay Mock Gateway to confirm
              your booking and issue your instant PDF &amp; QR boarding pass.
            </p>
            <button
              type="button"
              disabled={paying}
              onClick={handlePayNow}
              className="w-full h-12 rounded-xl bg-action-blue text-white font-semibold text-sm hover:bg-secondary-30 transition disabled:opacity-60 inline-flex items-center justify-center gap-2"
            >
              <CreditCard className="w-4 h-4" />
              <span>{paying ? 'Processing Payment...' : 'Pay & Confirm Booking'}</span>
            </button>
          </div>
        ) : (
          <div className="rounded-xl bg-success-surface border border-success/20 p-5 space-y-4">
            <div className="flex items-center gap-2 text-success font-semibold text-sm">
              <CheckCircle2 className="w-5 h-5" />
              <span>Booking Confirmed! Your e-ticket is ready.</span>
            </div>
            <div className="flex flex-wrap gap-3">
              <button
                type="button"
                disabled={downloadingPdf}
                onClick={handleDownloadPdf}
                className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-primary-navy text-white text-xs font-semibold hover:bg-primary-20 transition disabled:opacity-60"
              >
                <Download className="w-4 h-4" />
                <span>{downloadingPdf ? 'Generating PDF...' : 'Download PDF E-Ticket'}</span>
              </button>
              <button
                type="button"
                disabled={loadingQr}
                onClick={handleToggleQr}
                className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-surface border border-border text-primary-navy text-xs font-semibold hover:bg-secondary-blue transition disabled:opacity-60"
              >
                <QrCode className="w-4 h-4" />
                <span>
                  {loadingQr
                    ? 'Loading QR...'
                    : showQr
                    ? 'Hide QR Boarding Pass'
                    : 'Show QR Boarding Pass'}
                </span>
              </button>
              <Link
                to="/dashboard"
                className="inline-flex items-center px-4 py-2.5 rounded-xl text-xs font-semibold text-action-blue hover:underline"
              >
                Go to Dashboard →
              </Link>
            </div>

            {showQr && qrUrl && (
              <div className="mt-4 rounded-2xl border border-border bg-white p-5 shadow-sm flex flex-col sm:flex-row items-center gap-6">
                <img
                  src={qrUrl}
                  alt={`Boarding pass QR for ${booking.pnr}`}
                  className="w-40 h-40 rounded-xl border border-border bg-white p-2 shrink-0"
                />
                <div className="flex-1 space-y-3 text-xs text-primary-text w-full">
                  <div className="flex items-center justify-between border-b border-border pb-2">
                    <div>
                      <div className="font-mono text-[10px] uppercase text-secondary-text">
                        Digital Boarding Pass
                      </div>
                      <div className="font-mono text-lg font-bold text-primary-navy">
                        {booking.flight?.flight_number} · {booking.flight?.route?.origin?.code} →{' '}
                        {booking.flight?.route?.destination?.code}
                      </div>
                    </div>
                    <span className="font-mono text-sm font-bold text-action-blue">
                      {booking.pnr}
                    </span>
                  </div>

                  <div className="grid grid-cols-2 gap-2">
                    <div>
                      <span className="text-secondary-text block">Passenger</span>
                      <span className="font-semibold">
                        {booking.passengers?.[0]
                          ? `${booking.passengers[0].first_name} ${booking.passengers[0].last_name}`
                          : booking.contact_email}
                      </span>
                    </div>
                    <div>
                      <span className="text-secondary-text block">Seat / Gate</span>
                      <span className="font-mono font-semibold">
                        {booking.passengers?.[0]?.seat_number || 'Auto'} ·{' '}
                        {booking.flight?.gate || 'TBD'}
                      </span>
                    </div>
                  </div>

                  <div className="flex flex-wrap gap-2 pt-1">
                    <button
                      type="button"
                      onClick={handleDownloadQrPng}
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-action-blue text-white font-semibold hover:bg-secondary-30 transition"
                    >
                      <Download className="w-3.5 h-3.5" />
                      <span>Download QR PNG</span>
                    </button>
                    <button
                      type="button"
                      onClick={() => window.print()}
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-border bg-surface-subtle text-primary-navy font-semibold hover:bg-secondary-blue transition"
                    >
                      <Printer className="w-3.5 h-3.5" />
                      <span>Print Pass</span>
                    </button>
                    <button
                      type="button"
                      onClick={handleCopyPnr}
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-border bg-surface-subtle text-primary-navy font-semibold hover:bg-secondary-blue transition"
                    >
                      {copiedPnr ? (
                        <>
                          <Check className="w-3.5 h-3.5 text-success" />
                          <span>Copied PNR</span>
                        </>
                      ) : (
                        <>
                          <Copy className="w-3.5 h-3.5" />
                          <span>Copy PNR</span>
                        </>
                      )}
                    </button>
                  </div>
                </div>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
