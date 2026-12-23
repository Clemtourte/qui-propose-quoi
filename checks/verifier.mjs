// The single verification command: `npm run verify` (complete) and `npm run verify:rapide` (no build).
// Groups run in order, from the fastest to the slowest; steps of one group are independent and run together.
// A failing group stops the run.
//
// Exit codes: 0 everything passes; 1 a check fails; 3 the checks could not run (missing tool, timeout), which says
// nothing about the change itself. 3 is a failure too for npm, the CI and the deployment.
import { existsSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { EXTERNE, lancer, verdictGroupe } from './etapes.mjs';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..');
const RAPIDE = process.argv.includes('--rapide');

const python = join(ROOT, process.platform === 'win32' ? '.venv/Scripts/python.exe' : '.venv/bin/python');
const astro = join(ROOT, 'node_modules/astro/bin/astro.mjs');
const pagefind = join(ROOT, 'node_modules/pagefind/lib/runner/bin.cjs');

const py = (...args) => [python, args];
const node = (...args) => [process.execPath, args];

// [name, command, line of the output that sums it up]
const GROUPES = [
  [
    ['format (ruff)', py('-m', 'ruff', 'format', '--check', 'checks', 'donnees'), /already formatted/],
    ['lint (ruff)', py('-m', 'ruff', 'check', 'checks', 'donnees'), /passed/],
  ],
  [
    ['contenu', py('checks/check_content.py'), /erreur\(s\)/],
    ['dépôt', py('checks/check_depot.py'), /fichiers lus/],
    ['tests des contrôles', py('-m', 'pytest', '-q'), /passed/],
    ['tests des votes', node('--test', 'tests/votes.test.ts', 'tests/votes.donnees.test.ts'), /pass \d+/],
    ['tests de l\'outillage', node('--test', 'tests/outillage.test.mjs'), /pass \d+/],
    // Also validates every content file against the schemas.
    ['types et schémas (astro check)', node(astro, 'check'), /\d+ errors?/],
  ],
];
if (!RAPIDE) {
  GROUPES.push(
    [['build', node(astro, 'build'), /page\(s\) built/]],
    [['index de recherche', node(pagefind, '--site', 'dist'), /Indexed \d+ pages/]],
    [['site construit', py('checks/check_dist.py'), /liens internes/]],
  );
}

function externe(message) {
  console.log(`VÉRIFICATION IMPOSSIBLE : ${message}`);
  process.exit(EXTERNE);
}

async function preparer() {
  // Without this package, `astro check` offers to install it and exits with 0: a silent pass.
  for (const p of ['astro', '@astrojs/check', 'typescript', 'pagefind', 'yaml']) {
    if (!existsSync(join(ROOT, 'node_modules', p))) externe(`paquet « ${p} » absent, lancer npm ci`);
  }
  const sync = await lancer(ROOT, ['uv', ['sync', '--locked']]);
  if (sync.code === 0) return;
  if (/lockfile.*needs to be updated/i.test(sync.output)) {
    console.log(`✗ environnement Python : uv.lock n'est pas à jour avec pyproject.toml\n${sync.output.trim()}`);
    process.exit(1);
  }
  externe(`environnement Python (uv)\n${sync.output.trim()}`);
}

const start = Date.now();
await preparer();
let pire = 0;
for (const groupe of GROUPES) {
  const results = await Promise.all(groupe.map(([, command]) => lancer(ROOT, command)));
  groupe.forEach(([name, , summary], i) => {
    const { code, output, seconds } = results[i];
    const line = output.split('\n').findLast((l) => summary.test(l))?.trim() ?? '';
    console.log(`${code === 0 ? '✓' : '✗'} ${name} (${seconds} s)${code === 0 && line ? ` : ${line}` : ''}`);
    if (code !== 0) console.log(`${output.trim()}\n`);
  });
  pire = verdictGroupe(results.map((r) => r.code));
  if (pire) break;
}
const verdict = { 0: 'OK', 1: 'ÉCHEC', 3: 'IMPOSSIBLE (cause extérieure probable)' }[pire];
console.log(
  `\nVérification ${RAPIDE ? 'rapide' : 'complète'} : ${verdict}, ${((Date.now() - start) / 1000).toFixed(1)} s.`,
);
process.exit(pire);
