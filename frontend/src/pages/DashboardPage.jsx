import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Bell,
  Download,
  Ticket,
  AlertCircle,
  QrCode,
  Printer,
  Copy,
  Check,
} from 'lucide-react';
import { bookingsApi, notificationsApi, ticketsApi, unwrapList } from '../lib/api';
import { useAuth } from '../context/AuthContext';
import { useWebSocket } from '../hooks/useWebSocket';

export default function DashboardPage() {
  const { isAuthenticated, user, loading: authLoading } = useAuth();
  const [bookings, setBookings] = useState([]);
  const [notifications, setNotifications] = useState([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [downloadingPdfPnr, setDownloadingPdfPnr] = useState('');
  const [loadingQrPnr, setLoadingQrPnr] = useState('');
  const [openQrPnr, setOpenQrPnr] = useState('');
  const [qrUrls, setQrUrls] = useState({});
  const [copiedPnr, setCopiedPnr] = useState('');

  const loadData = async () => {
    setLoading(true);
    setError('');
    try {
      const [bRes, nRes] = await Promise.all([
        bookingsApi.listBookings(),
        notificationsApi.list(),
      ]);
      const nList = unwrapList(nRes);
      setBookings(unwrapList(bRes));
      setNotifications(nList);
      setUnreadCount(nList.filter((n) => !n.read_at).length);
    } catch (err) {
      setError(err.message || 'Could not load dashboard data.');
    } finally {
      setLoading(false);
    }
  };

  const { status: wsStatus } = useWebSocket({
    path: '/ws/notifications/',
    enabled: !authLoading && isAuthenticated,
    withAuth: true,
    onMessage: (data) => {
      if (!data?.type) return;

      if (data.type === 'connection_established' || data.type === 'unread_count') {
        if (typeof data.unread_count === 'number') setUnreadCount(data.unread_count);
        return;
      }

      if (data.type === 'notification' && data.notification) {
        setNotifications((prev) => {
          if (prev.some((item) => item.id === data.notification.id)) return prev;
          return [{ ...data.notification, read_at: null }, ...prev];
        });
        if (typeof data.unread_count === 'number') {
          setUnreadCount(data.unread_count);
        } else {
          setUnreadCount((c) => c + 1);
        }
        return;
      }

      if (data.type === 'booking_event' && data.booking_id) {
        setBookings((prev) => {
          const exists = prev.some((b) => String(b.id) === String(data.booking_id));
          if (!exists) {
            bookingsApi.listBookings().then((r) => setBookings(unwrapList(r))).catch(() => {});
            return prev;
          }
          return prev.map((b) =>
            String(b.id) === String(data.booking_id)
              ? {
                  ...b,
                  booking_status: data.booking_status || b.booking_status,
                  payment_status: data.payment_status || b.payment_status,
                }
              : b
          );
        });
        return;
      }

      if (data.type === 'payment_event' && data.booking_id) {
        setBookings((prev) =>
          prev.map((b) =>
            String(b.id) === String(data.booking_id)
              ? { ...b, payment_status: data.status || b.payment_status }
              : b
          )
        );
        return;
      }

      if (data.type === 'notification_read' && data.notification_id) {
        setNotifications((prev) =>
          prev.map((n) =>
            String(n.id) === String(data.notification_id)
              ? { ...n, read_at: n.read_at || new Date().toISOString(), status: 'read' }
              : n
          )
        );
        if (typeof data.unread_count === 'number') setUnreadCount(data.unread_count);
        return;
      }

      if (data.type === 'all_notifications_read') {
        setNotifications((prev) =>
          prev.map((n) => ({ ...n, read_at: n.read_at || new Date().toISOString(), status: 'read' }))
        );
        setUnreadCount(0);
      }
    },
  });

  useEffect(() => {
    if (!authLoading && isAuthenticated) {
      loadData();
    } else if (!authLoading) {
      setLoading(false);
    }
  }, [authLoading, isAuthenticated]);

  useEffect(() => {
    return () => {
      Object.values(qrUrls).forEach((url) => URL.revokeObjectURL(url));
    };
  }, [qrUrls]);

  const handleDownloadPdf = async (pnr) => {
    setDownloadingPdfPnr(pnr);
    setError('');
    try {
      const blob = await ticketsApi.downloadTicketBlob(pnr);
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `AeroWay_${pnr}.pdf`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (err) {
      setError(err.message || 'Ticket download failed.');
    } finally {
      setDownloadingPdfPnr('');
    }
  };

  const handleToggleQr = async (pnr) => {
    if (openQrPnr === pnr) {
      setOpenQrPnr('');
      return;
    }
    if (qrUrls[pnr]) {
      setOpenQrPnr(pnr);
      return;
    }
    setLoadingQrPnr(pnr);
    setError('');
    try {
      const blob = await ticketsApi.downloadQrBlob(pnr);
      const url = URL.createObjectURL(blob);
      setQrUrls((prev) => ({ ...prev, [pnr]: url }));
      setOpenQrPnr(pnr);
    } catch (err) {
      setError(err.message || 'Could not load QR boarding pass.');
    } finally {
      setLoadingQrPnr('');
    }
  };

  const handleDownloadQrPng = (pnr) => {
    const url = qrUrls[pnr];
    if (!url) return;
    const a = document.createElement('a');
    a.href = url;
    a.download = `AeroWay_QR_${pnr}.png`;
    document.body.appendChild(a);
    a.click();
    a.remove();
  };

  const handleCopyPnr = async (pnr) => {
    try {
      await navigator.clipboard.writeText(pnr);
      setCopiedPnr(pnr);
      setTimeout(() => setCopiedPnr(''), 1800);
    } catch {
      // ignore
    }
  };

  const handleMarkAllRead = async () => {
    try {
      await notificationsApi.markAllRead();
      await loadData();
    } catch {
      // ignore
    }
  };

  const handleMarkOneRead = async (notification) => {
    if (!notification?.id || notification.read_at || notification.status === 'read') return;
    try {
      await notificationsApi.markRead(notification.id);
      setNotifications((prev) =>
        prev.map((n) =>
          n.id === notification.id
            ? { ...n, read_at: new Date().toISOString(), status: 'read' }
            : n
        )
      );
      setUnreadCount((c) => Math.max(0, c - 1));
    } catch {
      // ignore
    }
  };

  if (!authLoading && !isAuthenticated) {
    return (
      <div className="max-w-xl mx-auto px-6 py-16 text-center">
        <h1 className="font-headline text-2xl font-bold text-primary-navy">
          Sign in to view your bookings
        </h1>
        <p className="mt-2 text-sm text-secondary-text">
          Access your PNRs, download PDF/QR boarding passes, and receive live flight alerts.
        </p>
        <Link
          to="/login"
          className="mt-6 inline-flex items-center px-6 py-3 rounded-xl bg-action-blue text-white text-sm font-semibold hover:bg-secondary-30 transition"
        >
          Sign In
        </Link>
      </div>
    );
  }

  return (
    <div className="max-w-[1280px] mx-auto px-6 py-10 space-y-8">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="font-mono text-xs uppercase tracking-wider text-action-blue">
            Customer Dashboard
          </div>
          <h1 className="font-headline text-3xl font-bold text-primary-navy">
            Welcome back{user?.first_name ? `, ${user.first_name}` : ''}
          </h1>
        </div>
        <Link
          to="/flights"
          className="px-5 py-2.5 rounded-xl bg-action-blue text-white text-sm font-semibold hover:bg-secondary-30 transition"
        >
          Book New Flight
        </Link>
      </div>

      {error && (
        <div className="rounded-xl bg-error-surface border border-error/25 p-4 text-xs text-error flex items-center gap-2">
          <AlertCircle className="w-4 h-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-8">
        {/* Bookings list */}
        <div className="lg:col-span-8 space-y-4">
          <h2 className="font-headline text-xl font-bold text-primary-navy flex items-center gap-2">
            <Ticket className="w-5 h-5 text-action-blue" />
            My Bookings ({bookings.length})
          </h2>

          {loading ? (
            <div className="h-40 rounded-2xl bg-surface border border-border animate-pulse" />
          ) : bookings.length === 0 ? (
            <div className="rounded-2xl border border-border bg-surface p-8 text-center text-sm text-secondary-text">
              You have no bookings yet. Search flights to create your first reservation.
            </div>
          ) : (
            bookings.map((b) => {
              const isConfirmed =
                b.booking_status === 'confirmed' || b.booking_status === 'ticketed';
              const isQrOpen = openQrPnr === b.pnr && Boolean(qrUrls[b.pnr]);

              return (
                <div
                  key={b.id}
                  className="rounded-2xl border border-border bg-surface p-5 shadow-sm space-y-4"
                >
                  <div className="flex flex-wrap items-center justify-between gap-4">
                    <div>
                      <div className="flex items-center gap-2.5">
                        <span className="font-mono text-lg font-bold text-primary-navy">
                          {b.pnr}
                        </span>
                        <span className="px-2.5 py-0.5 rounded-full text-[11px] font-mono uppercase bg-secondary-blue text-action-blue font-semibold">
                          {b.booking_status}
                        </span>
                      </div>
                      <div className="mt-1 text-sm text-primary-text">
                        {b.flight?.flight_number} · {b.flight?.route?.origin?.code} →{' '}
                        {b.flight?.route?.destination?.code}
                      </div>
                      <div className="text-xs text-secondary-text">
                        {b.total_passengers} passenger(s) · {b.currency || 'USD'}{' '}
                        {Number(b.total_amount).toFixed(2)}
                      </div>
                    </div>

                    <div className="flex flex-wrap items-center gap-2">
                      {b.booking_status === 'held' && (
                        <Link
                          to={`/checkout/${b.id}`}
                          className="px-3.5 py-2 rounded-lg bg-action-blue text-white text-xs font-semibold hover:bg-secondary-30 transition"
                        >
                          Complete Payment
                        </Link>
                      )}
                      {isConfirmed && (
                        <>
                          <button
                            type="button"
                            disabled={loadingQrPnr === b.pnr}
                            onClick={() => handleToggleQr(b.pnr)}
                            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-border bg-surface-subtle text-primary-navy text-xs font-semibold hover:bg-secondary-blue transition disabled:opacity-60"
                          >
                            <QrCode className="w-3.5 h-3.5 text-action-blue" />
                            <span>
                              {loadingQrPnr === b.pnr
                                ? 'Loading QR...'
                                : isQrOpen
                                ? 'Hide QR Pass'
                                : 'QR Boarding Pass'}
                            </span>
                          </button>
                          <button
                            type="button"
                            disabled={downloadingPdfPnr === b.pnr}
                            onClick={() => handleDownloadPdf(b.pnr)}
                            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-primary-navy text-white text-xs font-semibold hover:bg-primary-20 transition disabled:opacity-60"
                          >
                            <Download className="w-3.5 h-3.5" />
                            <span>
                              {downloadingPdfPnr === b.pnr ? 'Downloading...' : 'PDF Ticket'}
                            </span>
                          </button>
                        </>
                      )}
                    </div>
                  </div>

                  {isQrOpen && (
                    <div className="pt-4 border-t border-border flex flex-col sm:flex-row items-center gap-5">
                      <img
                        src={qrUrls[b.pnr]}
                        alt={`Boarding pass QR for ${b.pnr}`}
                        className="w-36 h-36 rounded-xl border border-border bg-white p-2 shrink-0"
                      />
                      <div className="flex-1 space-y-2.5 text-xs text-primary-text w-full">
                        <div className="flex items-center justify-between">
                          <span className="font-mono text-[10px] uppercase tracking-wider text-secondary-text">
                            Digital Boarding Pass
                          </span>
                          <span className="font-mono font-bold text-action-blue">{b.pnr}</span>
                        </div>
                        <div className="grid grid-cols-2 gap-2">
                          <div>
                            <span className="text-secondary-text block">Passenger</span>
                            <span className="font-semibold">
                              {b.passengers?.[0]
                                ? `${b.passengers[0].first_name} ${b.passengers[0].last_name}`
                                : b.contact_email}
                            </span>
                          </div>
                          <div>
                            <span className="text-secondary-text block">Seat / Gate</span>
                            <span className="font-mono font-semibold">
                              {b.passengers?.[0]?.seat_number || 'Auto'} ·{' '}
                              {b.flight?.gate || 'TBD'}
                            </span>
                          </div>
                        </div>
                        <div className="flex flex-wrap gap-2 pt-1">
                          <Link
                            to={`/boarding-pass/${b.pnr}`}
                            target="_blank"
                            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-action-blue/30 bg-secondary-blue text-action-blue font-semibold hover:bg-action-blue hover:text-white transition"
                          >
                            <span>Open Live Pass →</span>
                          </Link>
                          <button
                            type="button"
                            onClick={() => handleDownloadQrPng(b.pnr)}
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
                            <span>Print</span>
                          </button>
                          <button
                            type="button"
                            onClick={() => handleCopyPnr(b.pnr)}
                            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-border bg-surface-subtle text-primary-navy font-semibold hover:bg-secondary-blue transition"
                          >
                            {copiedPnr === b.pnr ? (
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
              );
            })
          )}
        </div>

        {/* Notifications panel */}
        <div className="lg:col-span-4 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="font-headline text-xl font-bold text-primary-navy flex items-center gap-2">
              <Bell className="w-5 h-5 text-action-blue" />
              <span>Notifications</span>
              {unreadCount > 0 && (
                <span className="px-2 py-0.5 rounded-full bg-action-blue text-white font-mono text-[11px]">
                  {unreadCount}
                </span>
              )}
              <span
                title={`WebSocket: ${wsStatus}`}
                className={`ml-1 inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-mono uppercase ${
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
                {wsStatus === 'connected' ? 'Live' : 'Sync'}
              </span>
            </h2>
            {notifications.length > 0 && (
              <button
                type="button"
                onClick={handleMarkAllRead}
                className="text-xs font-semibold text-action-blue hover:underline"
              >
                Mark all read
              </button>
            )}
          </div>

          <div className="rounded-2xl border border-border bg-surface divide-y divide-border overflow-hidden">
            {notifications.length === 0 ? (
              <div className="p-6 text-xs text-secondary-text text-center">
                No notifications yet.
              </div>
            ) : (
              notifications.slice(0, 8).map((n) => {
                const isUnread = !n.read_at && n.status !== 'read';
                return (
                  <button
                    key={n.id}
                    type="button"
                    onClick={() => handleMarkOneRead(n)}
                    className={`w-full text-left p-4 space-y-1 transition ${
                      isUnread ? 'bg-secondary-blue/25 hover:bg-secondary-blue/40' : 'hover:bg-surface-subtle'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-semibold text-primary-navy">
                        {n.subject || n.event_type || 'Flight Update'}
                      </span>
                      {isUnread && <span className="w-2 h-2 rounded-full bg-action-blue shrink-0" />}
                    </div>
                    <p className="text-xs text-secondary-text line-clamp-2">{n.message || n.body}</p>
                  </button>
                );
              })
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
