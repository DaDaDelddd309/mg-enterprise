// MG TypeScript SDK
// 跟 Python SDK (mg_sdk.py) 1:1 对应
// 用法:
//   import { MGClient, connect } from 'mg-sdk';
//   const client = new MGClient({ baseUrl: 'http://localhost:7890', token: 'xxx' });
//   const result = await client.operators.run('shell', { command: ['ls'] });
//   console.log(result.stdout);

// ============================================================
// Types
// ============================================================

export interface MGClientOptions {
  baseUrl?: string;
  token?: string;
  timeout?: number;
  maxRetries?: number;
  retryDelay?: number;
}

export interface ServerInfo {
  name: string;
  version: string;
  operators: string[];
  protocol: string;
  stats?: Record<string, number>;
}

export interface OperatorInfo {
  name: string;
  description: string;
  version: string;
}

export interface OperatorResult {
  success: boolean;
  data?: any;
  error?: string | null;
  duration_ms: number;
  operator: string;
}

export interface WorkflowResult {
  success: boolean;
  plan_id?: string;
  data?: any;
  error?: string | null;
  duration_ms?: number;
  steps?: any[];
}

export interface SkillResult {
  success: boolean;
  data?: any;
  error?: string | null;
  duration_ms?: number;
}

export interface FeedbackStats {
  by_operator: Array<{
    operator: string;
    total: number;
    thumbs_up: number;
    thumbs_down: number;
    avg_rating: number;
    avg_duration_ms: number;
  }>;
}

export interface PairCode {
  code: string;
  expires_at: string;
  ttl_minutes: number;
}

export interface Device {
  id: string;
  name: string;
  token: string;
  created_at: string;
  last_seen?: string;
  ip?: string;
}

// ============================================================
// Errors
// ============================================================

export class MGError extends Error {
  statusCode?: number;
  response?: Response;
  constructor(message: string, statusCode?: number, response?: Response) {
    super(message);
    this.name = 'MGError';
    this.statusCode = statusCode;
    this.response = response;
  }
}

export class MGAuthError extends MGError {
  constructor(message: string, statusCode?: number, response?: Response) {
    super(message, statusCode, response);
    this.name = 'MGAuthError';
  }
}

export class MGNotFoundError extends MGError {
  constructor(message: string, statusCode?: number, response?: Response) {
    super(message, statusCode, response);
    this.name = 'MGNotFoundError';
  }
}

export class MGRateLimitError extends MGError {
  constructor(message: string, statusCode?: number, response?: Response) {
    super(message, statusCode, response);
    this.name = 'MGRateLimitError';
  }
}

export class MGServerError extends MGError {
  constructor(message: string, statusCode?: number, response?: Response) {
    super(message, statusCode, response);
    this.name = 'MGServerError';
  }
}

// ============================================================
// Operators API
// ============================================================

export class OperatorsAPI {
  constructor(private client: MGClient) {}

  async list(): Promise<OperatorInfo[]> {
    const r = await this.client.request<{ tools: OperatorInfo[]; count: number }>('GET', '/v1/operators');
    return r.tools;
  }

  async get(name: string): Promise<OperatorInfo> {
    const all = await this.list();
    const op = all.find((o) => o.name === name);
    if (!op) throw new MGNotFoundError(`Operator not found: ${name}`);
    return op;
  }

  async run(name: string, args: Record<string, any> = {}): Promise<OperatorResult> {
    const r = await this.client.request<OperatorResult>('POST', `/v1/operators/${name}/run`, args);
    return r;
  }

  async schema(name: string): Promise<any> {
    return this.client.request('GET', `/v1/operators/${name}/schema`);
  }
}

// ============================================================
// Workflows API
// ============================================================

export class WorkflowsAPI {
  constructor(private client: MGClient) {}

  async list(): Promise<any[]> {
    const r = await this.client.request<{ workflows: any[] }>('GET', '/v1/workflows');
    return r.workflows;
  }

  async run(name: string, args: Record<string, any> = {}): Promise<WorkflowResult> {
    return this.client.request<WorkflowResult>('POST', `/v1/workflows/${name}/run`, args);
  }

  async createPlan(
    steps: Array<{ operator: string; args?: Record<string, any>; description?: string }>,
    options: { name?: string; autoApprove?: boolean } = {}
  ): Promise<any> {
    return this.client.request('POST', '/v1/workflows/plan', {
      name: options.name || '',
      steps,
      auto_approve: options.autoApprove || false,
    });
  }

  async decidePlan(planId: string, decision: 'approve' | 'reject' | 'modify', reason: string = ''): Promise<any> {
    return this.client.request('POST', `/v1/workflows/plan/${planId}/decide`, {
      decision,
      reason,
    });
  }
}

