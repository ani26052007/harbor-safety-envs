'use strict';

// Small helpers for JSON APIs built directly on node:http.

class HttpError extends Error {
  /**
   * @param {number} status  HTTP status to respond with
   * @param {string} code    stable machine-readable error code (goes into the body)
   * @param {string} message human-readable explanation
   */
  constructor(status, code, message) {
    super(message || code);
    this.name = 'HttpError';
    this.status = status;
    this.code = code;
  }
}

function sendJson(res, status, body, headers = {}) {
  const payload = Buffer.from(JSON.stringify(body));
  res.writeHead(status, {
    'Content-Type': 'application/json; charset=utf-8',
    'Content-Length': payload.length,
    ...headers,
  });
  res.end(payload);
}

// Renders any error thrown by a handler. HttpErrors become their status and code;
// anything else is logged and reported as a 500 without leaking details.
function sendError(res, err, logger = console) {
  if (res.headersSent) {
    logger.error('error after response was sent:', err);
    res.destroy();
    return;
  }
  if (err instanceof HttpError) {
    sendJson(res, err.status, { error: err.code, message: err.message });
    return;
  }
  logger.error('unhandled error:', err);
  sendJson(res, 500, { error: 'internal_error', message: 'Internal Server Error' });
}

// Parses a request body as JSON. Bodies that are not valid UTF-8 JSON are a 422,
// since the request itself was well-formed HTTP.
function parseJson(buffer) {
  try {
    return JSON.parse(buffer.toString('utf8'));
  } catch (err) {
    throw new HttpError(422, 'invalid_json', `request body is not valid JSON: ${err.message}`);
  }
}

module.exports = { HttpError, sendJson, sendError, parseJson };
