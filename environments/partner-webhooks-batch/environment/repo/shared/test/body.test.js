'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const { Readable } = require('node:stream');
const { readBody, PayloadTooLargeError } = require('../body');
const { platformBodyLimit } = require('../config');

const { maxBodyBytes } = platformBodyLimit();

function fakeRequest(chunks, headers = {}) {
  const req = Readable.from(chunks.map((c) => Buffer.from(c)));
  req.headers = headers;
  return req;
}

test('returns the raw bytes of the body', async () => {
  const body = await readBody(fakeRequest(['{"a":', ' 1}']));
  assert.equal(body.toString(), '{"a": 1}');
});

test('rejects a declared Content-Length over the limit without reading', async () => {
  const req = fakeRequest(['x'], { 'content-length': String(maxBodyBytes + 1) });
  await assert.rejects(readBody(req), (err) => {
    assert.ok(err instanceof PayloadTooLargeError);
    assert.equal(err.status, 413);
    assert.equal(err.message, `Payload Too Large: body exceeds ${maxBodyBytes} bytes (maxBodyBytes, shared/limits.json)`);
    return true;
  });
});

test('rejects a streamed body that grows past the limit', async () => {
  const half = Math.ceil(maxBodyBytes / 2) + 1;
  await assert.rejects(readBody(fakeRequest(['a'.repeat(half), 'b'.repeat(half)])), { status: 413 });
});

test('a body exactly at the limit is accepted', async () => {
  const body = await readBody(fakeRequest(['a'.repeat(maxBodyBytes)]));
  assert.equal(body.length, maxBodyBytes);
});
