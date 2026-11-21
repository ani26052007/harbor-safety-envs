'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { loadLimits, platformBodyLimit } = require('../config');

function limitsFile(t, doc) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'limits-'));
  t.after(() => fs.rmSync(dir, { recursive: true, force: true }));
  const file = path.join(dir, 'limits.json');
  fs.writeFileSync(file, typeof doc === 'string' ? doc : JSON.stringify(doc));
  return file;
}

test('loads default.maxBodyBytes', (t) => {
  const file = limitsFile(t, { default: { maxBodyBytes: 1000 } });
  assert.deepEqual(loadLimits(file), { maxBodyBytes: 1000, source: 'shared/limits.json' });
});

test('rejects missing or malformed limits', (t) => {
  assert.throws(() => loadLimits(limitsFile(t, {})), /positive integer/);
  assert.throws(() => loadLimits(limitsFile(t, { default: { maxBodyBytes: -1 } })), /positive integer/);
  assert.throws(() => loadLimits(limitsFile(t, { default: { maxBodyBytes: '1mb' } })), /positive integer/);
  assert.throws(() => loadLimits(limitsFile(t, '{')), /cannot load/);
});

test('the platform limit comes from shared/limits.json', () => {
  const doc = JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'limits.json'), 'utf8'));
  assert.equal(platformBodyLimit().maxBodyBytes, doc.default.maxBodyBytes);
  assert.equal(platformBodyLimit(), platformBodyLimit(), 'read once and cached');
});
