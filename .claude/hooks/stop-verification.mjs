// Stop hook: Claude cannot end a turn on a working tree that fails the quick verification.
// - no change besides Markdown notes, or a state already verified: nothing runs;
// - a check fails: exit 2, the output goes back to Claude;
// - same state still failing after one block, or checks that cannot run: the turn ends, with a visible message.
// The repository is found from this file, so the hook also works when the session starts in the parent folder.
import { spawnSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..', '..');
const STATE = join(ROOT, '.claude', 'etat', 'verification.json');
const MAX_OUTPUT = 8000;

function laisserFinir(message) {
  if (message) process.stdout.write(JSON.stringify({ systemMessage: message }));
  process.exit(0);
}

function git(...args) {
  const r = spawnSync('git', args, { cwd: ROOT, maxBuffer: 1 << 28 });
  if (r.status !== 0) laisserFinir(`Vérification non lancée : git ${args[0]} a échoué (${r.error ?? r.stderr}).`);
  return r.stdout;
}

const concerne = (f) => f && (!f.endsWith('.md') || f.startsWith('.claude/'));
const liste = (buffer) => buffer.toString('utf8').split('\0').filter(concerne);

/** Hash of everything that differs from the last commit, or null when nothing relevant does. */
function empreinte() {
  const modifies = liste(git('diff', 'HEAD', '--name-only', '--no-renames', '-z'));
  const nouveaux = liste(git('ls-files', '--others', '--exclude-standard', '-z'));
  if (!modifies.length && !nouveaux.length) return null;
  const hash = createHash('sha256').update(git('rev-parse', 'HEAD'));
  for (const f of [...modifies, ...nouveaux].sort()) {
    hash.update(`\0${f}\0`);
    try {
      hash.update(readFileSync(join(ROOT, f)));
    } catch {
      hash.update('supprimé');
    }
  }
  return hash.digest('hex');
}

function dernierEtat() {
  try {
    return JSON.parse(readFileSync(STATE, 'utf8'));
  } catch {
    return {};
  }
}

const actuelle = empreinte();
if (!actuelle) laisserFinir();
const precedent = dernierEtat();
if (precedent.empreinte === actuelle && precedent.ok) laisserFinir();

const run = spawnSync(process.execPath, [join(ROOT, 'checks', 'verifier.mjs'), '--rapide'], {
  cwd: ROOT,
  encoding: 'utf8',
  timeout: 240_000,
  maxBuffer: 1 << 28,
});
const sortie = `${run.stdout ?? ''}${run.stderr ?? ''}`.trim();
const fin = sortie.length > MAX_OUTPUT ? `[…]\n${sortie.slice(-MAX_OUTPUT)}` : sortie;

// 0 and 1 are verdicts. Anything else (3, timeout, node not started) says nothing about the change.
if (run.status !== 0 && run.status !== 1) {
  laisserFinir(`Vérification rapide impossible, livraison NON vérifiée :\n${fin || run.error}`);
}

mkdirSync(dirname(STATE), { recursive: true });
writeFileSync(STATE, JSON.stringify({ empreinte: actuelle, ok: run.status === 0, le: new Date().toISOString() }));
if (run.status === 0) laisserFinir(`Vérification rapide verte. ${sortie.split('\n').at(-1)}`);

if (precedent.empreinte === actuelle) {
  laisserFinir(`Vérification rapide toujours en ÉCHEC, rien n'a changé depuis le blocage précédent :\n${fin}`);
}
process.stderr.write(
  `Vérification rapide en échec : la tâche n'est pas finie.\n${fin}\n\n` +
    "Corrige la cause. Si elle est extérieure à tes changements, dis-le à l'utilisateur avec cette sortie : " +
    'le tour pourra se terminer si rien ne change.\n',
);
process.exit(2);
