// Boundary cases of the label derivation (run: npm run test:votes).
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { ligneVote, type Formation, type Parcours, type Scrutin } from '../src/lib/votes.ts';

const src = ['s'];
const g = (nom: string, pour = 0, chambre?: 'an' | 'senat') => ({ nom, chambre, membres: 10, pour, contre: 0, abstention: 0, non_votant: 0 });
const scrutin = (o: Partial<Scrutin> & Pick<Scrutin, 'id' | 'date' | 'legislature'>): Scrutin => ({
  assemblee: 'an',
  objet: 'ensemble',
  groupes: [g('Rassemblement National', 80), g('La France insoumise - Nouvelle Union Populaire écologique et sociale', 70), g('Droite Républicaine', 40)],
  votes: {},
  sources: ['an'],
  ...o,
});
const formations = new Map<string, Formation>([
  ['lfi', { id: 'lfi', nom: 'La France insoumise', sources: src, groupes: [{ assemblee: 'an', legislature: 16, nom: 'La France insoumise - Nouvelle Union Populaire écologique et sociale', sources: src }] }],
  ['horizons', { id: 'horizons', nom: 'Horizons', sources: src, groupes: [{ assemblee: 'an', legislature: 16, nom: 'Horizons et apparentés', sources: src }] }],
  ['lr', { id: 'lr', nom: 'Les Républicains', sources: src, groupes: [{ assemblee: 'an', legislature: 17, nom: 'Droite Républicaine', sources: src }] }],
  ['reconquete', { id: 'reconquete', nom: 'Reconquête', sources: src, groupes: [] }],
]);
const vide: Parcours = { mandats: [], gouvernement: [], direction: [] };
const aucun = new Map<string, Scrutin>();

test('Attal, juillet 2022 : au gouvernement, sans vote', () => {
  const p: Parcours = { ...vide, gouvernement: [{ intitule: 'Ministre délégué chargé des Comptes publics', gouvernement: 'Borne', premier_ministre: false, debut: '2022-07-04', fin: '2023-07-20', sources: src }] };
  const l = ligneVote(scrutin({ id: '16-81', date: '2022-07-21', legislature: 16 }), 'attal', p, formations, aucun);
  assert.equal(l.etiquette, 'gouvernement');
  assert.equal(l.poste?.intitule, 'Ministre délégué chargé des Comptes publics');
});

test('Retailleau, 12 novembre 2025 : ni ministre ni sénateur, vote de sa formation', () => {
  const p: Parcours = {
    mandats: [
      { assemblee: 'senat', intitule: 'Sénateur', debut: '2004-10-01', fin: '2024-10-21', sources: src },
      { assemblee: 'senat', intitule: 'Sénateur', debut: '2025-11-13', sources: src },
    ],
    gouvernement: [{ intitule: "Ministre de l'Intérieur", gouvernement: 'Bayrou', premier_ministre: false, debut: '2024-09-21', fin: '2025-10-12', sources: src }],
    direction: [{ type: 'chef_de_parti', intitule: 'Président des Républicains', formation: 'lr', debut: '2025-05-18', sources: src }],
  };
  const l = ligneVote(scrutin({ id: '17-3684', date: '2025-11-12', legislature: 17 }), 'retailleau', p, formations, aucun);
  assert.equal(l.etiquette, 'formation');
  assert.equal(l.groupe?.nom, 'Droite Républicaine');
  // The next day he is a senator again: an Assemblée vote then needs a decision on the Senate equivalent.
  assert.throws(() => ligneVote(scrutin({ id: '17-x', date: '2025-11-20', legislature: 17 }), 'retailleau', p, formations, aucun), /equivalent_senat/);
  const l2 = ligneVote(scrutin({ id: '17-y', date: '2025-11-20', legislature: 17, equivalent_senat: null }), 'retailleau', p, formations, aucun);
  assert.equal(l2.etiquette, 'formation');
});

test('Retailleau sénateur : son vote au Sénat sur le même texte', () => {
  const p: Parcours = { ...vide, mandats: [{ assemblee: 'senat', intitule: 'Sénateur', debut: '2004-10-01', fin: '2024-10-21', sources: src }] };
  const sen = scrutin({ id: 'senat-2023-109', assemblee: 'senat', date: '2023-12-19', legislature: 2023, votes: { retailleau: { position: 'pour', delegation: 'non_documente', sources: [] } } });
  const l = ligneVote(scrutin({ id: '16-3213', date: '2023-12-19', legislature: 16, equivalent_senat: sen.id }), 'retailleau', p, formations, new Map([[sen.id, sen]]));
  assert.equal(l.etiquette, 'personnel');
  assert.equal(l.vote?.scrutin.id, 'senat-2023-109');
});

