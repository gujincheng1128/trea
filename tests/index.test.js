'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const { greeting } = require('../src/index.js');

test('greeting should contain trea', () => {
  assert.match(greeting, /trea/);
});
