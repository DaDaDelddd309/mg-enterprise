/**
 * MG API 客户端 (跟 W4 daemon 整合).
 *
 * 端点:
 *   GET  /v1/mobile/status   -> {online, daemon}
 *   POST /v1/mobile/command  {text} -> {reply, audio_url?, request_id}
 *   POST /v1/mobile/pair     {code} -> {ok, api_key, expires_at_ms}
 *   WS   /v1/mobile/stream            (实时命令 + 语音流)
 */
export interface MGStatus {
  online: boolean;
  daemon: string;
  version?: string;
  uptime_s?: number;
}

export interface MGCommandReply {
  reply: string;
  audio_url?: string;
  request_id: string;
  meta?: Record<string, unknown>;
}

export interface MGStreamEvent {
  type: 'wake' | 'stt_partial' | 'stt_final' | 'reply_partial' | 'reply_final' | 'tts_ready' | 'error';
  data: any;
  ts_ms: number;
}

export type MGStreamHandler = (event: MGStreamEvent) => void;

export class MGClient {
  private baseUrl: string;
  private apiKey: string;
  private timeoutMs: number;

  constructor(baseUrl: string, apiKey: string = '', timeoutMs: number = 30000) {
    this.baseUrl = baseUrl.replace(/\/+$/, '');
    this.apiKey = apiKey;
    this.timeoutMs = timeoutMs;
  }

  setApiKey(key: string): void {
    this.apiKey = key;
  }

  private async fetchJson<T>(path: string, init: RequestInit = {}): Promise<T> {
    const url = `${this.baseUrl}${path}`;
    const headers: Record<string, string> = {
      'Content-Type': 'application/json',
      ...(init.headers as Record<string, string> | undefined),
    };
    if (this.apiKey) {
      headers['Authorization'] = `Bearer ${this.apiKey}`;
    }
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), this.timeoutMs);
    try {
      const r = await fetch(url, {...init, headers, signal: ctrl.signal});
      if (!r.ok) {
        const text = await r.text();
        throw new Error(`MG ${r.status}: ${text.slice(0, 200)}`);
      }
      return (await r.json()) as T;
    } finally {
      clearTimeout(timer);
    }
  }

  async status(): Promise<MGStatus> {
    return this.fetchJson<MGStatus>('/v1/mobile/status');
  }

  async command(text: string): Promise<MGCommandReply> {
    return this.fetchJson<MGCommandReply>('/v1/mobile/command', {
      method: 'POST',
      body: JSON.stringify({text}),
    });
  }

  async pair(code: string): Promise<{ok: boolean; api_key?: string; expires_at_ms?: number; error?: string}> {
    return this.fetchJson('/v1/mobile/pair', {
      method: 'POST',
      body: JSON.stringify({code}),
    });
  }

  /**
   * 打开 WebSocket 流.
   * 发送 {type: "audio", data: base64, ...} 接收 stream events.
   */
  openStream(onEvent: MGStreamHandler): WebSocket {
    const wsUrl = this.baseUrl.replace(/^http/, 'ws') + '/v1/mobile/stream';
    const ws = new WebSocket(wsUrl);
    ws.onmessage = e => {
      try {
        const ev = JSON.parse(e.data) as MGStreamEvent;
        onEvent(ev);
      } catch (err) {
        onEvent({type: 'error', data: {raw: e.data, parse_error: String(err)}, ts_ms: Date.now()});
      }
    };
    ws.onerror = e => {
      onEvent({type: 'error', data: {ws_error: String(e)}, ts_ms: Date.now()});
    };
    return ws;
  }
}

export const mgClient = new MGClient('http://daemon.local:8765');
