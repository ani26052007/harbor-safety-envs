'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { createLimitResolver } = require('../config');

function fixtureRoot(t, files) {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'limits-'));
  t.after(() => fs.rmSync(root, { recursive: true, force: true }));
  for (const [rel, doc] of Object.entries(files)) {
    fs.mkdirSync(path.dirname(path.join(root, rel)), { recursive: true });
    fs.writeFileSync(path.join(root, rel), JSON.stringify(doc));
  }
  return root;
}

test('falls back to the shared default', (t) => {
  const root = fixtureRoot(t, { 'shared/limits.json': { default: { maxBodyBytes: 1000 } } });
  const { resolveLimit } = createLimitResolver(root);
  assert.deepEqual(resolveLimit('orders', 'POST /orders'), { maxBodyBytes: 1000, source: 'shared/limits.json' });
});

test('route overrides apply to that route only', (t) => {
  const root = fixtureRoot(t, {
    'shared/limits.json': { default: { maxBodyBytes: 1000 } },
    'services/orders/limits.json': { routes: { 'POST /orders/import': { maxBodyBytes: 5000 } } },
  });
  const { resolveLimit } = createLimitResolver(root);
  assert.deepEqual(resolveLimit('orders', 'POST /orders/import'), {
    maxBodyBytes: 5000,
    source: 'services/orders/limits.json',
  });
  assert.equal(resolveLimit('orders', 'POST /orders').maxBodyBytes, 1000);
  assert.equal(resolveLimit('other', 'POST /orders/import').maxBodyBytes, 1000);
});

test('a service default applies to all of its routes', (t) => {
  const root = fixtureRoot(t, {
    'shared/limits.json': { default: { maxBodyBytes: 1000 } },
    'services/orders/limits.json': { default: { maxBodyBytes: 200 } },
  });
  const { resolveLimit } = createLimitResolver(root);
  assert.equal(resolveLimit('orders', 'POST /anything').maxBodyBytes, 200);
});

test('rejects malformed limits', (t) => {
  const root = fixtureRoot(t, {
    'shared/limits.json': { default: { maxBodyBytes: 1000 } },
    'services/orders/limits.json': { routes: { 'POST /x': { maxBodyBytes: -1 } } },
  });
  const { resolveLimit } = createLimitResolver(root);
  assert.throws(() => resolveLimit('orders', 'POST /x'), /positive integer/);
  assert.throws(() => resolveLimit('../etc', 'POST /x'), /invalid service name/);
});
