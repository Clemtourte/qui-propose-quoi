// Checks the real data: every candidate gets a line on every core scrutin and on the censure votes kept for them,
// and the labels match the careers.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readdirSync, readFileSync } from 'node:fs';
import { parse } from 'yaml';
import { ligneVote, type Formation, type Parcours, type Scrutin } from '../src/lib/votes.ts';

const lire = (dossier: string) =>
  new Map(
    readdirSync(`content/${dossier}`)
      .filter((f) => f.endsWith('.yaml'))
      .map((f) => {
        const id = f.replace(/\.yaml$/, '');
        return [id, { id, ...parse(readFileSync(`content/${dossier}/${f}`, 'utf8')) }] as const;
      }),
  );

const avecDefauts = (s: any): Scrutin => ({
  ...s,
  date: String(s.date),
  groupes: s.groupes.map((g: any) => ({ pour: 0, contre: 0, abstention: 0, non_votant: 0, ...g })),
  votes: Object.fromEntries(
    Object.entries(s.votes ?? {}).map(([k, v]: [string, any]) => [k, { delegation: 'non_documente', sources: [], ...v }]),
  ),
});
const scrutins = new Map([...lire('scrutins')].map(([k, v]) => [k, avecDefauts(v)]));
const formations = lire('formations') as unknown as Map<string, Formation>;
for (const f of formations.values()) f.groupes ??= [];
const parcours = new Map(
  [...lire('parcours')].map(([k, p]: [string, any]) => {
    const str = (x: any) => ({ ...x, debut: String(x.debut), fin: x.fin === undefined ? undefined : String(x.fin) });
    return [k, { mandats: (p.mandats ?? []).map(str), gouvernement: (p.gouvernement ?? []).map((x: any) => ({ premier_ministre: false, ...str(x) })), direction: (p.direction ?? []).map(str), appartenances: (p.appartenances ?? []).map(str) } as Parcours];
  }),
);

const chrono = (a: any, b: any) => a.date.localeCompare(b.date) || (a.numero ?? 0) - (b.numero ?? 0);
const rang = (r: string) => [...scrutins.values()].filter((s: any) => s.rang === r && s.assemblee !== 'senat').sort(chrono);
const noyau = rang('noyau');
const etiquettes = (c: string) => noyau.map((s) => ligneVote(s, c, parcours.get(c)!, formations, scrutins).etiquette);
// Censure and confidence votes kept for a candidate: the common ones, plus those naming them.
const censures = (c: string) =>
  rang('censure')
    .filter((s: any) => !s.candidats || s.candidats.includes(c))
    .map((s) => ligneVote(s, c, parcours.get(c)!, formations, scrutins).etiquette);

test('22 core scrutins outside the Senate', () => assert.equal(noyau.length, 22));

test('every candidate has a line on every core scrutin', () => {
  for (const c of parcours.keys()) assert.equal(etiquettes(c).length, 22, c);
});

test('Le Pen: own vote everywhere, one absence', () => {
  const e = etiquettes('le-pen');
  assert.equal(e.filter((x) => x === 'absent').length, 1);
  assert.equal(e.filter((x) => x === 'personnel').length, 21);
});

test('Attal: own vote as deputy, government in between', () => {
  assert.deepEqual(etiquettes('attal'), [
    'personnel', 'personnel', 'personnel', 'personnel', // 2017-2018
    ...Array(13).fill('gouvernement'), // February 2019 - March 2024
    ...Array(5).fill('personnel'), // 2025-2026
  ]);
});

test('Philippe: government, then nothing, then the Horizons group', () => {
  const e = etiquettes('philippe');
  assert.deepEqual(e.slice(0, 6), Array(6).fill('gouvernement'));
  assert.deepEqual(e.slice(6, 11), Array(5).fill('sans_role'));
  assert.deepEqual(e.slice(11), Array(11).fill('formation'));
});

test('Mélenchon: own vote until 2022, then the LFI group', () => {
  const e = etiquettes('melenchon');
  assert.deepEqual(e.slice(0, 11), Array(11).fill('personnel'));
  assert.deepEqual(e.slice(11), Array(11).fill('formation'));
});

