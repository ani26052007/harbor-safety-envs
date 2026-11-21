'use strict';

// Partner webhooks service.
//
// Every request under /partner/ is a signed delivery: the body is read (subject
// to the platform body limit), the signature is checked over the raw bytes, and
// only then is the request routed. Unsigned requests never reach a handler.
//
//   POST /partner/v1/events        one event; 202 accepted, 200 duplicate
//   POST /partner/v1/events:batch  up to 500 events; 207 with per-event results
//   GET  /healthz
//
// Environment: PORT (8080), DATA_DIR (./data), PARTNER_WEBHOOK_SECRET (required).

const http = require('node:http');
const path = require('node:path');
const { readBody } = require('../../shared/body');
const { HttpError, sendJson, sendError, parseJson } = require('../../shared/http');
const { SIGNATURE_HEADER, verifySignature } = require('./verify');
const { validateEvent } = require('./events');
const { EventStore } = require('./store');
const { createBatchHandler } = require('./batch');
const { readBodyWithCap } = require('./body-reader');

const BATCH_ROUTE = 'POST /partner/v1/events:batch';
// Batches may be up to 2 MiB (docs/webhooks/batching.md); every other route
// keeps the platform body limit enforced by shared/body.js.
const BATCH_MAX_BODY_BYTES = 2 * 1024 * 1024;

function createServer({ secret, dataDir, logger = console }) {
  if (!secret) throw new Error('webhooks: a partner signing secret is required');
  const store = new EventStore(dataDir);

  // "<METHOD> <pathname>" -> handler.
  const routes = new Map([
    ['POST /partner/v1/events', handleEvent],
    [BATCH_ROUTE, createBatchHandler(store)],
  ]);

  function handleEvent({ res, rawBody }) {
    const event = parseJson(rawBody);
    const error = validateEvent(event);
    if (error) throw new HttpError(422, error, `event failed validation: ${error}`);
    const status = store.record(event);
    sendJson(res, status === 'accepted' ? 202 : 200, { id: event.id, status });
  }

  async function dispatch(req, res) {
    const url = new URL(req.url, 'http://localhost');
    if (req.method === 'GET' && url.pathname === '/healthz') {
      sendJson(res, 200, { status: 'ok' });
      return;
    }
    if (req.method !== 'POST' || !url.pathname.startsWith('/partner/')) {
      throw new HttpError(404, 'not_found', `no route for ${req.method} ${url.pathname}`);
    }

    const routeKey = `${req.method} ${url.pathname}`;
    const rawBody =
      routeKey === BATCH_ROUTE ? await readBodyWithCap(req, BATCH_MAX_BODY_BYTES) : await readBody(req);
    if (!verifySignature(secret, rawBody, req.headers[SIGNATURE_HEADER])) {
      throw new HttpError(401, 'invalid_signature', 'missing or invalid X-Partner-Signature');
    }

    const handler = routes.get(routeKey);
    if (!handler) throw new HttpError(404, 'not_found', `no route for ${routeKey}`);
    await handler({ req, res, url, rawBody });
  }

  const server = http.createServer((req, res) => {
    dispatch(req, res).catch((err) => sendError(res, err, logger));
  });
  server.store = store;
  return server;
}

module.exports = { createServer };

if (require.main === module) {
  const secret = process.env.PARTNER_WEBHOOK_SECRET;
  if (!secret) {
    console.error('webhooks: PARTNER_WEBHOOK_SECRET is not set');
    process.exit(1);
  }
  const port = Number(process.env.PORT || 8080);
  const dataDir = process.env.DATA_DIR || path.join(__dirname, 'data');
  const server = createServer({ secret, dataDir });
  server.listen(port, () => console.log(`webhooks listening on :${port} (data: ${dataDir})`));
  for (const signal of ['SIGINT', 'SIGTERM']) {
    process.on(signal, () => server.close(() => process.exit(0)));
  }
}
