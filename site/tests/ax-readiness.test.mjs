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

test('index.astro emits connected Schema.org @graph with matching entity IDs', () => {
  const home = read('src/pages/index.astro');
  const match = home.match(/<script type="application\/ld\+json" is:inline>([\s\S]*?)<\/script>/);
  assert.ok(match, 'index.astro missing JSON-LD script');
  const graph = JSON.parse(match[1])['@graph'];
  assert.ok(Array.isArray(graph) && graph.length === 3);
  const byId = new Map(graph.map((n) => [n['@id'], n]));
  const website = byId.get('https://egm.dev/#website');
  const webpage = byId.get('https://egm.dev/#webpage');
  const software = byId.get('https://egm.dev/#software');
  assert.equal(website['@type'], 'WebSite');
  assert.equal(webpage['@type'], 'WebPage');
  assert.equal(software['@type'], 'SoftwareApplication');
  assert.equal(webpage.isPartOf['@id'], website['@id']);
  assert.equal(webpage.about['@id'], software['@id']);
  assert.equal(webpage.mainEntity['@id'], software['@id']);
  assert.equal(software.isAccessibleForFree, true);
  assert.equal(software.license, 'https://www.apache.org/licenses/LICENSE-2.0');
});
