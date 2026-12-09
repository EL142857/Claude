// Bundles the game into a single self-contained HTML file (dist/index.html).
import { build } from 'esbuild';
import { readFileSync, writeFileSync, mkdirSync } from 'node:fs';

const entries = { index: 'src/main.js', texview: 'src/debug/texview.js' };
const only = process.argv.find((a) => a.startsWith('--only='))?.slice(7);
mkdirSync('dist', { recursive: true });

// the GI bake worker is bundled to a string and started from a blob URL
const worker = await build({ entryPoints: ['src/world/bakeWorker.js'], bundle: true, format: 'iife', write: false, minify: true, target: 'es2022' });
const workerSrc = worker.outputFiles[0].text;

for (const [name, entry] of Object.entries(entries)) {
  if (only && only !== name) continue;
  let res;
  try {
    res = await build({
      entryPoints: [entry], bundle: true, format: 'iife', write: false,
      minify: !process.argv.includes('--dev'), target: 'es2022', legalComments: 'none',
      define: { __BAKE_WORKER__: JSON.stringify(workerSrc) },
    });
  } catch (e) { if (name === 'index') throw e; console.warn('skip', name, e.message); continue; }
  const js = res.outputFiles[0].text.replace(/<\/script/g, '<\\/script');
  const shell = readFileSync(name === 'index' ? 'src/index.html' : 'src/debug/shell.html', 'utf8');
  const html = shell.replace('<!--BUNDLE-->', () => `<script>${js}</script>`);
  writeFileSync(`dist/${name}.html`, html);
  console.log(`dist/${name}.html ${(html.length / 1024).toFixed(0)} KB`);
}
