// Checks the real data: every candidate gets a line on every core scrutin, and the labels match the careers.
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
    return [k, { mandats: (p.mandats ?? []).map(str), gouvernement: (p.gouvernement ?? []).map((x: any) => ({ premier_ministre: false, ...str(x) })), direction: (p.direction ?? []).map(str) } as Parcours];
  }),
);

const noyau = [...scrutins.values()].filter((s) => s.assemblee !== 'senat').sort((a, b) => a.date.localeCompare(b.date));
const etiquettes = (c: string) => noyau.map((s) => ligneVote(s, c, parcours.get(c)!, formations, scrutins).etiquette);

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
  assert.deepEqual(etiquettes('lisnard'), Array(22).fill('sans_groupe'));
});
