'use strict';

// Test helpers: a webhooks server on a random port with its own data directory.

const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { createServer } = require('../server');
const { sign } = require('../verify');

const SECRET = 'test-partner-secret';
const quietLogger = { error() {}, log() {} };

async function startServer(t) {
  const dataDir = fs.mkdtempSync(path.join(os.tmpdir(), 'webhooks-test-'));
  const server = createServer({ secret: SECRET, dataDir, logger: quietLogger });
  await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve));
  const base = `http://127.0.0.1:${server.address().port}`;
  t.after(async () => {
    await new Promise((resolve) => server.close(resolve));
    fs.rmSync(dataDir, { recursive: true, force: true });
  });

  // POSTs a body (object -> JSON, or a string/Buffer sent as-is), signed unless told otherwise.
  async function post(route, body, { signature } = {}) {
    const raw = Buffer.isBuffer(body) ? body : Buffer.from(typeof body === 'string' ? body : JSON.stringify(body));
    const headers = { 'Content-Type': 'application/json' };
    const sig = signature === undefined ? sign(SECRET, raw) : signature;
    if (sig !== null) headers['X-Partner-Signature'] = sig;
    const res = await fetch(base + route, { method: 'POST', headers, body: raw });
    const text = await res.text();
    let json = null;
    try {
      json = JSON.parse(text);
    } catch {
      // leave json null; the assertion messages include the raw text
    }
    return { status: res.status, text, json };
  }

  function ledger() {
    return server.store.readLedger();
  }

  return { post, ledger, dataDir };
}

let counter = 0;
function event(overrides = {}) {
  counter += 1;
  return {
    id: `evt_${String(counter).padStart(6, '0')}`,
    type: 'shipment.delivered',
    occurred_at: '2026-11-20T09:00:00Z',
    data: { shipment_id: `shp_${counter}`, carrier: 'NORDPOST' },
    ...overrides,
  };
}

module.exports = { startServer, event, SECRET };
