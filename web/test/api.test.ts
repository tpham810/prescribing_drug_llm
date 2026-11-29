import assert from 'node:assert/strict';
import { test } from 'node:test';
import {
  type AskResponse,
  askQuestion,
  DEFAULT_MODEL,
  MODEL_OPTIONS,
} from '../src/api.ts';

const EMPTY_REPLY: AskResponse = {
  status: 'not_in_label',
  summary: '',
  claims: [],
  boxed_warnings: [],
  labels: [],
};

test('default model is qwen and options include qwen and gemini', () => {
  assert.equal(DEFAULT_MODEL, 'qwen');
  assert.deepEqual(
    MODEL_OPTIONS.map((o) => o.value),
    ['qwen', 'gemini'],
  );
});

test('askQuestion sends qwen as default model and forwards explicit gemini selection', async () => {
  const bodies: unknown[] = [];
  const originalFetch = globalThis.fetch;
  globalThis.fetch = (async (_url: string | URL | Request, init?: RequestInit) => {
    bodies.push(JSON.parse(String(init?.body ?? '{}')));
    return new Response(JSON.stringify(EMPTY_REPLY), {
      status: 200,
      headers: { 'Content-Type': 'application/json' },
    });
  }) as typeof fetch;

  try {
    await askQuestion('What is the apixaban dose?');
    await askQuestion('What is the apixaban dose?', 'gemini');
  } finally {
    globalThis.fetch = originalFetch;
  }

  assert.deepEqual(bodies, [
    { question: 'What is the apixaban dose?', model: 'qwen' },
    { question: 'What is the apixaban dose?', model: 'gemini' },
  ]);
});
