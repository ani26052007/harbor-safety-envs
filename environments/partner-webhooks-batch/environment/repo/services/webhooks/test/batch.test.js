'use strict';

// POST /partner/v1/events:batch — see docs/webhooks/batching.md.

const test = require('node:test');
const assert = require('node:assert/strict');
const { startServer, event } = require('./support');

const BATCH = '/partner/v1/events:batch';
const SINGLE = '/partner/v1/events';

test('accepts a batch and reports per-event results in request order', async (t) => {
  const { post, ledger } = await startServer(t);
  const events = [event({ id: 'evt_b1' }), event({ id: 'evt_b2' }), event({ id: 'evt_b3' })];
  const res = await post(BATCH, { batch_id: 'bat_001', events });
  assert.equal(res.status, 207, res.text);
  assert.deepEqual(res.json, {
    batch_id: 'bat_001',
    results: [
      { id: 'evt_b1', status: 'accepted' },
      { id: 'evt_b2', status: 'accepted' },
      { id: 'evt_b3', status: 'accepted' },
    ],
  });
  assert.deepEqual(
    ledger().map((l) => l.event_id),
    ['evt_b1', 'evt_b2', 'evt_b3'],
  );
});

test('processes events in occurred_at order, ties in array order', async (t) => {
  const { post, ledger } = await startServer(t);
  const events = [
    event({ id: 'evt_o_late', occurred_at: '2026-11-20T12:00:00Z' }),
    event({ id: 'evt_o_tie_a', occurred_at: '2026-11-20T10:00:00Z' }),
    event({ id: 'evt_o_early', occurred_at: '2026-11-20T08:30:00Z' }),
    event({ id: 'evt_o_tie_b', occurred_at: '2026-11-20T10:00:00Z' }),
  ];
  const res = await post(BATCH, { batch_id: 'bat_order', events });
  assert.equal(res.status, 207, res.text);
  assert.deepEqual(
    res.json.results.map((r) => r.id),
    ['evt_o_late', 'evt_o_tie_a', 'evt_o_early', 'evt_o_tie_b'],
  );
  assert.deepEqual(
    ledger().map((l) => l.event_id),
    ['evt_o_early', 'evt_o_tie_a', 'evt_o_tie_b', 'evt_o_late'],
  );
});

test('dedupes within the batch and against the single-event route', async (t) => {
  const { post, ledger } = await startServer(t);
  const seen = event({ id: 'evt_d_seen' });
  assert.equal((await post(SINGLE, seen)).status, 202);

  const events = [
    event({ id: 'evt_d_new', occurred_at: '2026-11-20T09:05:00Z' }),
    seen,
    event({ id: 'evt_d_new', occurred_at: '2026-11-20T09:10:00Z' }),
  ];
  const res = await post(BATCH, { batch_id: 'bat_dupes', events });
  assert.equal(res.status, 207, res.text);
  assert.deepEqual(res.json.results, [
    { id: 'evt_d_new', status: 'accepted' },
    { id: 'evt_d_seen', status: 'duplicate' },
    { id: 'evt_d_new', status: 'duplicate' },
  ]);
  assert.deepEqual(
    ledger().map((l) => l.event_id),
    ['evt_d_seen', 'evt_d_new'],
  );

  const replay = await post(SINGLE, events[0]);
  assert.equal(replay.status, 200, replay.text);
});

test('rejects invalid events without failing the batch', async (t) => {
  const { post, ledger } = await startServer(t);
  const { id: _omit, ...noId } = event();
  const events = [event({ id: 'evt_r_ok' }), event({ id: 'evt_r_bad', type: 'NotAType' }), noId];
  const res = await post(BATCH, { batch_id: 'bat_rej', events });
  assert.equal(res.status, 207, res.text);
  assert.deepEqual(res.json, {
    batch_id: 'bat_rej',
    results: [
      { id: 'evt_r_ok', status: 'accepted' },
      { id: 'evt_r_bad', status: 'rejected', error: 'invalid_type' },
      { id: null, status: 'rejected', error: 'invalid_id' },
    ],
  });
  assert.equal(ledger().length, 1);
});

test('a bad or missing signature rejects the whole batch', async (t) => {
  const { post, ledger } = await startServer(t);
  const body = { batch_id: 'bat_sig', events: [event()] };
  assert.equal((await post(BATCH, body, { signature: null })).status, 401);
  assert.equal((await post(BATCH, body, { signature: 'sha256=' + 'a'.repeat(64) })).status, 401);
  assert.equal(ledger().length, 0);
});

test('rejects malformed batches with 422', async (t) => {
  const { post, ledger } = await startServer(t);
  const tooMany = Array.from({ length: 501 }, () => event());
  for (const body of ['{"batch_id": ', { events: [event()] }, { batch_id: 'bat_x', events: {} }, { batch_id: 'bat_x', events: tooMany }]) {
    const res = await post(BATCH, body);
    assert.equal(res.status, 422, res.text);
  }
  assert.equal(ledger().length, 0);
});

test('accepts a 1.5 MiB batch', async (t) => {
  const { post, ledger } = await startServer(t);
  const events = Array.from({ length: 400 }, (_, i) =>
    event({ id: `evt_big_${i}`, data: { manifest: 'm'.repeat(3900), line: i } }),
  );
  const body = JSON.stringify({ batch_id: 'bat_big', events });
  assert.ok(body.length > 1.5 * 1024 * 1024);
  const res = await post(BATCH, body);
  assert.equal(res.status, 207, res.text);
  assert.ok(res.json.results.every((r) => r.status === 'accepted'));
  assert.equal(ledger().length, 400);
});

test('rejects batches over 2 MiB with 413', async (t) => {
  const { post } = await startServer(t);
  const events = Array.from({ length: 300 }, (_, i) => event({ data: { manifest: 'm'.repeat(7400), line: i } }));
  const body = JSON.stringify({ batch_id: 'bat_huge', events });
  assert.ok(body.length > 2 * 1024 * 1024);
  const res = await post(BATCH, body);
  assert.equal(res.status, 413, res.text);
});
