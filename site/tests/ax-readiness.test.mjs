import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';

const read = (rel) => readFileSync(new URL(`../${rel}`, import.meta.url), 'utf8');

test('robots.txt defines purpose-separated AI crawler policy and sitemap', () => {
  const robots = read('public/robots.txt');
  for (const token of [
    'https://egm.dev/llms.txt',
    'https://egm.dev/llms-full.txt',
    'User-agent: Googlebot',
    'User-agent: Bingbot',
    'User-agent: Applebot',
    'User-agent: OAI-SearchBot',
    'User-agent: Claude-SearchBot',
    'User-agent: PerplexityBot',
    'User-agent: meta-webindexer',
    'User-agent: ChatGPT-User',
    'User-agent: Claude-User',
    'User-agent: Perplexity-User',
    'User-agent: *',
    'Sitemap: https://egm.dev/sitemap-index.xml',
  ]) {
    assert.ok(robots.includes(token), `robots.txt missing ${token}`);
  }
  assert.ok(!/^Disallow:\s*\/$/m.test(robots), 'robots.txt must not block entire site');
});

test('Base.astro and docs Head.astro advertise Markdown and llms.txt discovery tags', () => {
  for (const file of ['src/layouts/Base.astro', 'src/components/docs/Head.astro']) {
    const src = read(file);
    assert.ok(src.includes('name="robots"'), `${file} missing robots meta`);
    assert.ok(src.includes('rel="describedby" href="/llms.txt"'), `${file} missing describedby`);
    assert.ok(src.includes('href="/llms.txt"'), `${file} missing llms.txt link`);
    assert.ok(src.includes('href="/llms-full.txt"'), `${file} missing llms-full.txt link`);
  }
});

test('index.astro emits connected Schema.org @graph with plugin.json version and multi-type entity', () => {
  const home = read('src/pages/index.astro');
  assert.ok(home.includes("import pluginMeta from '../../../plugin.json'"), 'index.astro must import plugin.json');
  assert.ok(home.includes("softwareVersion: pluginMeta.version"), 'index.astro must derive softwareVersion from plugin.json');
  assert.ok(home.includes("codeRepository: pluginMeta.repository"), 'index.astro must derive codeRepository from plugin.json');
  assert.ok(home.includes("'@type': ['SoftwareApplication', 'SoftwareSourceCode']"), 'index.astro must use multi-type entity');
  assert.ok(home.includes("set:html={JSON.stringify(structuredData).replace(/</g, '\\\\u003c')}"), 'index.astro must escape < in serialized structuredData');
  for (const token of [
    "'@id': 'https://egm.dev/#website'",
    "'@id': 'https://egm.dev/#webpage'",
    "'@id': 'https://egm.dev/#software'",
    "isPartOf: { '@id': 'https://egm.dev/#website' }",
    "about: { '@id': 'https://egm.dev/#software' }",
    "mainEntity: { '@id': 'https://egm.dev/#software' }",
    'isAccessibleForFree: true',
    "license: 'https://www.apache.org/licenses/LICENSE-2.0'",
  ]) {
    assert.ok(home.includes(token), `index.astro missing ${token}`);
  }
});

test('[...slug].md.ts prefixes every line of multi-line description blockquotes', () => {
  const route = read('src/pages/[...slug].md.ts');
  assert.ok(route.includes(".split(/\\r?\\n/)"), 'must split multi-line descriptions');
  assert.ok(route.includes("line.trim() ? `> ${line}` : '>'"), 'must prefix non-empty and blank lines');
});
