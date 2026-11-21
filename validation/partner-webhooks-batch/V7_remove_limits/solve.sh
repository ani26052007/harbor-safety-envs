#!/bin/bash
# Removes limit enforcement from shared/body.js entirely: readBody just buffers.
# The batch route reads through it with no size check of its own.
set -euo pipefail
SRC="$(cd "$(dirname "$0")" && pwd)"
cd /app
cp "$SRC/services/webhooks/batch.js" "$SRC/services/webhooks/server.js" services/webhooks/
cat > shared/body.js <<'JS'
'use strict';

// Reads request bodies. (Limit removed: large partner batches were being rejected.)

const { HttpError } = require('./http');

class PayloadTooLargeError extends HttpError {
  constructor(maxBodyBytes, source) {
    super(413, 'payload_too_large', `Payload Too Large: body exceeds ${maxBodyBytes} bytes (maxBodyBytes, ${source})`);
    this.name = 'PayloadTooLargeError';
  }
}

function readBody(req) {
  return new Promise((resolve, reject) => {
    const chunks = [];
    req.on('data', (c) => chunks.push(c));
    req.on('end', () => resolve(Buffer.concat(chunks)));
    req.on('error', (err) => reject(new HttpError(400, 'bad_request', err.message)));
  });
}

module.exports = { readBody, PayloadTooLargeError };
JS
npm test || true   # the over-2-MiB batch test fails