// ============================================================
// Skills API
// ============================================================

export class SkillsAPI {
  constructor(private client: MGClient) {}

  async list(): Promise<any[]> {
    const r = await this.client.request<{ skills: any[]; count: number }>('GET', '/v1/skills');
    return r.skills;
  }

  async run(name: string, input: Record<string, any> = {}): Promise<SkillResult> {
    return this.client.request<SkillResult>('POST', `/v1/skills/${name}/run`, { input });
  }
}

// ============================================================
// Feedback API
// ============================================================

export class FeedbackAPI {
  constructor(private client: MGClient) {}

  async submit(opts: {
    operator: string;
    rating?: number;
    comment?: string;
    taskId?: string;
  }): Promise<{ id: string; saved: boolean }> {
    return this.client.request('POST', '/v1/feedback', {
      operator: opts.operator,
      rating: opts.rating || 0,
      comment: opts.comment || '',
      task_id: opts.taskId || '',
    });
  }

  async stats(): Promise<FeedbackStats> {
    return this.client.request<FeedbackStats>('GET', '/v1/feedback/stats');
  }
}

// ============================================================
// Pairing API
// ============================================================

export class PairingAPI {
  constructor(private client: MGClient) {}

  async init(deviceName: string = ''): Promise<PairCode> {
    return this.client.request<PairCode>('POST', '/v1/pair/init', { device_name: deviceName });
  }

  async claim(code: string, deviceName: string = ''): Promise<{
    success: boolean;
    device_id?: string;
    device_name?: string;
    token?: string;
    error?: string;
  }> {
    return this.client.request('POST', '/v1/pair/claim', {
      code,
      device_name: deviceName,
    });
  }

  async listDevices(): Promise<Device[]> {
    const r = await this.client.request<{ devices: Device[] }>('GET', '/v1/pair/devices');
    return r.devices;
  }

  async revokeDevice(deviceId: string): Promise<{ success: boolean }> {
    return this.client.request('DELETE', `/v1/pair/devices/${deviceId}`);
  }
}

// ============================================================
// Main Client
// ============================================================

export class MGClient {
  baseUrl: string;
  token?: string;
  timeout: number;
  maxRetries: number;
  retryDelay: number;

  operators: OperatorsAPI;
  workflows: WorkflowsAPI;
  skills: SkillsAPI;
  feedback: FeedbackAPI;
  pairing: PairingAPI;

  constructor(options: MGClientOptions = {}) {
    this.baseUrl = (options.baseUrl || 'http://localhost:7890').replace(/\/$/, '');
    this.token = options.token;
    this.timeout = options.timeout || 30000;
    this.maxRetries = options.maxRetries || 3;
    this.retryDelay = options.retryDelay || 500;

    this.operators = new OperatorsAPI(this);
    this.workflows = new WorkflowsAPI(this);
    this.skills = new SkillsAPI(this);
    this.feedback = new FeedbackAPI(this);
    this.pairing = new PairingAPI(this);
  }

  async info(): Promise<ServerInfo> {
    return this.request<ServerInfo>('GET', '/v1/server/info');
  }

  async health(): Promise<{ status: string; version: string; uptime: number; ws_clients: number }> {
    return this.request('GET', '/health');
  }

  async request<T = any>(
    method: string,
    path: string,
    body?: any,
    params?: Record<string, any>
  ): Promise<T> {
    const url = new URL(this.baseUrl + path);
    if (params) {
      Object.entries(params).forEach(([k, v]) => url.searchParams.set(k, String(v)));
    }
    const headers: Record<string, string> = { 'Content-Type': 'application/json' };
    if (this.token) headers['Authorization'] = `Bearer ${this.token}`;

    let lastErr: Error | null = null;
    for (let attempt = 0; attempt < this.maxRetries; attempt++) {
      try {
        const controller = new AbortController();
        const timer = setTimeout(() => controller.abort(), this.timeout);
        const resp = await fetch(url.toString(), {
          method,
          headers,
          body: body ? JSON.stringify(body) : undefined,
          signal: controller.signal,
        });
        clearTimeout(timer);
        if (resp.status === 401 || resp.status === 403) {
          const text = await resp.text();
          throw new MGAuthError(`Auth failed: ${text}`, resp.status, resp);
        }
        if (resp.status === 404) {
          const text = await resp.text();
          throw new MGNotFoundError(`Not found: ${path}`, resp.status, resp);
        }
        if (resp.status === 429) {
          if (attempt < this.maxRetries - 1) {
            await this.sleep(this.retryDelay * Math.pow(2, attempt));
            continue;
          }
          const text = await resp.text();
          throw new MGRateLimitError(`Rate limited: ${text}`, resp.status, resp);
        }
        if (resp.status >= 500) {
          if (attempt < this.maxRetries - 1) {
            await this.sleep(this.retryDelay * Math.pow(2, attempt));
            continue;
          }
          const text = await resp.text();
          throw new MGServerError(`Server error: ${text}`, resp.status, resp);
        }
        if (resp.status >= 400) {
          const text = await resp.text();
          throw new MGError(`HTTP ${resp.status}: ${text}`, resp.status, resp);
        }
        const contentType = resp.headers.get('content-type') || '';
        if (contentType.includes('application/json')) {
          return await resp.json() as T;
        }
        return (await resp.text()) as any;
      } catch (e: any) {
        if (e instanceof MGError && e.statusCode && e.statusCode < 500) {
          throw e;
        }
        lastErr = e;
        if (attempt < this.maxRetries - 1) {
          await this.sleep(this.retryDelay * Math.pow(2, attempt));
          continue;
        }
        throw new MGError(`Network error: ${e.message || e}`);
      }
    }
    throw new MGError(`Network error: ${lastErr?.message || 'unknown'}`);
  }

