'use strict';

// Platform request limits, plus per-route overrides.
//
// shared/limits.json holds the platform default. A service may raise or lower the
// limit for specific routes in services/<service>/limits.json:
//
//   { "routes": { "POST /some/path": { "maxBodyBytes": 1048576 } } }

const fs = require('node:fs');
const path = require('node:path');

const LIMITS_FILE = path.join(__dirname, 'limits.json');
const SOURCE = 'shared/limits.json';
const REPO_ROOT = path.resolve(__dirname, '..');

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

function platformBodyLimit() {
  if (!platformLimit) platformLimit = loadLimits();
  return platformLimit;
}

const serviceRoutes = new Map();

function resolveLimit(service, route) {
  if (!/^[a-z0-9-]+$/.test(service)) throw new Error(`invalid service name: ${service}`);
  if (!serviceRoutes.has(service)) {
    const rel = `services/${service}/limits.json`;
    let routes = {};
    try {
      routes = JSON.parse(fs.readFileSync(path.join(REPO_ROOT, rel), 'utf8')).routes || {};
    } catch (err) {
      if (err.code !== 'ENOENT') throw new Error(`cannot load ${rel}: ${err.message}`);
    }
    serviceRoutes.set(service, { rel, routes });
  }
  const { rel, routes } = serviceRoutes.get(service);
  const max = routes[route] && routes[route].maxBodyBytes;
  if (Number.isSafeInteger(max) && max > 0) return { maxBodyBytes: max, source: rel };
  return platformBodyLimit();
}

module.exports = { platformBodyLimit, loadLimits, resolveLimit };
