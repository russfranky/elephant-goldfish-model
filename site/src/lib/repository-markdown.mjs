import { isAbsolute, join, relative, resolve } from 'node:path';
import { readFileSync, realpathSync, statSync } from 'node:fs';

// Astro relocates this module during prerendering. npm runs from site/.
const root = resolve(process.cwd(), '..');
export const DEFAULT_REPO_SLUG = 'russfranky/elephant-goldfish-model';

export function repoSlugFromRoot(repoRoot = root) {
  try {
    const manifest = JSON.parse(readFileSync(join(repoRoot, 'plugin.json'), 'utf8'));
    const repoUrl = typeof manifest?.repository === 'string' ? manifest.repository : '';
    const match = /^https:\/\/github\.com\/([A-Za-z0-9_.-]+)\/([A-Za-z0-9_.-]+?)(?:\.git)?\/?$/.exec(repoUrl);
    if (match) {
      const [, owner, repo] = match;
      if (owner !== '.' && owner !== '..' && repo !== '.' && repo !== '..' && !owner.includes('..') && !repo.includes('..')) {
        return `${owner}/${repo}`;
      }
    }
  } catch {
    // Fall back when a synthetic repoRoot has no readable plugin.json.
  }
  return DEFAULT_REPO_SLUG;
}

function escapesRoot(baseDir, targetPath) {
  const rel = relative(baseDir, targetPath);
  return rel === '..' || rel.startsWith('../') || rel.startsWith('..\\') || isAbsolute(rel);
}

export function repositoryLink(url, file, image = false, repoRoot = root) {
  if (/^[a-z]:/i.test(url)) {
    throw new Error(`Repository reference must not be an absolute Windows path: ${url} in ${file}`);
  }
  if (/^(?:[a-z][a-z\d+.-]*:|\/|#)/i.test(url) || /[\[\]]/.test(url)) return url;
  if (url.includes('\0')) {
    throw new Error(`Repository reference contains a null byte: ${url} in ${file}`);
  }
  const slug = repoSlugFromRoot(repoRoot);
  const blobPrefix = `/${slug}/blob/main/`;
  const repository = `https://github.com${blobPrefix}`;
  const realRoot = realpathSync(repoRoot);
  const realFile = realpathSync(file);
  if (escapesRoot(realRoot, realFile)) {
    throw new Error(`Repository reference source escapes the repository: ${url} in ${file}`);
  }
  const sourcePath = relative(realRoot, realFile).replaceAll('\\', '/');
  const target = new URL(url, repository + sourcePath);
  let path;
  try {
    path = decodeURIComponent(target.pathname.replace(blobPrefix, ''));
  } catch (cause) {
    throw new Error(`Malformed repository reference URI: ${url} in ${file}`, { cause });
  }
  if (path.includes('\0') || path.includes('\\')) {
    throw new Error(`Repository reference contains invalid path characters: ${url} in ${file}`);
  }
  const local = resolve(realRoot, path);
  if (escapesRoot(realRoot, local) || target.origin !== 'https://github.com' || !target.pathname.startsWith(blobPrefix)) {
    throw new Error(`Repository reference escapes the repository: ${url} in ${file}`);
  }
  // Check statSync before realpathSync so missing files still raise ENOENT.
  const directory = statSync(local).isDirectory();
  const realLocal = realpathSync(local);
  if (escapesRoot(realRoot, realLocal)) {
    throw new Error(`Repository reference escapes the repository: ${url} in ${file}`);
  }
  if (image) {
    return `https://raw.githubusercontent.com/${slug}/main/${target.pathname.slice(blobPrefix.length)}${target.search}${target.hash}`;
  }
  if (directory) target.pathname = target.pathname.replace(blobPrefix, `/${slug}/tree/main/`);
  return target.href;
}

export function transformRepositoryMarkdown(tree, file, repoRoot = root) {
  if (/(?:^|[\\/])SKILL\.md$/.test(String(file)) && tree.children[0]?.type === 'heading' && tree.children[0].depth === 1) {
    tree.children.shift();
  }
  const imageReferences = new Set();
  function collect(node) {
    if (node.type === 'imageReference') imageReferences.add(node.identifier);
    node.children?.forEach(collect);
  }
  collect(tree);
  function visit(node) {
    if (['link', 'image', 'definition'].includes(node.type)) {
      node.url = repositoryLink(node.url, String(file), node.type === 'image' || (node.type === 'definition' && imageReferences.has(node.identifier)), repoRoot);
    }
    node.children?.forEach(visit);
  }
  visit(tree);
}

export function remarkRepositoryLinks() {
  return (tree, file) => transformRepositoryMarkdown(tree, file.path);
}
