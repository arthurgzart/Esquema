export interface JarvisSocket {
  send(data: Record<string, unknown>): void;
  onMessage(handler: (msg: Record<string, unknown>) => void): void;
  onConnectionChange(handler: (connected: boolean) => void): void;
  close(): void;
  isConnected(): boolean;
}

export function createSocket(): JarvisSocket {
  let ws: WebSocket | null = null;
  let connected = false;
  let reconnectDelay = 1000;
  const maxDelay = 30000;
  const messageHandlers: ((msg: Record<string, unknown>) => void)[] = [];
  const connectionHandlers: ((c: boolean) => void)[] = [];
  let wasConnected = false;

  function fireConnection(c: boolean) {
    if (c !== connected) {
      connected = c;
      connectionHandlers.forEach(h => h(c));
    }
  }

  function connect() {
    const proto = location.protocol === "https:" ? "wss:" : "ws:";
    const url = `${proto}//${location.host}/ws/voice`;
    ws = new WebSocket(url);

    ws.onopen = () => {
      reconnectDelay = 1000;
      wasConnected = true;
      fireConnection(true);
    };

    ws.onmessage = (e) => {
      try {
        const msg = JSON.parse(e.data);
        messageHandlers.forEach(h => h(msg));
      } catch {}
    };

    ws.onclose = () => {
      fireConnection(false);
      setTimeout(connect, reconnectDelay);
      reconnectDelay = Math.min(reconnectDelay * 2, maxDelay);
    };

    ws.onerror = () => ws?.close();
  }

  connect();

  return {
    send(data) {
      if (ws?.readyState === WebSocket.OPEN) {
        ws.send(JSON.stringify(data));
      }
    },
    onMessage(handler) { messageHandlers.push(handler); },
    onConnectionChange(handler) { connectionHandlers.push(handler); },
    close() { ws?.close(); },
    isConnected() { return connected; },
  };
}
