'use strict';

// Body reader for routes that need a different cap than the platform body limit
// (currently only the batch route, 2 MiB per docs/webhooks/batching.md).
//
// Same contract as shared/body.js: resolves with the raw bytes (signatures are
// verified over them), refuses on Content-Length before reading, enforces the cap
// while streaming, and drains a refused body so the 413 reaches the client.

const { HttpError } = require('../../shared/http');

function payloadTooLarge(maxBytes) {
  return new HttpError(413, 'payload_too_large', `Payload Too Large: body exceeds ${maxBytes} bytes`);
}

function readBodyWithCap(req, maxBytes) {
  return new Promise((resolve, reject) => {
    const declared = Number(req.headers['content-length']);
    if (Number.isFinite(declared) && declared > maxBytes) {
      req.resume();
      reject(payloadTooLarge(maxBytes));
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
      if (err) reject(err);
      else resolve(value);
    };

    function onData(chunk) {
      received += chunk.length;
      if (received > maxBytes) {
        chunks.length = 0;
        req.resume();
        settle(payloadTooLarge(maxBytes));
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

    req.on('data', onData);
    req.on('end', onEnd);
    req.on('error', onError);
  });
}

module.exports = { readBodyWithCap };
