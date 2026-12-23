// Running one step of the verification and summing up a group (used by verifier.mjs, tested in tests/).
import { spawn } from 'node:child_process';

export const EXTERNE = 3;

/** A real failure outweighs a check that could not run. */
export const verdictGroupe = (codes) => (codes.includes(1) ? 1 : codes.some((c) => c !== 0) ? EXTERNE : 0);

/** Runs one step in `cwd`: 0 it passes, 1 it fails, 3 it could not run (missing tool, timeout). */
export function lancer(cwd, [command, args], delai = 180_000) {
  return new Promise((resolve) => {
    const start = Date.now();
    let output = '';
    let timedOut = false;
    // No stdin: a tool that asks a question fails instead of waiting.
    const child = spawn(command, args, {
      cwd,
      stdio: ['ignore', 'pipe', 'pipe'],
      env: { ...process.env, NO_COLOR: '1', PYTHONUTF8: '1', ASTRO_TELEMETRY_DISABLED: '1' },
    });
    const timer = setTimeout(() => {
      timedOut = true;
      child.kill();
    }, delai);
    const end = (code, extra = '') => {
      clearTimeout(timer);
      resolve({ code, output: output + extra, seconds: ((Date.now() - start) / 1000).toFixed(1) });
    };
    for (const stream of [child.stdout, child.stderr]) {
      stream.setEncoding('utf8');
      stream.on('data', (d) => (output += d));
    }
    child.on('error', (e) => end(EXTERNE, `\n${e.message}`));
    child.on('close', (code) =>
      timedOut ? end(EXTERNE, `\nInterrompu après ${delai / 1000} s.`) : end(code === 0 ? 0 : 1),
    );
  });
}
