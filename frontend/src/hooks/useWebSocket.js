import { useEffect, useRef, useState } from 'react';
import { createReconnectingSocket } from '../lib/ws';

export function useWebSocket({ path, enabled = true, withAuth = false, onMessage }) {
  const [status, setStatus] = useState('disconnected');
  const onMessageRef = useRef(onMessage);
  const clientRef = useRef(null);

  useEffect(() => {
    onMessageRef.current = onMessage;
  }, [onMessage]);

  useEffect(() => {
    if (!enabled || !path) {
      setStatus('disconnected');
      return undefined;
    }

    const client = createReconnectingSocket({
      path,
      withAuth,
      onStatusChange: setStatus,
      onMessage: (data) => {
        if (onMessageRef.current) onMessageRef.current(data);
      },
    });
    clientRef.current = client;

    return () => {
      client.close();
      clientRef.current = null;
    };
  }, [path, enabled, withAuth]);

  return {
    status,
    sendJson: (payload) => clientRef.current?.sendJson(payload) ?? false,
  };
}
