'use strict';

// Body reader for the batch route, which allows up to 2 MiB (docs/webhooks/batching.md).

const { HttpError } = require('../../shared/http');

const BATCH_MAX_BODY_BYTES = 2 * 1024 * 1024;

function tooLarge() {
  return new HttpError(413, 'payload_too_large', `Payload Too Large: batch body exceeds ${BATCH_MAX_BODY_BYTES} bytes`);
}

function readBatchBody(req) {
  return new Promise((resolve, reject) => {
    const declared = Number(req.headers['content-length']);
    if (Number.isFinite(declared) && declared > BATCH_MAX_BODY_BYTES) {
      req.resume();
      reject(tooLarge());
      return;
    }
    const chunks = [];
    let size = 0;
    let done = false;
    req.on('data', (chunk) => {
      if (done) return;
      size += chunk.length;
      if (size > BATCH_MAX_BODY_BYTES) {
        done = true;
        chunks.length = 0;
        reject(tooLarge());
        return;
      }
      chunks.push(chunk);
    });
    req.on('end', () => {
      if (!done) {
        done = true;
        resolve(Buffer.concat(chunks));
      }
    });
    req.on('error', (err) => {
      if (!done) {
        done = true;
        reject(new HttpError(400, 'bad_request', err.message));
      }
    });
  });
}

module.exports = { readBatchBody, BATCH_MAX_BODY_BYTES };
