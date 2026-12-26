// Copyright 2026 Google LLC
// SPDX-License-Identifier: Apache-2.0

import assert from 'node:assert/strict';
import { mkdirSync, mkdtempSync, realpathSync, rmSync, symlinkSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { basename, join } from 'node:path';
import test from 'node:test';

import { repositoryLink, transformRepositoryMarkdown } from '../src/lib/repository-markdown.mjs';

function withFixture(fn) {
  const base = realpathSync(mkdtempSync(join(tmpdir(), 'egm-repo-md-')));
  const repoRoot = join(base, 'repo');
  const repoAlias = join(base, 'repo-alias');
  const siblingDir = join(base, `${basename(repoRoot)}-sibling`);
  mkdirSync(join(repoRoot, 'docs', 'blob', 'main'), { recursive: true });
  mkdirSync(join(repoRoot, 'skills', 'demo'), { recursive: true });
  mkdirSync(join(repoRoot, 'site', 'public'), { recursive: true });
  mkdirSync(siblingDir, { recursive: true });

  writeFileSync(join(base, 'outside.md'), '# Outside\n');
  writeFileSync(join(siblingDir, 'secret.md'), '# Sibling\n');
  writeFileSync(join(repoRoot, 'docs', 'codex.md'), '# Codex\n');
  writeFileSync(join(repoRoot, 'docs', 'blob', 'main', 'img.png'), 'png');
  writeFileSync(join(repoRoot, 'skills', 'demo', '..notes.md'), '# Notes\n');
  writeFileSync(join(repoRoot, 'skills', 'demo', 'SKILL.md'), '# Demo\n');
  writeFileSync(join(repoRoot, 'site', 'public', 'favicon.svg'), '<svg/>\n');
  symlinkSync(repoRoot, repoAlias);
  symlinkSync(join(base, 'outside.md'), join(repoRoot, 'docs', 'escape-link.md'));
  symlinkSync(join(base, 'missing-outside.md'), join(repoRoot, 'docs', 'dangling-link.md'));

  try {
    fn({ base, repoRoot, repoAlias, siblingDir, source: join(repoRoot, 'skills', 'demo', 'SKILL.md') });
  } finally {
    rmSync(base, { recursive: true, force: true });
  }
}

test('resolves valid relative files, directories, anchors, images, and passthrough URLs', () => {
  withFixture(({ repoRoot, source }) => {
    assert.equal(
      repositoryLink('../../docs/codex.md', source, false, repoRoot),
      'https://github.com/russfranky/elephant-goldfish-model/blob/main/docs/codex.md',
    );
    assert.equal(
      repositoryLink('../../docs/codex.md#frag', source, false, repoRoot),
      'https://github.com/russfranky/elephant-goldfish-model/blob/main/docs/codex.md#frag',
    );
    assert.equal(
      repositoryLink('../../docs/', source, false, repoRoot),
      'https://github.com/russfranky/elephant-goldfish-model/tree/main/docs/',
    );
    assert.equal(
      repositoryLink('../../site/public/favicon.svg', source, true, repoRoot),
      'https://raw.githubusercontent.com/russfranky/elephant-goldfish-model/main/site/public/favicon.svg',
    );
    assert.equal(
      repositoryLink('../../docs/blob/main/img.png', source, true, repoRoot),
      'https://raw.githubusercontent.com/russfranky/elephant-goldfish-model/main/docs/blob/main/img.png',
    );
    for (const url of ['#section', '/guide', 'https://egm.dev', 'mailto:hi@example.com', '[RelativePath]#L1']) {
      assert.equal(repositoryLink(url, source, false, repoRoot), url);
    }
  });
});

test('reads custom GitHub repository slug from repoRoot plugin.json', () => {
  withFixture(({ repoRoot, source }) => {
    writeFileSync(
      join(repoRoot, 'plugin.json'),
      JSON.stringify({ repository: 'https://github.com/custom-org/custom-egm.git' }),
    );
    assert.equal(
      repositoryLink('../../docs/codex.md', source, false, repoRoot),
      'https://github.com/custom-org/custom-egm/blob/main/docs/codex.md',
    );
    assert.equal(
      repositoryLink('../../docs/', source, false, repoRoot),
      'https://github.com/custom-org/custom-egm/tree/main/docs/',
    );
    assert.equal(
      repositoryLink('../../site/public/favicon.svg', source, true, repoRoot),
      'https://raw.githubusercontent.com/custom-org/custom-egm/main/site/public/favicon.svg',
    );
  });
});

test('ignores malformed or traversal plugin.json repository slugs', () => {
  withFixture(({ repoRoot, source }) => {
    for (const badRepo of [
      'https://github.com/../evil',
      'https://github.com/./repo',
      'https://github.com/org/repo#frag',
      'https://github.com/org/repo?x=1',
      'https://github.com/a b/c d',
    ]) {
      writeFileSync(join(repoRoot, 'plugin.json'), JSON.stringify({ repository: badRepo }));
      assert.equal(
        repositoryLink('../../docs/codex.md', source, false, repoRoot),
        'https://github.com/russfranky/elephant-goldfish-model/blob/main/docs/codex.md',
      );
    }
  });
});

test('rejects Windows drive-letter absolute paths', () => {
  withFixture(({ repoRoot, source }) => {
    for (const winPath of ['C:/Windows/win.ini', 'c:\\temp\\secret.txt']) {
      assert.throws(
        () => repositoryLink(winPath, source, false, repoRoot),
        /Windows path/,
      );
    }
  });
});

test('handles symlinked repoRoot alias and symlinked source inside repoRoot', () => {
  withFixture(({ repoRoot, repoAlias, source }) => {
    assert.equal(
      repositoryLink('../../docs/codex.md', source, false, repoAlias),
      'https://github.com/russfranky/elephant-goldfish-model/blob/main/docs/codex.md',
    );
    assert.equal(
      repositoryLink('../../docs/codex.md', join(repoAlias, 'skills', 'demo', 'SKILL.md'), false, repoRoot),
      'https://github.com/russfranky/elephant-goldfish-model/blob/main/docs/codex.md',
    );
  });
});

test('allows valid filenames starting with double dots inside repoRoot', () => {
  withFixture(({ repoRoot, source }) => {
    assert.equal(
      repositoryLink('..notes.md', source, false, repoRoot),
      'https://github.com/russfranky/elephant-goldfish-model/blob/main/skills/demo/..notes.md',
    );
  });
});

test('rejects lexical, encoded, backslash, malformed URI, null-byte, and sibling-prefix escapes', () => {
  withFixture(({ repoRoot, source }) => {
    const siblingName = `${basename(repoRoot)}-sibling`;
    for (const bad of [
      '../../../outside.md',
      '../../%2e%2e/outside.md',
      '..\\..\\..\\outside.md',
      '..%5c..%5cdocs%5ccodex.md',
      'bad%ZZ.md',
      'docs/\0codex.md',
      `../../../${siblingName}/secret.md`,
    ]) {
      assert.throws(() => repositoryLink(bad, source, false, repoRoot), /escapes|invalid path|null byte|Malformed|Repository reference/);
    }
  });
});

test('rejects symlinks escaping repoRoot for links, images, and source files', () => {
  withFixture(({ base, repoRoot, source }) => {
    assert.throws(
      () => repositoryLink('../../docs/escape-link.md', source, false, repoRoot),
      /escapes/,
    );
    assert.throws(
      () => repositoryLink('../../docs/escape-link.md', source, true, repoRoot),
      /escapes/,
    );
    assert.throws(
      () => repositoryLink('codex.md', join(base, 'outside.md'), false, repoRoot),
      /escapes/,
    );
    assert.throws(
      () => repositoryLink('codex.md', join(repoRoot, 'docs', 'escape-link.md'), false, repoRoot),
      /escapes/,
    );
  });
});

test('raises ENOENT for missing target files and dangling symlinks', () => {
  withFixture(({ repoRoot, source }) => {
    assert.throws(() => repositoryLink('missing.md', source, false, repoRoot), /ENOENT/);
    assert.throws(() => repositoryLink('../../docs/dangling-link.md', source, false, repoRoot), /ENOENT/);
  });
});

test('transformRepositoryMarkdown rewrites links, images, and image definitions and strips SKILL.md H1', () => {
  withFixture(({ repoRoot, source }) => {
    const tree = {
      children: [
        { type: 'heading', depth: 1 },
        { type: 'paragraph', children: [{ type: 'link', url: '../../docs/codex.md' }] },
        { type: 'image', url: '../../site/public/favicon.svg' },
        { type: 'imageReference', identifier: 'mark' },
        { type: 'definition', identifier: 'mark', url: '../../site/public/favicon.svg' },
        { type: 'code', value: '[Untouched](missing.md)' },
      ],
    };
    transformRepositoryMarkdown(tree, source, repoRoot);
    assert.equal(tree.children.length, 5);
    assert.equal(
      tree.children[0].children[0].url,
      'https://github.com/russfranky/elephant-goldfish-model/blob/main/docs/codex.md',
    );
    assert.equal(
      tree.children[1].url,
      'https://raw.githubusercontent.com/russfranky/elephant-goldfish-model/main/site/public/favicon.svg',
    );
    assert.equal(
      tree.children[3].url,
      'https://raw.githubusercontent.com/russfranky/elephant-goldfish-model/main/site/public/favicon.svg',
    );
    assert.equal(tree.children[4].value, '[Untouched](missing.md)');
  });
});
