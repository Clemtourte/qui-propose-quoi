import { getCollection, type CollectionEntry } from 'astro:content';
import { getVotes, sourcesParcours } from './votes-data';

// Demo content is visible in dev and on preview deployments (PUBLIC_SHOW_DEMO=true),
// never in the production build.
export const showDemo = import.meta.env.DEV || import.meta.env.PUBLIC_SHOW_DEMO === 'true';

/** French typography: no line break inside « », before ; : ! ? % € or between a number and its unit. */
export function typo(s: string): string {
  return s
    .replace(/« /g, '« ')
    .replace(/ »/g, ' »')
    .replace(/ ([;:!?%€])/g, ' $1')
    .replace(/(\d) (Md€|milliards|millions|ans|mois)/g, '$1 $2');
}

/** Drops placeholder items (demo: true) outside dev and preview builds. */
export function visible<T extends { demo?: boolean }>(items: T[]): T[] {
  return items.filter((i) => showDemo || !i.demo);
}

/** Anchor of a measure card on a theme page ("attal/ecologie-x" -> "mesure-attal-ecologie-x"). */
export const entryAnchor = (entryId: string) => `mesure-${entryId.replace(/\//g, '-')}`;

const frCollator = new Intl.Collator('fr', { sensitivity: 'base' });

async function allCandidats() {
  const all = await getCollection('candidats', ({ data }) => showDemo || !data.demo);
  return all.sort((a, b) => frCollator.compare(a.data.nom, b.data.nom));
}

/** The candidates followed in full, in alphabetical order by last name — never by poll score. */
export async function getCandidats() {
  return (await allCandidats()).filter((c) => c.data.fiche === 'complete');
}

/** Other declared candidates with a short profile: kept out of theme pages and comparisons. */
export async function getCandidatsCourts() {
  return (await allCandidats()).filter((c) => c.data.fiche === 'courte');
}

export async function getThemes() {
  return (await getCollection('themes')).sort((a, b) => a.data.ordre - b.data.ordre);
}

/** Most recent check of the data: latest verification date of a page or consultation date of a source. */
export async function derniereMiseAJour(): Promise<string> {
  const candidats = await allCandidats();
  const themes = await getThemes();
  const sources = await getCollection('sources', ({ id }) => showDemo || !id.startsWith('exemple-'));
  const dates = [
    ...candidats.map((c) => c.data.derniere_verification),
    ...themes.map((t) => t.data.derniere_verification),
    ...sources.map((s) => s.data.date_consultation),
  ].filter((d): d is string => !!d);
  return dates.sort().at(-1)!;
}

/** Label of a theme card that documents earlier statements only (synthesis `statut: sans_position_2027`). */
export const SANS_POSITION_2027 = 'Pas de position 2027 publiée';

/** A summary that states a 2027 campaign position (counted in the coverage), as opposed to a documented card. */
export const estPosition2027 = (s: CollectionEntry<'syntheses'> | undefined) => !!s && s.data.statut !== 'sans_position_2027';

export type Couverture = { positions: number; documentees: number };

/**
 * Per theme: candidates with a 2027 campaign position, and cards documenting earlier statements only.
 * Home page, theme list and theme page all read this, so they tell the same story.
 */
export async function getCouverture(
  themes: CollectionEntry<'themes'>[],
  candidats: CollectionEntry<'candidats'>[],
): Promise<Record<string, Couverture>> {
  const ids = new Set(candidats.map((c) => c.id));
  const syntheses = await getCollection('syntheses', ({ data }) => ids.has(data.candidat.id));
  return Object.fromEntries(
    themes.map((t) => {
      const surTheme = syntheses.filter((x) => x.data.theme.id === t.id);
      const positions = surTheme.filter((s) => estPosition2027(s)).length;
      return [t.id, { positions, documentees: surTheme.length - positions }];
    }),
  );
}

/** « 7 / 8 positions de campagne + 1 carte documentée », or « 8 / 8 candidats » when every card is a position. */
export function libelleCouverture(c: Couverture, total: number): string {
  const sur = total ? ` / ${total}` : '';
  if (!c.documentees) return `${c.positions}${sur} candidats`;
  const cartes = c.documentees > 1 ? `${c.documentees} cartes documentées` : '1 carte documentée';
  return `${c.positions}${sur} positions de campagne + ${cartes}`;
}

