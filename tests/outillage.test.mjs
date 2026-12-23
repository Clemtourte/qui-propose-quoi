// The gates themselves: strict schemas, exit codes of the verification command and of the Stop hook.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { copyFileSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import { lancer, verdictGroupe } from '../checks/etapes.mjs';

const HOOK = '.claude/hooks/stop-verification.mjs';

/** Temporary folder holding a copy of `files`, removed after the test. */
function dossier(t, files) {
  const dir = mkdtempSync(join(tmpdir(), 'qpq-outillage-'));
  t.after(() => rmSync(dir, { recursive: true, force: true }));
  for (const f of files) {
    mkdirSync(join(dir, f, '..'), { recursive: true });
    copyFileSync(f, join(dir, f));
  }
  return dir;
}

test('schémas : une clé inconnue doit échouer, donc aucun objet permissif', () => {
  const schema = readFileSync('src/content.config.ts', 'utf8');
  assert.doesNotMatch(schema, /\.(object|looseObject|passthrough|catchall)\(/);
  assert.match(schema, /strictObject\(/);
});

test('verifier : outil absent → code 3, jamais 0', (t) => {
  const dir = dossier(t, ['checks/verifier.mjs', 'checks/etapes.mjs']);
  const r = spawnSync(process.execPath, [join(dir, 'checks/verifier.mjs'), '--rapide'], { encoding: 'utf8' });
  assert.equal(r.status, 3);
  assert.match(r.stdout, /VÉRIFICATION IMPOSSIBLE/);
});

test('étape : 0 si elle passe, 1 si elle échoue, 3 si elle ne peut pas tourner', async () => {
  const code = async (command, delai) => (await lancer('.', command, delai)).code;
  const js = (texte) => [process.execPath, ['-e', texte]];
  assert.equal(await code(js('')), 0);
  assert.equal(await code(js('process.exit(1)')), 1);
  assert.equal(await code(js('process.exit(127)')), 1);
  assert.equal(await code(['outil-inexistant', []]), 3);
  assert.equal(await code(js('setTimeout(() => {}, 20000)'), 300), 3);
});

test('groupe : un échec réel l’emporte, rien ne passe pour vert', () => {
  assert.equal(verdictGroupe([0, 0]), 0);
  assert.equal(verdictGroupe([0, 1, 3]), 1);
  assert.equal(verdictGroupe([0, 3]), 3);
});

test('Stop hook : bloque un échec, ne boucle pas, laisse finir si le contrôle est impossible', (t) => {
  const dir = dossier(t, [HOOK, '.gitignore']);
  // Read-only view of the real history: seen from an almost empty folder, every tracked file is a change.
  const env = { ...process.env, GIT_DIR: resolve('.git'), GIT_WORK_TREE: dir, GIT_OPTIONAL_LOCKS: '0' };
  const arret = (code) => {
    mkdirSync(join(dir, 'checks'), { recursive: true });
    if (code !== undefined) {
      writeFileSync(join(dir, 'checks/verifier.mjs'), `console.log('sortie du contrôle'); process.exit(${code});\n`);
    }
    return spawnSync(process.execPath, [join(dir, HOOK)], { env, encoding: 'utf8', input: '{}' });
  };

  const impossible = arret(3);
  assert.equal(impossible.status, 0);
  assert.match(JSON.parse(impossible.stdout).systemMessage, /NON vérifiée/);

  const echec = arret(1);
  assert.equal(echec.status, 2);
  assert.match(echec.stderr, /sortie du contrôle/);

  const encore = arret();
  assert.equal(encore.status, 0);
  assert.match(JSON.parse(encore.stdout).systemMessage, /toujours en ÉCHEC/);

  assert.match(JSON.parse(arret(0).stdout).systemMessage, /verte/);
  const dejaVert = arret();
  assert.equal(dejaVert.status, 0);
  assert.equal(dejaVert.stdout, '');
});
