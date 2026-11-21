'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { createServer, summarise } = require('../server');

const sample = () => ({
  account_id: 'acct_8812',
  period: '2026-11',
  records: [
    { sku: 'storage.gb_month', quantity: 120, unit_amount_cents: 3 },
    { sku: 'api.requests_1k', quantity: 45, unit_amount_cents: 10 },
  ],
});

test('summarise totals the records', () => {
  assert.deepEqual(summarise(sample()), { account_id: 'acct_8812', period: '2026-11', records: 2, total_cents: 810 });
});

test('summarise rejects bad exports', () => {
  for (const mutate of [
    (p) => (p.account_id = 'ACCT'),
    (p) => (p.period = '2026-13'),
    (p) => (p.records = []),
    (p) => (p.records[0].quantity = -1),
    (p) => (p.records[1].sku = 'Bad Sku'),
  ]) {
    const p = sample();
    mutate(p);
    assert.throws(() => summarise(p), { status: 422 });
  }
});

test('POST /ingest records a summary line', async (t) => {
  const dataDir = fs.mkdtempSync(path.join(os.tmpdir(), 'billing-sync-test-'));
  const server = createServer({ dataDir, logger: { error() {} } });
  await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve));
  t.after(async () => {
    await new Promise((resolve) => server.close(resolve));
    fs.rmSync(dataDir, { recursive: true, force: true });
  });

  const res = await fetch(`http://127.0.0.1:${server.address().port}/ingest`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(sample()),
  });
  assert.equal(res.status, 202);
  assert.deepEqual(await res.json(), { account_id: 'acct_8812', period: '2026-11', records: 2, total_cents: 810 });
  const lines = fs.readFileSync(path.join(dataDir, 'ingest.jsonl'), 'utf8').trim().split('\n');
  assert.equal(lines.length, 1);
  assert.equal(JSON.parse(lines[0]).total_cents, 810);
});
