/**
 * useWebSocket hook for real-time pipeline progress updates.
 * Connects to /ws/progress and provides live status.
 */
import { useState, useEffect, useRef, useCallback } from "react";

export interface WsProgress {
  total: number;
  completed: number;
  failed: number;
  pending: number;
  current_stage: string;
  current_file?: string;
  state?: string;
}

interface UseWebSocketReturn {
  connected: boolean;
  progress: WsProgress | null;
  logs: string[];
  connect: () => void;
  disconnect: () => void;
}

export function useWebSocket(): UseWebSocketReturn {
  const [connected, setConnected] = useState(false);
  const [progress, setProgress] = useState<WsProgress | null>(null);
  const [logs, setLogs] = useState<string[]>([]);
  const wsRef = useRef<WebSocket | null>(null);
  const reconnectTimer = useRef<ReturnType<typeof setTimeout> | null>(null);

  const connect = useCallback(() => {
    if (wsRef.current?.readyState === WebSocket.OPEN) return;

    const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
    const wsUrl = `${protocol}//${window.location.host}/ws/progress`;

    try {
      const ws = new WebSocket(wsUrl);
      wsRef.current = ws;

      ws.onopen = () => {
        setConnected(true);
      };

      ws.onmessage = (event) => {
        try {
          const data = JSON.parse(event.data);
          if (data.type === "progress" || data.total !== undefined) {
            setProgress(data);
          }
          if (data.type === "log" || data.log) {
            setLogs((prev) => {
              const newLogs = [...prev, data.log || data.message || JSON.stringify(data)];
              return newLogs.slice(-200); // keep last 200
            });
          }
        } catch {
          // Plain text log message
          setLogs((prev) => [...prev, event.data].slice(-200));
        }
      };

      ws.onclose = () => {
        setConnected(false);
        // Auto-reconnect after 3 seconds
        reconnectTimer.current = setTimeout(() => connect(), 3000);
      };

      ws.onerror = () => {
        ws.close();
      };
    } catch {
      // WebSocket not available; fall back to polling
    }
  }, []);

  const disconnect = useCallback(() => {
    if (reconnectTimer.current) {
      clearTimeout(reconnectTimer.current);
      reconnectTimer.current = null;
    }
    if (wsRef.current) {
      wsRef.current.close();
      wsRef.current = null;
    }
    setConnected(false);
  }, []);

  useEffect(() => {
    connect();
    return () => disconnect();
  }, [connect, disconnect]);

  return { connected, progress, logs, connect, disconnect };
}
