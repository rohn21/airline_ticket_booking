import { tokenStorage } from './api';

export function buildWsUrl(path, withAuth = false) {
  const cleanPath = path.startsWith('/') ? path : `/${path}`;
  const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
  // Use current origin host so Vite dev proxy (/ws -> 127.0.0.1:8000) works on both localhost and LAN IP
  const base =
    import.meta.env.PROD && import.meta.env.VITE_WS_BASE_URL
      ? import.meta.env.VITE_WS_BASE_URL.replace(/\/$/, '')
      : `${proto}//${window.location.host}`;

  let url = `${base}${cleanPath}`;
  if (withAuth) {
    const token = tokenStorage.getAccess();
    if (token) {
      const sep = url.includes('?') ? '&' : '?';
      url = `${url}${sep}token=${encodeURIComponent(token)}`;
    }
  }
  return url;
}

export function createReconnectingSocket({
  path,
  withAuth = false,
  onMessage,
  onStatusChange,
  onOpen,
}) {
  let ws = null;
  let closedByUser = false;
  let reconnectAttempt = 0;
  let reconnectTimer = null;
  let pingTimer = null;

  const setStatus = (next) => {
    if (onStatusChange) onStatusChange(next);
  };

  const clearTimers = () => {
    if (reconnectTimer) {
      clearTimeout(reconnectTimer);
      reconnectTimer = null;
    }
    if (pingTimer) {
      clearInterval(pingTimer);
      pingTimer = null;
    }
  };

  const connect = () => {
    if (closedByUser) return;
    if (withAuth && !tokenStorage.getAccess()) {
      setStatus('disconnected');
      return;
    }

    setStatus('connecting');
    try {
      ws = new WebSocket(buildWsUrl(path, withAuth));
    } catch {
      setStatus('disconnected');
      scheduleReconnect();
      return;
    }

    ws.onopen = () => {
      reconnectAttempt = 0;
      setStatus('connected');
      if (onOpen) onOpen();
      pingTimer = setInterval(() => {
        if (ws && ws.readyState === WebSocket.OPEN) {
          ws.send(JSON.stringify({ action: 'ping' }));
        }
      }, 30000);
    };

    ws.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data);
        if (data?.type === 'pong') return;
        if (onMessage) onMessage(data);
      } catch {
        // Ignore malformed frames
      }
    };

    ws.onerror = () => {
      setStatus('disconnected');
    };

    ws.onclose = (event) => {
      clearTimers();
      setStatus('disconnected');
      // Do not loop forever on explicit auth rejection (4001)
      if (!closedByUser && event.code !== 4001) {
        scheduleReconnect();
      }
    };
  };

  const scheduleReconnect = () => {
    if (closedByUser) return;
    const delay = Math.min(15000, 1500 * Math.pow(2, reconnectAttempt));
    reconnectAttempt += 1;
    reconnectTimer = setTimeout(connect, delay);
  };

  connect();

  return {
    sendJson: (payload) => {
      if (ws && ws.readyState === WebSocket.OPEN) {
        ws.send(JSON.stringify(payload));
        return true;
      }
      return false;
    },
    close: () => {
      closedByUser = true;
      clearTimers();
      if (ws) {
        ws.close();
        ws = null;
      }
    },
  };
}
