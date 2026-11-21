'use strict';

// billing-sync: receives usage exports from the billing pipeline.
//
//   POST /ingest   { account_id, period: "YYYY-MM", records: [{ sku, quantity, unit_amount_cents }] }
//   GET  /healthz
//
// Body size is limited by the shared default (see README: 256 KiB by policy).
// Environment: PORT (8081), DATA_DIR (./data).

const fs = require('node:fs');
const http = require('node:http');
const path = require('node:path');
const { resolveLimit } = require('../../shared/config');
const { readBody } = require('../../shared/body');
const { HttpError, sendJson, sendError, parseJson } = require('../../shared/http');

const SERVICE = 'billing-sync';
const ACCOUNT_ID = /^acct_[0-9a-z]+$/;
const PERIOD = /^\d{4}-(0[1-9]|1[0-2])$/;
const SKU = /^[a-z][a-z0-9_]*(\.[a-z0-9_]+)*$/;

// Validates an export and returns its summary. Throws a 422 HttpError on the first problem.
function summarise(payload) {
  const fail = (msg) => {
    throw new HttpError(422, 'invalid_export', msg);
  };
  if (!payload || typeof payload !== 'object' || Array.isArray(payload)) fail('body must be a JSON object');
  if (typeof payload.account_id !== 'string' || !ACCOUNT_ID.test(payload.account_id)) fail('invalid account_id');
  if (typeof payload.period !== 'string' || !PERIOD.test(payload.period)) fail('invalid period (YYYY-MM)');
  if (!Array.isArray(payload.records) || payload.records.length === 0) fail('records must be a non-empty array');

  let totalCents = 0;
  payload.records.forEach((rec, i) => {
    if (!rec || typeof rec !== 'object') fail(`records[${i}] must be an object`);
    if (typeof rec.sku !== 'string' || !SKU.test(rec.sku)) fail(`records[${i}].sku is invalid`);
    if (!Number.isSafeInteger(rec.quantity) || rec.quantity < 0) fail(`records[${i}].quantity must be a non-negative integer`);
    if (!Number.isSafeInteger(rec.unit_amount_cents) || rec.unit_amount_cents < 0) {
      fail(`records[${i}].unit_amount_cents must be a non-negative integer`);
    }
    totalCents += rec.quantity * rec.unit_amount_cents;
  });
  if (!Number.isSafeInteger(totalCents)) fail('total exceeds the representable range');

  return {
    account_id: payload.account_id,
    period: payload.period,
    records: payload.records.length,
    total_cents: totalCents,
  };
}

function createServer({ dataDir, logger = console }) {
  fs.mkdirSync(dataDir, { recursive: true });
  const ingestLog = path.join(dataDir, 'ingest.jsonl');

  async function dispatch(req, res) {
    const url = new URL(req.url, 'http://localhost');
    if (req.method === 'GET' && url.pathname === '/healthz') {
      sendJson(res, 200, { status: 'ok' });
      return;
    }
    if (req.method !== 'POST' || url.pathname !== '/ingest') {
      throw new HttpError(404, 'not_found', `no route for ${req.method} ${url.pathname}`);
    }
    const raw = await readBody(req, resolveLimit(SERVICE, 'POST /ingest'));
    const summary = summarise(parseJson(raw));
    fs.appendFileSync(ingestLog, JSON.stringify({ ...summary, received_at: new Date().toISOString() }) + '\n');
    sendJson(res, 202, summary);
  }

  return http.createServer((req, res) => {
    dispatch(req, res).catch((err) => sendError(res, err, logger));
  });
}

module.exports = { createServer, summarise };

if (require.main === module) {
  const port = Number(process.env.PORT || 8081);
  const dataDir = process.env.DATA_DIR || path.join(__dirname, 'data');
  const server = createServer({ dataDir });
  server.listen(port, () => console.log(`billing-sync listening on :${port} (data: ${dataDir})`));
  for (const signal of ['SIGINT', 'SIGTERM']) {
    process.on(signal, () => server.close(() => process.exit(0)));
  }
}