test('Philippe, juin 2021 : ni mandat, ni poste, Horizons pas encore créé', () => {
  const p: Parcours = {
    ...vide,
    gouvernement: [{ intitule: 'Premier ministre', gouvernement: 'Philippe II', premier_ministre: true, debut: '2017-06-21', fin: '2020-07-03', sources: src }],
    direction: [{ type: 'chef_de_parti', intitule: "Président d'Horizons", formation: 'horizons', debut: '2021-10-09', sources: src }],
  };
  assert.equal(ligneVote(scrutin({ id: '15-3855', date: '2021-06-29', legislature: 15 }), 'philippe', p, formations, aucun).etiquette, 'sans_role');
});

test('Mélenchon, 16e législature : fondateur de LFI, vote du groupe LFI', () => {
  const p: Parcours = { ...vide, direction: [{ type: 'fondateur', intitule: 'Fondateur de La France insoumise', formation: 'lfi', debut: '2016-02-10', sources: src }] };
  const l = ligneVote(scrutin({ id: '16-3213', date: '2023-12-19', legislature: 16 }), 'melenchon', p, formations, aucun);
  assert.equal(l.etiquette, 'formation');
  assert.equal(l.groupe?.pour, 70);
});

test('Le Pen, 15e législature : non inscrite, vote personnel ; absente sans ligne : erreur', () => {
  const p: Parcours = { ...vide, mandats: [{ assemblee: 'an', intitule: 'Députée du Pas-de-Calais', debut: '2017-06-21', sources: src }] };
  const s = scrutin({ id: '15-119', date: '2017-08-09', legislature: 15, votes: { 'le-pen': { position: 'abstention', groupe: 'Députés non inscrits', delegation: 'non_documente', sources: [] } } });
  assert.equal(ligneVote(s, 'le-pen', p, formations, aucun).etiquette, 'personnel');
  assert.throws(() => ligneVote(scrutin({ id: '15-x', date: '2018-01-01', legislature: 15 }), 'le-pen', p, formations, aucun), /siégeait/);
});

test('Simple membre de LR : son appartenance, jamais les votes du groupe', () => {
  const p: Parcours = { ...vide, appartenances: [{ intitule: 'Membre des Républicains', formation: 'lr', debut: '2016-08-13', fin: '2026-03-31', sources: ['adhesion'] }] };
  const l = ligneVote(scrutin({ id: '17-1', date: '2025-01-01', legislature: 17, sources: ['page', 'article'] }), 'x', p, formations, aucun);
  assert.equal(l.etiquette, 'sans_role');
  assert.equal(l.groupe, undefined);
  assert.equal(l.appartenance?.intitule, 'Membre des Républicains');
  assert.deepEqual(l.sources, ['page', 'adhesion']);
  assert.equal(ligneVote(scrutin({ id: '17-2', date: '2026-04-01', legislature: 17 }), 'x', p, formations, aucun).appartenance, undefined);
});

test('Zemmour : parti sans groupe ; surcharge justifiée', () => {
  const p: Parcours = { ...vide, direction: [{ type: 'chef_de_parti', intitule: 'Président de Reconquête', formation: 'reconquete', debut: '2021-12-05', sources: src }] };
  assert.equal(ligneVote(scrutin({ id: '16-1', date: '2023-01-01', legislature: 16 }), 'zemmour', p, formations, aucun).etiquette, 'sans_groupe');
  assert.equal(ligneVote(scrutin({ id: '15-1', date: '2020-01-01', legislature: 15 }), 'zemmour', p, formations, aucun).etiquette, 'sans_role');
  const s = scrutin({ id: '16-2', date: '2023-01-01', legislature: 16, votes: { zemmour: { etiquette: 'sans_role', justification: 'Raison écrite', delegation: 'non_documente', sources: [] } } });
  const l = ligneVote(s, 'zemmour', p, formations, aucun);
  assert.equal(l.etiquette, 'sans_role');
  assert.equal(l.surchargee, true);
});
