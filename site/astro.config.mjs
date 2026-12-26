// @ts-check
import { defineConfig, fontProviders } from 'astro/config';
import starlight from '@astrojs/starlight';
import starlightLlmsTxt from 'starlight-llms-txt';
import { remarkRepositoryLinks } from './src/lib/repository-markdown.mjs';
import { unified } from '@astrojs/markdown-remark';


// Static landing site for https://egm.dev, deployed to GitHub Pages.
// Analytics and Cookie Notification Bar load only on canonical egm.dev when
// PUBLIC_GA_MEASUREMENT_ID is configured; forks and local builds make zero
// runtime requests to Google hosts.
export default defineConfig({
  site: 'https://egm.dev',
  output: 'static',
  trailingSlash: 'never',

  integrations: [starlight({
    title: 'Elephant-Goldfish Model',
    description: 'Develop ideas with context and review documents with fresh eyes.',
    favicon: '/favicon.svg',
    credits: false,
    expressiveCode: { defaultProps: { frame: 'none' }, styleOverrides: { borderRadius: '8px', borderColor: 'var(--md-sys-color-outline-variant)', codeBackground: 'var(--md-sys-color-surface-container-low)', frames: { shadowColor: 'transparent' } } },
    customCss: ['./src/styles/docs.css'],
    components: {
      Header: './src/components/docs/Header.astro',
      Head: './src/components/docs/Head.astro',
      PageTitle: './src/components/docs/PageTitle.astro',
      PageSidebar: './src/components/docs/PageSidebar.astro',
      ThemeSelect: './src/components/docs/ThemeSelect.astro',
      PageFrame: './src/components/docs/PageFrame.astro',
      Sidebar: './src/components/docs/Sidebar.astro',
      Pagination: './src/components/docs/Pagination.astro',
      MobileMenuToggle: './src/components/docs/MobileMenuToggle.astro',
    },
    sidebar: [
      { label: 'Guide', items: [
        { label: 'Overview', slug: 'guide' },
        { label: 'Install', slug: 'install' },
        { label: 'Getting started', slug: 'getting-started' },
        { label: 'Drafting and review', slug: 'workflow' },
      ] },
      { label: 'Skills', items: [
        { label: 'Overview', slug: 'skills' },
        { label: 'Brainstorm', slug: 'skills/egm-brainstorm' },
        { label: 'Draft', slug: 'skills/egm-draft' },
        { label: 'Review', slug: 'skills/egm-review' },
        { label: 'Resolve findings', slug: 'skills/egm-resolve' },
        { label: 'Lite', slug: 'skills/egm-lite' },
        { label: 'Custom review', slug: 'skills/egm-review-loop' },
        { label: 'Document a codebase', slug: 'skills/egm-bootstrap' },
        { label: 'Check for drift', slug: 'skills/egm-drift-report' },
      ] },
    ],
    plugins: [starlightLlmsTxt({
      details: 'The default draft and review workflow targets software designs. For other documents, configure reviewers and standards with /egm-review-loop. Humans check the findings and approve changes. Append .md to any documentation route (for example /guide.md or /skills/egm-review.md) to fetch clean Markdown directly.',
      customSets: [
        {
          label: 'Guide and setup',
          description: 'Overview, installation, getting started, and the drafting and review workflow',
          paths: ['guide', 'install', 'getting-started', 'workflow'],
        },
        {
          label: 'Skills reference',
          description: 'All eight EGM skills and when to run each one',
          paths: ['skills', 'skills/**'],
        },
      ],
      optionalLinks: [
        { label: 'Guide (Markdown)', url: 'https://egm.dev/guide.md', description: 'Introduction and starting points' },
        { label: 'Install (Markdown)', url: 'https://egm.dev/install.md', description: 'Host installation commands and limits' },
        { label: 'Getting started (Markdown)', url: 'https://egm.dev/getting-started.md', description: 'First project walkthrough' },
        { label: 'Drafting and review (Markdown)', url: 'https://egm.dev/workflow.md', description: 'Elephant, Goldfish, and human workflow roles' },
        { label: 'Skills overview (Markdown)', url: 'https://egm.dev/skills.md', description: 'Index of all eight skills' },
        { label: 'egm-bootstrap (Markdown)', url: 'https://egm.dev/skills/egm-bootstrap.md', description: 'Generate directory README contracts' },
        { label: 'egm-brainstorm (Markdown)', url: 'https://egm.dev/skills/egm-brainstorm.md', description: 'Explore an idea into concepts_brief.md' },
        { label: 'egm-draft (Markdown)', url: 'https://egm.dev/skills/egm-draft.md', description: 'Draft a design doc section by section' },
        { label: 'egm-drift-report (Markdown)', url: 'https://egm.dev/skills/egm-drift-report.md', description: 'Audit docs against live source code' },
        { label: 'egm-lite (Markdown)', url: 'https://egm.dev/skills/egm-lite.md', description: 'Fast-track small changes and bug fixes' },
        { label: 'egm-resolve (Markdown)', url: 'https://egm.dev/skills/egm-resolve.md', description: 'Adjudicate review findings with human gates' },
        { label: 'egm-review (Markdown)', url: 'https://egm.dev/skills/egm-review.md', description: 'Fixed five-stage software design review' },
        { label: 'egm-review-loop (Markdown)', url: 'https://egm.dev/skills/egm-review-loop.md', description: 'Configurable multi-agent review loop' },
        { label: 'Sitemap', url: 'https://egm.dev/sitemap-index.xml', description: 'XML sitemap for search crawlers' },
      ],
    })],
  })],

  markdown: { processor: unified({ remarkPlugins: [remarkRepositoryLinks] }) },

  redirects: {
    '/docs': '/guide',
    '/docs/getting-started': '/getting-started',
    '/docs/workflow': '/workflow',
    '/docs/skills': '/skills',
    ...Object.fromEntries(['bootstrap', 'brainstorm', 'draft', 'drift-report', 'lite', 'resolve', 'review', 'review-loop'].map(skill => [`/docs/skills/egm-${skill}`, `/skills/egm-${skill}`])),
  },

  fonts: [
    {
      // Google Sans Flex (OFL), self-hosted so the page never calls fonts.googleapis.com.
      provider: fontProviders.local(),
      name: 'Google Sans Flex',
      cssVariable: '--font-display',
      fallbacks: ['system-ui', 'sans-serif'],
      options: {
        variants: [
          {
            weight: '100 1000',
            style: 'normal',
            display: 'swap',
            src: ['./src/assets/fonts/google-sans-flex.woff2'],
          },
        ],
      },
    },
    {
      provider: fontProviders.local(),
      name: 'Google Sans Code',
      cssVariable: '--font-mono',
      fallbacks: ['ui-monospace', 'SFMono-Regular', 'Menlo', 'monospace'],
      options: {
        variants: [
          {
            weight: '300 800',
            style: 'normal',
            display: 'swap',
            src: ['./src/assets/fonts/google-sans-code.woff2'],
          },
        ],
      },
    },
  ],

  vite: {
    // Worktrees share dependencies, but each dev server needs its own cache.
    cacheDir: new URL('./.astro/vite', import.meta.url).pathname,
    build: {
      // Keep light-dark(), @layer, relative color syntax and @property untouched.
      // The gBreeze stylesheets rely on them and scoped color-scheme flips need
      // light-dark() to survive to the browser.
      cssTarget: 'esnext',
    },
  },

});