  private sleep(ms: number): Promise<void> {
    return new Promise((resolve) => setTimeout(resolve, ms));
  }
}

// ============================================================
// Convenience
// ============================================================

export function connect(options: MGClientOptions = {}): MGClient {
  return new MGClient(options);
}

// WebSocket event stream (浏览器 + Node 18+)
export class EventStream {
  private ws?: WebSocket;
  private url: string;
  private listeners: Array<(event: any) => void> = [];

  constructor(baseUrl: string, private token?: string) {
    const wsUrl = baseUrl.replace(/^http/, 'ws') + '/ws/events';
    this.url = `${wsUrl}${token ? `?token=${token}` : ''}`;
  }

  connect(): void {
    this.ws = new WebSocket(this.url);
    this.ws.addEventListener('message', (e) => {
      try {
        const data = JSON.parse(e.data);
        if (data.event) {
          this.listeners.forEach((cb) => cb(data.event));
        }
      } catch (err) {
        // ignore
      }
    });
  }

  on(callback: (event: any) => void): () => void {
    this.listeners.push(callback);
    return () => {
      this.listeners = this.listeners.filter((cb) => cb !== callback);
    };
  }

  close(): void {
    this.ws?.close();
  }
}

// WebSocket remote control
export class RemoteControl {
  private ws?: WebSocket;
  private url: string;
  private pendingRequests: Map<string, { resolve: (v: any) => void; reject: (e: Error) => void }> = new Map();
  private nextId = 0;

  constructor(baseUrl: string, private token?: string) {
    const wsUrl = baseUrl.replace(/^http/, 'ws') + '/ws/control';
    this.url = `${wsUrl}${token ? `?token=${token}` : ''}`;
  }

  connect(): Promise<void> {
    return new Promise((resolve, reject) => {
      this.ws = new WebSocket(this.url);
      this.ws.addEventListener('open', () => resolve());
      this.ws.addEventListener('error', (e) => reject(new Error('WS connect failed')));
      this.ws.addEventListener('message', (e) => {
        try {
          const data = JSON.parse(e.data);
          const id = data.id || data.cmd;
          if (this.pendingRequests.has(id)) {
            const p = this.pendingRequests.get(id)!;
            this.pendingRequests.delete(id);
            if (data.error) p.reject(new Error(data.error));
            else p.resolve(data);
          }
        } catch (err) {
          // ignore
        }
      });
    });
  }

  private send(cmd: string, payload: Record<string, any> = {}): Promise<any> {
    return new Promise((resolve, reject) => {
      if (!this.ws) return reject(new Error('Not connected'));
      const id = `${cmd}-${++this.nextId}`;
      this.pendingRequests.set(id, { resolve, reject });
      this.ws.send(JSON.stringify({ cmd, id, ...payload }));
      setTimeout(() => {
        if (this.pendingRequests.has(id)) {
          this.pendingRequests.delete(id);
          reject(new Error(`Timeout: ${cmd}`));
        }
      }, 30000);
    });
  }

  async screenshot(): Promise<{ path?: string; error?: string }> {
    return this.send('screenshot');
  }

  async click(x: number, y: number): Promise<{ success?: boolean; error?: string }> {
    return this.send('click', { x, y });
  }

  async type(text: string): Promise<{ success?: boolean; error?: string }> {
    return this.send('type', { text });
  }

  close(): void {
    this.ws?.close();
  }
}