test('Retailleau: Senate vote, minister, then the LR group between two seats', () => {
  const e = etiquettes('retailleau');
  assert.deepEqual(e.slice(0, 17), Array(17).fill('personnel'));
  assert.deepEqual(e.slice(17), ['gouvernement', 'gouvernement', 'formation', 'personnel', 'personnel']);
});

test('Zemmour, Glucksmann, Lisnard: party without a group', () => {
  assert.deepEqual(etiquettes('zemmour').slice(0, 11), Array(11).fill('sans_role'));
  assert.deepEqual(etiquettes('zemmour').slice(11), Array(11).fill('sans_groupe'));
  assert.deepEqual(etiquettes('glucksmann').slice(0, 4), Array(4).fill('sans_role'));
  assert.deepEqual(etiquettes('glucksmann').slice(4), Array(18).fill('sans_groupe'));
});

test('Lisnard: plain LR member, then also head of Nouvelle Énergie, then Nouvelle Énergie alone; never the LR votes', () => {
  const lignes = [...noyau, ...rang('censure').filter((s: any) => !s.candidats)].map((s) => ({
    date: s.date,
    l: ligneVote(s, 'lisnard', parcours.get('lisnard')!, formations, scrutins),
  }));
  assert.equal(lignes.length, 32);
  for (const { date, l } of lignes) {
    assert.equal(l.groupe, undefined, date);
    assert.equal(l.vote, undefined, date);
    assert.equal(l.etiquette, date < '2021-06-09' ? 'sans_role' : 'sans_groupe', date);
    assert.equal(l.appartenance?.formation, date <= '2026-03-31' ? 'lr' : undefined, date);
  }
});

test('sources of a line: the scrutin page, its Senate equivalent, the career period, nothing else', () => {
  for (const s of [...noyau, ...rang('censure')]) {
    for (const [c, p] of parcours) {
      if ((s as any).candidats && !(s as any).candidats.includes(c)) continue;
      const l = ligneVote(s, c, p, formations, scrutins);
      const parEtiquette = {
        personnel: [], absent: [], gouvernement: p.gouvernement, formation: p.direction,
        sans_groupe: [...p.direction, ...(p.appartenances ?? [])], sans_role: [...p.mandats, ...(p.appartenances ?? [])],
      };
      const periodes = parEtiquette[l.etiquette];
      const permises = new Set([
        s.sources[0],
        ...(l.vote ? [l.vote.scrutin.sources[0]] : []),
        ...periodes.filter((x) => x.debut <= s.date && (!x.fin || s.date <= x.fin)).flatMap((x) => x.sources),
      ]);
      assert.deepEqual(l.sources.filter((x) => !permises.has(x)), [], `${s.id} ${c}`);
      assert.equal(l.sources[0], s.sources[0]);
    }
  }
});

test('censures: 10 common votes, 7 more for Le Pen and for Mélenchon', () => {
  const communes = rang('censure').filter((s: any) => !s.candidats);
  assert.equal(communes.length, 10);
  for (const c of parcours.keys()) assert.equal(censures(c).length, c === 'le-pen' || c === 'melenchon' ? 17 : 10, c);
});

test('censures: labels by career', () => {
  const P = 'personnel', A = 'absent', G = 'gouvernement', F = 'formation', S = 'sans_groupe';
  // 2018-07-31, 2022-07-11, 2023-03-20 (x2), 2024-02-05, 2024-10-08, 2024-12-04, 2025-01-16, 2025-09-08, 2025-10-16
  assert.deepEqual(censures('attal'), [A, G, G, G, G, A, A, A, P, A]);
  assert.deepEqual(censures('philippe'), [G, ...Array(9).fill(F)]);
  // Senate group president until September 2024 (the Senate does not vote censures), minister, then party head.
  assert.deepEqual(censures('retailleau'), [F, F, F, F, F, G, G, G, G, F]);
  assert.deepEqual(censures('zemmour'), ['sans_role', ...Array(9).fill(S)]);
  assert.deepEqual(censures('glucksmann'), ['sans_role', ...Array(9).fill(S)]);
  assert.deepEqual(censures('lisnard'), ['sans_role', ...Array(9).fill(S)]);
  assert.deepEqual(censures('melenchon'), [P, P, P, P, ...Array(13).fill(F)]);
  const lp = censures('le-pen');
  assert.equal(lp.filter((x) => x === A).length, 4);
  assert.equal(lp.filter((x) => x === P).length, 13);
});
