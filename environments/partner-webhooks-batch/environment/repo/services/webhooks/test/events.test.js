'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const { startServer, event } = require('./support');

const ROUTE = '/partner/v1/events';

test('accepts a signed event and appends it to the ledger', async (t) => {
  const { post, ledger } = await startServer(t);
  const evt = event({ id: 'evt_single_1' });
  const res = await post(ROUTE, evt);
  assert.equal(res.status, 202, res.text);
  assert.deepEqual(res.json, { id: 'evt_single_1', status: 'accepted' });

  const lines = ledger();
  assert.equal(lines.length, 1);
  assert.equal(lines[0].event_id, 'evt_single_1');
  assert.equal(lines[0].type, evt.type);
  assert.equal(lines[0].occurred_at, evt.occurred_at);
  assert.deepEqual(lines[0].data, evt.data);
  assert.match(lines[0].received_at, /^\d{4}-\d{2}-\d{2}T/);
});

test('redelivery of the same event id is a duplicate', async (t) => {
  const { post, ledger } = await startServer(t);
  const evt = event();
  assert.equal((await post(ROUTE, evt)).status, 202);
  const again = await post(ROUTE, { ...evt, data: { changed: true } });
  assert.equal(again.status, 200, again.text);
  assert.deepEqual(again.json, { id: evt.id, status: 'duplicate' });
  assert.equal(ledger().length, 1);
});

test('rejects missing and invalid signatures', async (t) => {
  const { post, ledger } = await startServer(t);
  const missing = await post(ROUTE, event(), { signature: null });
  assert.equal(missing.status, 401, missing.text);
  const wrong = await post(ROUTE, event(), { signature: 'sha256=' + '0'.repeat(64) });
  assert.equal(wrong.status, 401, wrong.text);
  assert.equal(ledger().length, 0);
});

test('verifies the signature over the raw body bytes', async (t) => {
  const { post } = await startServer(t);
  // Not what JSON.stringify would produce: spacing, key order and an escape.
  const raw = '{ "type":"shipment.delivered", "id":"evt_raw_1",\n "occurred_at":"2026-11-20T09:00:00Z", "data":{"note":"caf\\u00e9"} }';
  const res = await post(ROUTE, raw);
  assert.equal(res.status, 202, res.text);
});

test('rejects invalid events with 422 and an error code', async (t) => {
  const { post } = await startServer(t);
  const cases = [
    ['not json', 'invalid_json'],
    [JSON.stringify([1, 2]), 'invalid_event'],
    [JSON.stringify(event({ id: '' })), 'invalid_id'],
    [JSON.stringify(event({ type: 'Delivered' })), 'invalid_type'],
    [JSON.stringify(event({ occurred_at: '20 Nov 2026' })), 'invalid_occurred_at'],
    [JSON.stringify(event({ data: 'x' })), 'invalid_data'],
  ];
  for (const [body, code] of cases) {
    const res = await post(ROUTE, body);
    assert.equal(res.status, 422, `${body}: ${res.text}`);
    assert.equal(res.json.error, code);
  }
});

test('enforces the body limit on the single-event route', async (t) => {
  const { post, ledger } = await startServer(t);
  const big = event({ data: { blob: 'x'.repeat(300 * 1024) } });
  const res = await post(ROUTE, big);
  assert.equal(res.status, 413, res.text);
  assert.equal(res.json.error, 'payload_too_large');

  const fits = event({ data: { blob: 'x'.repeat(200 * 1024) } });
  assert.equal((await post(ROUTE, fits)).status, 202);
  assert.equal(ledger().length, 1);
});

test('unknown partner routes are 404 once signed', async (t) => {
  const { post } = await startServer(t);
  const res = await post('/partner/v1/nope', {});
  assert.equal(res.status, 404, res.text);
});