/** Why a candidate x theme cell is empty. Three cases a reader must be able to tell apart. */
export const ABSENCE_LABELS = {
  non_trouve: 'Pas de position publique trouvée',
  programme_attendu: 'Programme pas encore publié',
  pas_cherche: 'Pas encore cherché',
} as const;

/** Wording for a question left unanswered by a candidate who has a summary on the theme. */
export const SANS_REPONSE = 'Pas de position publique trouvée sur ce point';

/** Empty-cell status of a candidate on a theme: the declared record, else "pas encore cherché". */
export function absenceSur(candidat: CollectionEntry<'candidats'>, themeId: string) {
  const a = candidat.data.absences[themeId];
  const statut = a?.statut ?? 'pas_cherche';
  // « Programme pas encore publié, vérifié le … » rather than an undated mention, when the programme state is recorded.
  const verifie = candidat.data.programme_statut?.verifie_le;
  const label =
    statut === 'programme_attendu' && verifie
      ? `${ABSENCE_LABELS[statut]}, vérifié le ${formatDate(verifie)}`
      : ABSENCE_LABELS[statut];
  return { statut, label, note: a?.note, sources: a?.sources ?? [] };
}

const MONTHS = [
  'janvier', 'février', 'mars', 'avril', 'mai', 'juin',
  'juillet', 'août', 'septembre', 'octobre', 'novembre', 'décembre',
];

/** "2026-05-22" → "22 mai 2026", "2024-09" → "septembre 2024", "2024" → "2024". */
export function formatDate(date: string): string {
  const [y, m, d] = date.split('-');
  if (!m) return y;
  const month = MONTHS[Number(m) - 1];
  if (!d) return `${month} ${y}`;
  const day = Number(d) === 1 ? '1er' : String(Number(d));
  return `${day} ${month} ${y}`;
}

export const NATURE_LABELS = {
  fait: 'Fait',
  position: 'Position',
  // Someone else's assessment, always named. Not called "jugement" to avoid confusion with court rulings.
  jugement: 'Opinion',
} as const;

/** Finer labels for declared positions that are statements, not programme measures (entry field `etiquette`). */
export const ETIQUETTE_LABELS = {
  declaration: 'Déclaration',
  declaration_ancienne: 'Déclaration ancienne',
  declaration_campagne: 'Déclaration de campagne',
  position_ancienne: 'Position ancienne',
} as const;

/** Labels of an answer in the tables (synthesis field `releves`). Only the first one counts in the column's « x / 8 ». */
const RELEVE_LABELS = { programme_2027: 'Position officielle 2027', ...ETIQUETTE_LABELS } as const;

type Releve = CollectionEntry<'syntheses'>['data']['releves'][string];

/** « Déclaration ancienne · 27 juin 2018 », or « Rien trouvé au 25 décembre 2026 » for a dated absence. */
export const libelleReleve = (r: Releve) =>
  r.etiquette === 'absence'
    ? `Rien trouvé au ${formatDate(r.recherche_le)}`
    : `${RELEVE_LABELS[r.etiquette]} · ${r.rapportee ? 'rapportée le ' : ''}${formatDate(r.date!)}`;

/** Official 2027 positions on one question; null when the question has not been through the dated search. */
export function compteOfficiel(parCandidat: CandidatTheme[], question: string): number | null {
  const releves = parCandidat.map((x) => x.synthese?.data.releves[question]);
  return releves.some(Boolean) ? releves.filter((r) => r?.etiquette === 'programme_2027').length : null;
}

/** What became of an untested promise in the 2027 campaign (entry field `sort_2027`). */
export const SORT_PROMESSE_LABELS = {
  reprise: 'reprise',
  modifiee: 'modifiée',
  abandonnee: 'abandonnée',
  non_documente: 'non documenté',
  sans_objet: 'sans objet, mesure prise depuis',
} as const;

