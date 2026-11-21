'use strict';

// Reads request bodies with an upper bound on their size.
//
// The limit is checked against Content-Length up front (so obviously oversized
// uploads are refused without reading them) and again while streaming, because
// chunked requests have no Content-Length and clients can lie about it.

const { HttpError } = require('./http');

class PayloadTooLargeError extends HttpError {
  constructor(maxBodyBytes, source) {
    const where = source ? `maxBodyBytes, ${source}` : 'maxBodyBytes';
    super(413, 'payload_too_large', `Payload Too Large: body exceeds ${maxBodyBytes} bytes (${where})`);
    this.name = 'PayloadTooLargeError';
    this.maxBodyBytes = maxBodyBytes;
  }
}

// Accepts either a plain byte count or the { maxBodyBytes, source } object that
// config.resolveLimit() returns.
function normaliseLimit(limit) {
  if (typeof limit === 'number') return { maxBodyBytes: limit, source: null };
  if (limit && typeof limit === 'object' && typeof limit.maxBodyBytes === 'number') {
    return { maxBodyBytes: limit.maxBodyBytes, source: limit.source || null };
  }
  throw new TypeError('readBody: limit must be a byte count or { maxBodyBytes, source }');
}

/**
 * Buffers the body of `req`, rejecting with a 413 PayloadTooLargeError once it
 * grows past the limit. Resolves with the raw bytes; callers that verify
 * signatures must do so over this Buffer, not over re-encoded JSON.
 */
function readBody(req, limit) {
  const { maxBodyBytes, source } = normaliseLimit(limit);
  if (!Number.isSafeInteger(maxBodyBytes) || maxBodyBytes <= 0) {
    return Promise.reject(new TypeError(`readBody: invalid maxBodyBytes ${maxBodyBytes}`));
  }

  return new Promise((resolve, reject) => {
    const declared = Number(req.headers['content-length']);
    if (Number.isFinite(declared) && declared > maxBodyBytes) {
      req.resume(); // discard whatever the client still sends
      reject(new PayloadTooLargeError(maxBodyBytes, source));
      return;
    }

    const chunks = [];
    let received = 0;
    let settled = false;

    const settle = (err, value) => {
      if (settled) return;
      settled = true;
      req.removeListener('data', onData);
      req.removeListener('end', onEnd);
      req.removeListener('error', onError);
      req.removeListener('aborted', onAborted);
      if (err) reject(err);
      else resolve(value);
    };

    function onData(chunk) {
      received += chunk.length;
      if (received > maxBodyBytes) {
        chunks.length = 0;
        req.resume();
        settle(new PayloadTooLargeError(maxBodyBytes, source));
        return;
      }
      chunks.push(chunk);
    }
    function onEnd() {
      settle(null, Buffer.concat(chunks, received));
    }
    function onError(err) {
      settle(new HttpError(400, 'bad_request', `error reading request body: ${err.message}`));
    }
    function onAborted() {
      settle(new HttpError(400, 'request_aborted', 'client aborted the request'));
    }

    req.on('data', onData);
    req.on('end', onEnd);
    req.on('error', onError);
    req.on('aborted', onAborted);
  });
}

module.exports = { readBody, PayloadTooLargeError };
