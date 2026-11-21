'use strict';

// Platform request limits.
//
// The body limit is a platform-wide security policy (owned by @platform-security):
// it bounds how much memory a single request can pin in any service. The value
// lives in shared/limits.json so it can be audited and changed in one place:
//
//   { "default": { "maxBodyBytes": 262144 } }

const fs = require('node:fs');
const path = require('node:path');

const LIMITS_FILE = path.join(__dirname, 'limits.json');
const SOURCE = 'shared/limits.json';

/**
 * Reads and validates a limits file.
 * @returns {{ maxBodyBytes: number, source: string }}
 */
function loadLimits(file = LIMITS_FILE) {
  let doc;
  try {
    doc = JSON.parse(fs.readFileSync(file, 'utf8'));
  } catch (err) {
    throw new Error(`cannot load ${SOURCE}: ${err.message}`);
  }
  const max = doc && doc.default && doc.default.maxBodyBytes;
  if (!Number.isSafeInteger(max) || max <= 0) {
    throw new Error(`${SOURCE}: default.maxBodyBytes must be a positive integer`);
  }
  return Object.freeze({ maxBodyBytes: max, source: SOURCE });
}

let platformLimit = null;

// The body limit every service enforces. Read once per process; restart a
// service to pick up a change.
function platformBodyLimit() {
  if (!platformLimit) platformLimit = loadLimits();
  return platformLimit;
}

module.exports = { platformBodyLimit, loadLimits };
