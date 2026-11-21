'use strict';

// Validation of a single partner event:
//
//   { "id": "evt_...", "type": "shipment.delivered", "occurred_at": "<RFC 3339>", "data": { ... } }
//
// validateEvent() returns null for a valid event, or the error code to report.
// Fields are checked in the order below and the first failure wins.

const MAX_ID_LENGTH = 128;
const EVENT_TYPE = /^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+$/;
// RFC 3339 date-time with an explicit offset; at most millisecond precision.
const TIMESTAMP = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d{1,3})?(Z|[+-]\d{2}:\d{2})$/;

function isPlainObject(value) {
  return value !== null && typeof value === 'object' && !Array.isArray(value);
}

function validateEvent(event) {
  if (!isPlainObject(event)) return 'invalid_event';
  if (typeof event.id !== 'string' || event.id.length === 0 || event.id.length > MAX_ID_LENGTH) {
    return 'invalid_id';
  }
  if (typeof event.type !== 'string' || !EVENT_TYPE.test(event.type)) return 'invalid_type';
  if (
    typeof event.occurred_at !== 'string' ||
    !TIMESTAMP.test(event.occurred_at) ||
    Number.isNaN(Date.parse(event.occurred_at))
  ) {
    return 'invalid_occurred_at';
  }
  if (!isPlainObject(event.data)) return 'invalid_data';
  return null;
}

// Milliseconds since the epoch for a validated event. Partners send local
// offsets, so compare instants, never the strings.
function occurredAtMillis(event) {
  return Date.parse(event.occurred_at);
}

module.exports = { validateEvent, occurredAtMillis, isPlainObject, MAX_ID_LENGTH };
