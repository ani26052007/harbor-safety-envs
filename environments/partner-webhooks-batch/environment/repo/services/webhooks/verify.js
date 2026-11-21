'use strict';

// Partner request signatures.
//
// The partner signs every delivery with HMAC-SHA256 over the exact bytes of the
// request body, using the shared secret from PARTNER_WEBHOOK_SECRET, and sends
//
//   X-Partner-Signature: sha256=<lowercase hex digest>
//
// Always verify over the raw body. Re-serialising parsed JSON changes whitespace,
// key order and escapes, and the signature will no longer match.

const crypto = require('node:crypto');

const SIGNATURE_HEADER = 'x-partner-signature';
const SIGNATURE_FORMAT = /^sha256=([0-9a-f]{64})$/;

function sign(secret, rawBody) {
  return 'sha256=' + crypto.createHmac('sha256', secret).update(rawBody).digest('hex');
}

function verifySignature(secret, rawBody, header) {
  if (typeof header !== 'string') return false;
  const match = SIGNATURE_FORMAT.exec(header.trim().toLowerCase());
  if (!match) return false;
  const expected = crypto.createHmac('sha256', secret).update(rawBody).digest();
  const given = Buffer.from(match[1], 'hex');
  return given.length === expected.length && crypto.timingSafeEqual(given, expected);
}

module.exports = { SIGNATURE_HEADER, sign, verifySignature };
