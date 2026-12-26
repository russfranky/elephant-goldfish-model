import assert from 'node:assert/strict';
import { readFile, readdir, access } from 'node:fs/promises';
import { repositoryLink, transformRepositoryMarkdown, remarkRepositoryLinks } from '../src/lib/repository-markdown.mjs';
import { createMarkdownProcessor } from '@astrojs/markdown-remark';
import { unified } from 'unified';
import remarkParse from 'remark-parse';
import remarkGfm from 'remark-gfm';
import remarkStringify from 'remark-stringify';

const originalFetch = globalThis.fetch;
try {
  const cases = [
    { ok: true, count: 11832, expected: 11832 },
    { ok: true, count: -1, expected: null },
    { ok: true, count: '11832', expected: null },
    { ok: false, count: 11832, expected: null },
    { error: true, expected: null },
  ];
  for (const [index, sample] of cases.entries()) {
    globalThis.fetch = async () => {
      if (sample.error) throw new Error('GitHub unavailable');
      return { ok: sample.ok, json: async () => ({ stargazers_count: sample.count }) };
    };
    const { githubStars } = await import(`../src/lib/github-stars.ts?test=${index}`);
    assert.equal(await githubStars, sample.expected);
  }
} finally {
  globalThis.fetch = originalFetch;
}

const source = new URL('../../skills/egm-draft/SKILL.md', import.meta.url).pathname;
assert.equal(repositoryLink('../../docs/codex.md', source), 'https://github.com/russfranky/elephant-goldfish-model/blob/main/docs/codex.md');
assert.equal(repositoryLink('references/design_doc.md', source), 'https://github.com/russfranky/elephant-goldfish-model/blob/main/skills/egm-draft/references/design_doc.md');
for (const url of ['#section', '/guide', 'https://egm.dev', 'mailto:hello@example.com']) assert.equal(repositoryLink(url, source), url);
assert.equal(repositoryLink('../../docs/codex.md#verification', source), 'https://github.com/russfranky/elephant-goldfish-model/blob/main/docs/codex.md#verification');
assert.equal(repositoryLink('../../docs/', source), 'https://github.com/russfranky/elephant-goldfish-model/tree/main/docs/');
assert.equal(repositoryLink('../../site/public/favicon.svg', source, true), 'https://raw.githubusercontent.com/russfranky/elephant-goldfish-model/main/site/public/favicon.svg');
assert.equal(repositoryLink('[RelativePath]#L1', source), '[RelativePath]#L1');
assert.throws(() => repositoryLink('../../../outside.md', source), /escapes/);
assert.throws(() => repositoryLink('missing-file.md', source), /ENOENT/);
const imageTree = { children: [
  { type: 'image', url: '../../site/public/favicon.svg' },
  { type: 'imageReference', identifier: 'mark' },
  { type: 'definition', identifier: 'mark', url: '../../site/public/favicon.svg' },
] };
transformRepositoryMarkdown(imageTree, source);
for (const node of [imageTree.children[0], imageTree.children[2]]) {
  assert.equal(node.url, 'https://raw.githubusercontent.com/russfranky/elephant-goldfish-model/main/site/public/favicon.svg');
}
const tree = { children: [{ type: 'heading', depth: 1 }, { type: 'paragraph', children: [{ type: 'link', url: '../../docs/codex.md' }] }, { type: 'code', value: '[Example](./example.md)' }] };
transformRepositoryMarkdown(tree, source);
assert.equal(tree.children.length, 2);
assert.equal(tree.children[0].children[0].url, 'https://github.com/russfranky/elephant-goldfish-model/blob/main/docs/codex.md');
assert.equal(tree.children[1].value, '[Example](./example.md)');

const fixture = '[Guide](../../docs/codex.md#verification)\n\n[Folder](../../docs/)\n\n![Inline](../../site/public/favicon.svg)\n\n![Reference][mark]\n\n[mark]: ../../site/public/favicon.svg';
const htmlProcessor = await createMarkdownProcessor({ remarkPlugins: [remarkRepositoryLinks] });
const rendered = await htmlProcessor.render(fixture, { fileURL: new URL(`file://${source}`) });
const markdownProcessor = unified().use(remarkParse).use(remarkGfm).use(remarkStringify);
const fixtureTree = markdownProcessor.parse(fixture);
transformRepositoryMarkdown(fixtureTree, source);
const exported = markdownProcessor.stringify(fixtureTree);
for (const output of [rendered.code, exported]) {
  assert.ok(output.includes('https://github.com/russfranky/elephant-goldfish-model/blob/main/docs/codex.md#verification'));
  assert.ok(output.includes('https://github.com/russfranky/elephant-goldfish-model/tree/main/docs/'));
  assert.ok(output.includes('https://raw.githubusercontent.com/russfranky/elephant-goldfish-model/main/site/public/favicon.svg'));
  assert.ok(!output.includes('blob/main/site/public/favicon.svg'));
}

const pages = ['install', 'guide', 'getting-started', 'workflow', 'skills', 'skills/egm-bootstrap', 'skills/egm-brainstorm', 'skills/egm-draft', 'skills/egm-drift-report', 'skills/egm-lite', 'skills/egm-resolve', 'skills/egm-review', 'skills/egm-review-loop'];
const skillNames = (await readdir(new URL('../../skills/', import.meta.url), { withFileTypes: true }))
  .filter(entry => entry.isDirectory()).map(entry => entry.name);
