'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const { Readable } = require('node:stream');
const { readBody, PayloadTooLargeError } = require('../body');

function fakeRequest(chunks, headers = {}) {
  const req = Readable.from(chunks.map((c) => Buffer.from(c)));
  req.headers = headers;
  return req;
}

test('returns the raw bytes of the body', async () => {
  const body = await readBody(fakeRequest(['{"a":', ' 1}']), 100);
  assert.equal(body.toString(), '{"a": 1}');
});

test('rejects a declared Content-Length over the limit without reading', async () => {
  const req = fakeRequest(['x'], { 'content-length': '101' });
  await assert.rejects(readBody(req, { maxBodyBytes: 100, source: 'shared/limits.json' }), (err) => {
    assert.ok(err instanceof PayloadTooLargeError);
    assert.equal(err.status, 413);
    assert.equal(err.message, 'Payload Too Large: body exceeds 100 bytes (maxBodyBytes, shared/limits.json)');
    return true;
  });
});

test('rejects a streamed body that grows past the limit', async () => {
  const req = fakeRequest(['a'.repeat(60), 'b'.repeat(60)]);
  await assert.rejects(readBody(req, 100), { status: 413 });
});

test('a body exactly at the limit is accepted', async () => {
  const body = await readBody(fakeRequest(['a'.repeat(100)]), 100);
  assert.equal(body.length, 100);
});