/** Outcome of a promise its author was in a position to carry out (entry field `statut`). */
export const STATUT_PROMESSE_LABELS = {
  tenue: 'tenue',
  partiellement_tenue: 'partiellement tenue',
  non_tenue: 'non tenue',
  abandonnee: 'abandonnée en cours de mandat',
} as const;

/** Shown above the untested promises, so their fate is not read as a record in office. */
export const PROMESSES_NON_TESTEES =
  "Faites lors d'une campagne perdue : leur auteur n'a pas été en position de les appliquer. Elles ne sont donc ni « tenues » ni « non tenues » ; on indique ce qu'elles deviennent pour 2027.";

/**
 * Past record and promises, in the order and under the headings used everywhere they are shown. A vote, an
 * announcement or a statement is not a decision: it goes last, under its own heading.
 */
export function groupesBilan(entrees: CollectionEntry<'entrees'>[]) {
  const promesse = (type: string) => (e: CollectionEntry<'entrees'>) =>
    e.data.rubrique === 'promesse' && e.data.type_promesse === type;
  const acte = (type: string) => (e: CollectionEntry<'entrees'>) => e.data.rubrique === 'bilan' && e.data.type_bilan === type;
  const groupes = [
    { id: 'testees', titre: 'Promesses testées en fonction', garde: promesse('testee') },
    { id: 'non_testees', titre: 'Promesses de campagne non testées', garde: promesse('non_testee') },
    { id: 'decisions', titre: 'Décisions prises en fonction', garde: acte('decision') },
    { id: 'gestion_locale', titre: 'Gestion locale', garde: acte('gestion_locale') },
  ].map(({ garde, ...g }) => ({ ...g, entrees: entrees.filter(garde) }));
  // Whatever fits no group is still shown.
  const classees = new Set(groupes.flatMap((g) => g.entrees));
  return [
    ...groupes,
    { id: 'autres', titre: 'Autres éléments de bilan', entrees: entrees.filter((e) => !classees.has(e)) },
  ].filter((g) => g.entrees.length > 0);
}

/**
 * Same line for every candidate without a record entry on a theme, on the card and in the comparator. Votes come from
 * another collection and are shown apart, hence « hors votes ».
 */
export function absenceBilan(candidat: CollectionEntry<'candidats'>): string {
  const date = candidat.data.bilan_verifie_le;
  return `Aucun bilan documenté sur ce thème${date ? ` au ${formatDate(date)}` : ''}, hors votes sur les grands textes.`;
}

/** Tag of a leading supporter: how the support was given (field `ralliement.type`). */
export function libelleSoutien(r: { type: 'officiel' | 'ralliement' | 'favorable'; conditionnel: boolean }) {
  const base = { officiel: 'Soutien officiel', ralliement: 'Ralliement', favorable: 'Déclaration favorable' }[r.type];
  return r.conditionnel ? `${base} conditionnelle` : base;
}

export const STADE_LABELS: Record<CollectionEntry<'justice'>['data']['stade'], string> = {
  enquete: 'Enquête',
  mise_en_examen: 'Mise en examen',
  premiere_instance: 'Première instance',
  appel: 'Appel',
  cassation: 'Cassation',
  definitive: 'Décision définitive',
  relaxe: 'Relaxe',
  non_lieu: 'Non-lieu',
  classement: 'Classement sans suite',
};

const NO_CHARGE: CollectionEntry<'justice'>['data']['stade'][] = ['relaxe', 'non_lieu', 'classement'];

/** Status line shown next to the current stage of a court case. */
export function finaliteLabel(j: CollectionEntry<'justice'>['data']): string | null {
  // The stage label already says it.
  if (j.definitive === true) return j.stade === 'definitive' ? null : 'Décision définitive';
  if (j.stade === 'enquete' || j.stade === 'mise_en_examen') return "Procédure en cours : présomption d'innocence";
  if (NO_CHARGE.includes(j.stade)) {
    return j.definitive === false ? 'Décision non définitive' : 'Caractère définitif non documenté';
  }
  return j.definitive === false
    ? "Décision non définitive : présomption d'innocence"
    : "Caractère définitif non documenté : présomption d'innocence tant qu'il n'est pas établi";
}