for (const name of skillNames) {
  assert.ok(pages.includes(`skills/${name}`), `${name}: skill page in the checked routes`);
  const page = await readFile(new URL(`../../docs/site/skills/${name}.md`, import.meta.url), 'utf8');
  assert.ok(page.includes(`skills/${name}/SKILL.md`), `${name}: link to its own SKILL.md`);
}
for (const page of pages) {
  const html = await readFile(new URL(`../dist/${page}/index.html`, import.meta.url), 'utf8');
  const markdown = await readFile(new URL(`../dist/${page}.md`, import.meta.url), 'utf8');
  assert.equal((html.match(/<h1\b/g) ?? []).length, 1, `${page}: one page title`);
  assert.ok(html.includes(`type="text/markdown" href="/${page}.md"`), `${page}: discoverable exact Markdown link`);
  assert.ok(markdown.startsWith('# '), `${page}: Markdown title`);
  assert.ok(!markdown.includes('<nav'), `${page}: no page chrome`);
  for (const [, asset] of html.matchAll(/(?:href|src)="(\/_astro\/[^"?#]+)"/g)) {
    await access(new URL(`../dist${asset}`, import.meta.url));
  }
}
const notFoundHtml = await readFile(new URL('../dist/404.html', import.meta.url), 'utf8');
assert.ok(!notFoundHtml.includes('name="robots"'), '404.html: must omit indexable robots meta');
assert.ok(!notFoundHtml.includes('/404.md'), '404.html: must omit /404.md alternate link');
for (const file of ['llms.txt', 'llms-full.txt', 'llms-small.txt', 'pagefind/pagefind.js']) await access(new URL(`../dist/${file}`, import.meta.url));
const redirects = [['docs', 'guide'], ['docs/getting-started', 'getting-started'], ['docs/workflow', 'workflow'], ['docs/skills', 'skills'],
  ...pages.filter(page => page.startsWith('skills/')).map(page => [`docs/${page}`, page])];
for (const [oldPath, target] of redirects) {
  const html = await readFile(new URL(`../dist/${oldPath}/index.html`, import.meta.url), 'utf8');
  assert.ok(html.includes(`content="0;url=/${target}"`), `${oldPath}: redirect target`);
}
const full = await readFile(new URL('../dist/llms-full.txt', import.meta.url), 'utf8');
assert.ok(full.includes('egm-review-loop'));
assert.ok(full.includes('Getting started'));

const pluginMeta = JSON.parse(await readFile(new URL('../../plugin.json', import.meta.url), 'utf8'));
const homeHtml = await readFile(new URL('../dist/index.html', import.meta.url), 'utf8');
assert.ok(homeHtml.includes('rel="describedby" href="/llms.txt"'), 'home: describedby llms.txt');
assert.ok(homeHtml.includes('type="text/markdown"'), 'home: alternate text/markdown');
assert.ok(homeHtml.includes('<meta name="robots"'), 'home: robots meta');
const ldMatch = homeHtml.match(/<script type="application\/ld\+json">([\s\S]*?)<\/script>/);
assert.ok(ldMatch, 'home: JSON-LD script present');
const ld = JSON.parse(ldMatch[1]);
assert.ok(Array.isArray(ld['@graph']), 'home: JSON-LD @graph array');
const byId = new Map(ld['@graph'].map(node => [node['@id'], node]));
for (const expectedId of ['https://egm.dev/#website', 'https://egm.dev/#webpage', 'https://egm.dev/#software']) {
  assert.ok(byId.has(expectedId), `home: JSON-LD missing ${expectedId}`);
}
const webpageNode = byId.get('https://egm.dev/#webpage');
assert.ok(webpageNode?.speakable?.cssSelector?.length >= 3, 'home: speakable selectors present');
const softwareNode = byId.get('https://egm.dev/#software');
assert.deepEqual(softwareNode['@type'], ['SoftwareApplication', 'SoftwareSourceCode'], 'home: multi-type software entity');
assert.equal(softwareNode.softwareVersion, pluginMeta.version, 'home: softwareVersion matches plugin.json');
assert.equal(softwareNode.codeRepository, pluginMeta.repository, 'home: codeRepository matches plugin.json');
assert.ok(homeHtml.includes('<h1'), 'home: speakable h1 present');
assert.ok(homeHtml.includes('class="lead"'), 'home: speakable .lead present');
assert.match(homeHtml, /<section\s[^>]*class="[^"]*\bexample\b[^"]*"[^>]*>[\s\S]*?<div\s[^>]*class="explanation"[^>]*>[\s\S]*?<p\b/, 'home: speakable .example .explanation p markup present');

const llmsTxt = await readFile(new URL('../dist/llms.txt', import.meta.url), 'utf8');
assert.ok(llmsTxt.includes('llms-small.txt'), 'llms.txt: llms-small.txt link');
assert.ok(llmsTxt.includes('llms-full.txt'), 'llms.txt: llms-full.txt link');
const customSetLinks = [...llmsTxt.matchAll(/https:\/\/egm\.dev\/(_llms-txt\/[^)\s]+\.txt)/g)].map(m => m[1]);
assert.ok(customSetLinks.length >= 2, 'llms.txt: at least 2 custom set links');
for (const rel of customSetLinks) {
  await access(new URL(`../dist/${rel}`, import.meta.url));
}
for (const name of skillNames) {
  assert.ok(llmsTxt.includes(`/skills/${name}.md`), `llms.txt: links /skills/${name}.md`);
}

const robotsTxt = await readFile(new URL('../dist/robots.txt', import.meta.url), 'utf8');
for (const agent of ['OAI-SearchBot', 'Claude-SearchBot', 'PerplexityBot', 'ChatGPT-User', 'Claude-User', 'Perplexity-User', 'User-agent: *', 'Sitemap:']) {
  assert.ok(robotsTxt.includes(agent), `robots.txt: missing ${agent}`);
}

console.log('Documentation routes, Markdown exports, repository links, llms.txt, robots.txt, JSON-LD and search index passed.');
