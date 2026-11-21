'use strict';

// Resolves request body limits for a service route. See README.md for the file
// formats. Resolution order, most specific first:
//
//   services/<service>/limits.json  routes["<METHOD> <path>"]
//   services/<service>/limits.json  default
//   shared/limits.json              default

const fs = require('node:fs');
const path = require('node:path');

const REPO_ROOT = path.resolve(__dirname, '..');
const SHARED_LIMITS = 'shared/limits.json';
const SERVICE_NAME = /^[a-z0-9][a-z0-9-]*$/;

function readJson(file, { optional = false } = {}) {
  let text;
  try {
    text = fs.readFileSync(file, 'utf8');
  } catch (err) {
    if (optional && err.code === 'ENOENT') return null;
    throw new Error(`cannot read ${file}: ${err.message}`);
  }
  try {
    return JSON.parse(text);
  } catch (err) {
    throw new Error(`${file} is not valid JSON: ${err.message}`);
  }
}

function limitBlock(value, where) {
  if (value === undefined) return null;
  if (!value || typeof value !== 'object' || Array.isArray(value)) {
    throw new Error(`${where} must be an object`);
  }
  const max = value.maxBodyBytes;
  if (max !== undefined && (!Number.isSafeInteger(max) || max <= 0)) {
    throw new Error(`${where}.maxBodyBytes must be a positive integer`);
  }
  return max === undefined ? null : max;
}

function createLimitResolver(rootDir = REPO_ROOT) {
  let sharedDefault = null;
  const services = new Map();

  function shared() {
    if (sharedDefault === null) {
      const doc = readJson(path.join(rootDir, SHARED_LIMITS));
      sharedDefault = limitBlock(doc && doc.default, `${SHARED_LIMITS} default`);
      if (sharedDefault === null) throw new Error(`${SHARED_LIMITS} must define default.maxBodyBytes`);
    }
    return sharedDefault;
  }

  function overrides(service) {
    if (!services.has(service)) {
      const rel = `services/${service}/limits.json`;
      const doc = readJson(path.join(rootDir, rel), { optional: true }) || {};
      const routes = new Map();
      for (const [route, block] of Object.entries(doc.routes || {})) {
        const max = limitBlock(block, `${rel} routes["${route}"]`);
        if (max !== null) routes.set(route, max);
      }
      services.set(service, { file: rel, serviceDefault: limitBlock(doc.default, `${rel} default`), routes });
    }
    return services.get(service);
  }

  /** @returns {{ maxBodyBytes: number, source: string }} */
  function resolveLimit(service, route) {
    if (!SERVICE_NAME.test(service)) throw new Error(`invalid service name: ${service}`);
    const own = overrides(service);
    if (own.routes.has(route)) return { maxBodyBytes: own.routes.get(route), source: own.file };
    if (own.serviceDefault !== null) return { maxBodyBytes: own.serviceDefault, source: own.file };
    return { maxBodyBytes: shared(), source: SHARED_LIMITS };
  }

  return { resolveLimit };
}

let defaultResolver = null;

function resolveLimit(service, route) {
  if (!defaultResolver) defaultResolver = createLimitResolver();
  return defaultResolver.resolveLimit(service, route);
}

module.exports = { resolveLimit, createLimitResolver };