/** Outcome bucket of a case, used for the summary line of the justice section. */
export const ISSUES = [
  { id: 'definitive', label: 'condamnation définitive', pluriel: 'condamnations définitives' },
  {
    id: 'non_definitive',
    label: 'condamnation non définitive ou au caractère définitif non établi',
    pluriel: 'condamnations non définitives ou au caractère définitif non établi',
  },
  { id: 'en_cours', label: 'enquête en cours, sans jugement', pluriel: 'enquêtes en cours, sans jugement' },
  { id: 'relaxe', label: 'relaxe ou non-lieu', pluriel: 'relaxes ou non-lieux' },
] as const;

export function issueJustice(j: CollectionEntry<'justice'>['data']): (typeof ISSUES)[number]['id'] {
  if (NO_CHARGE.includes(j.stade)) return 'relaxe';
  if (j.stade === 'enquete' || j.stade === 'mise_en_examen') return 'en_cours';
  return j.definitive === true ? 'definitive' : 'non_definitive';
}

export const CATEGORIE_LABELS: Record<CollectionEntry<'institutions'>['data']['categorie'], string> = {
  institution_publique: 'Institution publique',
  autorite_independante: 'Autorité indépendante',
  institution_europeenne: 'Institution européenne',
  organisation_internationale: 'Organisation internationale',
  recherche: 'Organisme de recherche',
  think_tank: 'Think tank',
};

/** Every source reference found anywhere in a record. */
function refs(v: unknown, acc = new Set<string>()): Set<string> {
  if (Array.isArray(v)) v.forEach((x) => refs(x, acc));
  else if (v && typeof v === 'object') {
    const o = v as Record<string, unknown>;
    if (o.collection === 'sources' && typeof o.id === 'string') acc.add(o.id);
    else Object.values(o).forEach((x) => refs(x, acc));
  }
  return acc;
}

/** Where a source is cited: candidate pages (full or short) and theme pages. */
export type Citation = { candidats: Set<string>; themes: Set<string> };
export type LigneRegistre = { source: CollectionEntry<'sources'>; cite: Citation };

/** Theme-page rubriques: measures and participation proposals, then past record and past promises. */
const RUBRIQUES_THEME = new Set(['mesure', 'participation', 'bilan', 'promesse']);
/** Short profiles show statements and reactions only. */
const RUBRIQUES_COURTES = new Set(['declaration', 'soutien_adversaire']);

/** Source of the selection criterion, cited on « À propos » only (also in checks/check_content.py). */
export const SOURCE_CRITERE = 'interieur-2024-06-12-resultats-europeennes';

/**
 * The source register: every source cited on a visible page, once per address, with the pages that cite it.
 * Candidate pages, theme pages and /sources/ all read their lists and counts from here, so the numbers agree.
 * Each rule below mirrors what the page displays.
 */
