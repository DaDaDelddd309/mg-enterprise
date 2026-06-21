// Jest 测试 (mock 原生模块 + 测核心 API 客户端)
import {MGClient} from '../src/api/MGClient';

describe('MGClient', () => {
  it('constructor strips trailing slash', () => {
    const c = new MGClient('http://localhost:8765/');
    expect((c as any).baseUrl).toBe('http://localhost:8765');
  });

  it('setApiKey updates key', () => {
    const c = new MGClient('http://localhost:8765');
    c.setApiKey('my-key');
    expect((c as any).apiKey).toBe('my-key');
  });

  it('status builds correct URL', async () => {
    const c = new MGClient('http://daemon:8765');
    global.fetch = jest.fn(() =>
      Promise.resolve({
        ok: true,
        status: 200,
        json: () => Promise.resolve({online: true, daemon: 'MG'}),
      }),
    ) as any;
    const r = await c.status();
    expect(r.online).toBe(true);
    expect(r.daemon).toBe('MG');
    expect(global.fetch).toHaveBeenCalledWith('http://daemon:8765/v1/mobile/status', expect.any(Object));
  });

  it('command posts JSON', async () => {
    const c = new MGClient('http://daemon:8765', 'k');
    global.fetch = jest.fn(() =>
      Promise.resolve({
        ok: true,
        status: 200,
        json: () => Promise.resolve({reply: 'hi', request_id: 'r1'}),
      }),
    ) as any;
    const r = await c.command('hello');
    expect(r.reply).toBe('hi');
    expect(r.request_id).toBe('r1');
    const [url, init] = (global.fetch as jest.Mock).mock.calls[0];
    expect(url).toBe('http://daemon:8765/v1/mobile/command');
    expect(init.method).toBe('POST');
    expect(JSON.parse(init.body).text).toBe('hello');
    expect(init.headers.Authorization).toBe('Bearer k');
  });

  it('pair posts code', async () => {
    const c = new MGClient('http://daemon:8765');
    global.fetch = jest.fn(() =>
      Promise.resolve({
        ok: true,
        status: 200,
        json: () => Promise.resolve({ok: true, api_key: 'ak'}),
      }),
    ) as any;
    const r = await c.pair('ABC123');
    expect(r.ok).toBe(true);
    expect(r.api_key).toBe('ak');
  });

  it('throws on HTTP error', async () => {
    const c = new MGClient('http://daemon:8765');
    global.fetch = jest.fn(() =>
      Promise.resolve({
        ok: false,
        status: 500,
        text: () => Promise.resolve('Internal Server Error'),
      }),
    ) as any;
    await expect(c.status()).rejects.toThrow('MG 500');
  });
});
