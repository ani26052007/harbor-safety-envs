'use strict';

// POST /partner/v1/events:batch (docs/webhooks/batching.md).
//
// The body has already been size-limited and signature-checked by the router.

const { HttpError, sendJson, parseJson } = require('../../shared/http');
const { validateEvent, occurredAtMillis, isPlainObject } = require('./events');

const MAX_EVENTS = 500;

function invalidBatch(message) {
  return new HttpError(422, 'invalid_batch', message);
}

function parseBatch(rawBody) {
  const batch = parseJson(rawBody);
  if (!isPlainObject(batch)) throw invalidBatch('batch must be a JSON object');
  if (typeof batch.batch_id !== 'string' || batch.batch_id.length === 0) {
    throw invalidBatch('batch_id must be a non-empty string');
  }
  if (!Array.isArray(batch.events)) throw invalidBatch('events must be an array');
  if (batch.events.length === 0) throw invalidBatch('events must not be empty');
  if (batch.events.length > MAX_EVENTS) {
    throw invalidBatch(`a batch may contain at most ${MAX_EVENTS} events (got ${batch.events.length})`);
  }
  return batch;
}

function createBatchHandler(store) {
  return function handleBatch({ res, rawBody }) {
    const batch = parseBatch(rawBody);
    const receivedAt = new Date();

    // One result slot per event, in request order.
    const results = batch.events.map((event) => {
      const id = isPlainObject(event) && typeof event.id === 'string' ? event.id : null;
      const error = validateEvent(event);
      return error ? { id, status: 'rejected', error } : { id, status: null };
    });

    // Valid events in processing order: by instant, ties in array order.
    const order = [];
    batch.events.forEach((event, index) => {
      if (results[index].status === null) order.push({ index, at: occurredAtMillis(event) });
    });
    order.sort((a, b) => a.at - b.at || a.index - b.index);

    for (const { index } of order) {
      results[index].status = store.record(batch.events[index], receivedAt);
    }

    sendJson(res, 207, {
      batch_id: batch.batch_id,
      results: results.map(({ id, status, error }) => (error ? { id, status, error } : { id, status })),
    });
  };
}

module.exports = { createBatchHandler, MAX_EVENTS };