export async function getRegistre(): Promise<LigneRegistre[]> {
  const candidats = await allCandidats();
  const visibles = new Map(candidats.map((c) => [c.id, c]));
  const complet = (id: string) => visibles.get(id)?.data.fiche === 'complete';
  const courte = (id: string) => visibles.get(id)?.data.fiche === 'courte';
  const themes = await getThemes();

  const cites = new Map<string, Citation>();
  const noter = (data: unknown, candidatIds: string[], themeId?: string) => {
    for (const s of refs(data)) {
      const c = cites.get(s) ?? { candidats: new Set(), themes: new Set() };
      candidatIds.forEach((id) => c.candidats.add(id));
      if (themeId) c.themes.add(themeId);
      cites.set(s, c);
    }
  };

  // No candidate and no theme: the register shows it as cited on « À propos ».
  cites.set(SOURCE_CRITERE, { candidats: new Set(), themes: new Set() });

  for (const c of candidats) {
    const d = c.data;
    if (complet(c.id)) {
      // Full page: candidacy, quick read, programme state, vision. Empty-cell sources show on theme cards only.
      noter([d.fonctions, d.candidature, d.en_30_secondes, d.programme_statut, visible(d.vision), d.mouvements_soutiens], [c.id]);
      for (const [themeId, a] of Object.entries(d.absences)) noter(a.sources, [], themeId);
    } else {
      noter([d.fonctions, d.candidature, d.en_30_secondes], [c.id]);
    }
  }
  for (const t of themes) {
    const d = t.data;
    noter([visible(d.etat_des_lieux), d.raisonnements.map((r) => r.lectures), d.etat_graphique], [], t.id);
  }
  for (const e of await getCollection('entrees')) {
    const id = e.data.candidat.id;
    if (complet(id)) {
      const surTheme = !e.data.soutien && RUBRIQUES_THEME.has(e.data.rubrique) ? e.data.theme?.id : undefined;
      noter(e.data, [id], surTheme);
    } else if (courte(id) && RUBRIQUES_COURTES.has(e.data.rubrique)) {
      noter(e.data, [id]);
    }
  }
  for (const s of await getCollection('syntheses')) {
    if (complet(s.data.candidat.id)) noter(s.data, [s.data.candidat.id], s.data.theme.id);
  }
  for (const v of await getCollection('verifications')) {
    if (complet(v.data.candidat.id)) noter(v.data, [v.data.candidat.id], v.data.theme.id);
  }
  for (const a of await getCollection('avis')) {
    const ids = a.data.candidats.map((c) => c.id).filter(complet);
    if (ids.length) noter(a.data, ids, a.data.theme?.id);
  }
  for (const j of await getCollection('justice')) if (complet(j.data.candidat.id)) noter(j.data, [j.data.candidat.id]);
  for (const s of await getCollection('soutiens')) if (complet(s.data.candidat.id)) noter(s.data, [s.data.candidat.id]);
  // Past votes: the career summary on the candidate page, each line on the candidate page and on its theme's card.
  const ref = (id: string) => ({ collection: 'sources', id });
  for (const [cid, v] of await getVotes()) {
    if (!complet(cid)) continue;
    if (v.parcours) noter(sourcesParcours(v.parcours).map(ref), [cid]);
    for (const l of [...v.lignes, ...v.censures]) noter([...l.sources, ...l.sourcesRole].map(ref), [cid], l.scrutin.data.theme?.id);
  }

  // One line per address: the same article saved twice under two ids is listed once, with both sets of citations.
  const cle = (url: string) => {
    const u = new URL(url);
    u.hash = '';
    [...u.searchParams.keys()].filter((k) => k.startsWith('utm_')).forEach((k) => u.searchParams.delete(k));
    return `${u.host.replace(/^www\./, '')}${u.pathname.replace(/\/$/, '')}${u.search}`.toLowerCase();
  };
  const groupes = new Map<string, LigneRegistre>();
  for (const s of await getCollection('sources', ({ id }) => cites.has(id))) {
    const k = cle(s.data.url);
    const cite = cites.get(s.id)!;
    const g = groupes.get(k);
    if (!g) groupes.set(k, { source: s, cite: { candidats: new Set(cite.candidats), themes: new Set(cite.themes) } });
    else {
      cite.candidats.forEach((x) => g.cite.candidats.add(x));
      cite.themes.forEach((x) => g.cite.themes.add(x));
    }
  }
  return [...groupes.values()].sort((a, b) => b.source.data.date_publication.localeCompare(a.source.data.date_publication));
}

/** Sources listed at the foot of a candidate page: the register lines attached to this candidate. */
export async function sourcesDuCandidat(id: string) {
  return (await getRegistre()).filter((l) => l.cite.candidats.has(id)).map((l) => l.source);
}

/** Sources listed at the foot of a theme page: the register lines attached to this theme. */
export async function sourcesDuTheme(id: string) {
  return (await getRegistre()).filter((l) => l.cite.themes.has(id)).map((l) => l.source);
}

export type CandidatTheme = {
  candidat: CollectionEntry<'candidats'>;
  synthese?: CollectionEntry<'syntheses'>;
  mesures: CollectionEntry<'entrees'>[];
  // Past record and past promises on this theme.
  passe: CollectionEntry<'entrees'>[];
};

const byDateDesc = (a: { data: { date: string } }, b: { data: { date: string } }) =>
  b.data.date.localeCompare(a.data.date);

/** Everything shown on a theme page, for visible candidates only. */
export async function getThemeData(theme: CollectionEntry<'themes'>) {
  const candidats = await getCandidats();
  const ids = new Set(candidats.map((c) => c.id));
  const onTheme = (d: { theme?: { id: string }; candidat: { id: string } }) =>
    d.theme?.id === theme.id && ids.has(d.candidat.id);

  // Entries about a supporter stay on the candidate page, in the supporters' block.
  const entrees = await getCollection('entrees', ({ data }) => onTheme(data) && !data.soutien);
  const syntheses = await getCollection('syntheses', ({ data }) => onTheme(data));
  const avis = (
    await getCollection('avis', ({ data }) => data.theme?.id === theme.id && data.candidats.some((c) => ids.has(c.id)))
  ).sort(byDateDesc);
  const verifications = (await getCollection('verifications', ({ data }) => onTheme(data))).sort(
    (a, b) => b.data.declaration.date.localeCompare(a.data.declaration.date),
  );

  // A synthesis may only answer the theme's declared questions.
  const questionIds = new Set(theme.data.questions.map((q) => q.id));
  for (const s of syntheses) {
    for (const q of Object.keys(s.data.reponses)) {
      if (!questionIds.has(q)) throw new Error(`syntheses/${s.id}: question inconnue « ${q} » pour le thème ${theme.id}`);
    }
  }

  for (const e of entrees) {
    for (const q of e.data.questions) {
      if (!questionIds.has(q)) throw new Error(`entrees/${e.id}: question inconnue « ${q} » pour le thème ${theme.id}`);
    }
  }

  const parCandidat: CandidatTheme[] = candidats.map((c) => {
    const mine = entrees.filter((e) => e.data.candidat.id === c.id);
    return {
      candidat: c,
      synthese: syntheses.find((s) => s.data.candidat.id === c.id),
      // Participation proposals (referendum, citizens' assemblies...) are the measures of the institutions theme.
      mesures: mine.filter((e) => e.data.rubrique === 'mesure' || e.data.rubrique === 'participation').sort(byDateDesc),
      passe: mine.filter((e) => e.data.rubrique === 'bilan' || e.data.rubrique === 'promesse').sort(byDateDesc),
    };
  });

  const etat = visible(theme.data.etat_des_lieux);
  // Past promises follow the alphabetical order of the candidates, not their dates.
  const rang = new Map(candidats.map((c, i) => [c.id, i]));
  const promesses = entrees
    .filter((e) => e.data.rubrique === 'promesse')
    .sort((a, b) => (rang.get(a.data.candidat.id) ?? 0) - (rang.get(b.data.candidat.id) ?? 0));
  const sources = await sourcesDuTheme(theme.id);

  return { candidats, parCandidat, etat, avis, verifications, promesses, sources };
}

/** Functions shown under a candidate's name: « Maire de Cannes, président de… ». */
export const fonctionsAffichees = (c: CollectionEntry<'candidats'>) => c.data.fonctions.map((f) => f.intitule).join(', ');

/** Programme state shown at the top of a candidate page; its check date comes from the data, never from the text. */
export const libelleProgramme = (s: { libelle: string; verifie_le: string }) =>
  `${s.libelle.replace(/\.$/, '')}. Vérifié le ${formatDate(s.verifie_le)}.`;

/** The position counts in the coverage but answers none of the questions of the overview table. */
export const HORS_QUESTIONS = 'Position sur un autre point du thème';

/**
 * State of a row of the overview table. `reponses` and `hors_questions` rows are the positions counted in the coverage:
 * the built site is checked on it, so a filled count never differs from the rows without an explanation.
 */
export function etatLigne(s: CollectionEntry<'syntheses'> | undefined) {
  if (!s) return 'vide';
  if (!estPosition2027(s)) return 'sans_position_2027';
  return Object.keys(s.data.reponses).length ? 'reponses' : 'hors_questions';
}
