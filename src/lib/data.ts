import { getCollection, getEntries, type CollectionEntry } from 'astro:content';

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

/** Number of candidates with a summary on each theme: tells documented themes from coming ones. */
export async function getCouverture(themes: CollectionEntry<'themes'>[], candidats: CollectionEntry<'candidats'>[]) {
  const ids = new Set(candidats.map((c) => c.id));
  const syntheses = await getCollection('syntheses', ({ data }) => ids.has(data.candidat.id));
  return Object.fromEntries(themes.map((t) => [t.id, syntheses.filter((x) => x.data.theme.id === t.id).length]));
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

type SourceRef = { collection: 'sources'; id: string };

/** Unique sources referenced by a set of items, most recent first. */
export async function collectSources(
  items: Array<
    | {
        sources: SourceRef[];
        reperes?: Array<{ sources: SourceRef[] }>;
        appui?: { sources: SourceRef[]; donnees?: Array<{ sources: SourceRef[] }> };
      }
    | undefined
  >,
) {
  const ids = new Map<string, SourceRef>();
  for (const item of items) {
    item?.sources.forEach((s) => ids.set(s.id, s));
    item?.reperes?.forEach((r) => r.sources.forEach((s) => ids.set(s.id, s)));
    item?.appui?.sources.forEach((s) => ids.set(s.id, s));
    item?.appui?.donnees?.forEach((d) => d.sources.forEach((s) => ids.set(s.id, s)));
  }
  const entries = await getEntries([...ids.values()]);
  return entries.sort((a, b) => b.data.date_publication.localeCompare(a.data.date_publication));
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
  const promesses = entrees.filter((e) => e.data.rubrique === 'promesse').sort(byDateDesc);
  const sources = await collectSources([
    ...etat,
    ...theme.data.raisonnements.flatMap((r) => r.lectures),
    ...entrees.map((e) => e.data),
    ...syntheses.map((s) => s.data),
    ...avis.map((a) => a.data),
    ...verifications.map((v) => v.data),
  ]);

  return { candidats, parCandidat, etat, avis, verifications, promesses, sources };
}

// Workshop notes kept in the data (what was read, what could not be opened) but not shown to readers (audit of
// 19 Dec. 2026). A clause is dropped when it talks about the reading itself; the rest of the note stays.
const NOTE_ATELIER =
  /(?<!\p{L})(re)?lu(e|s|es)?(?!\p{L})|été ouverte?|non ouverte?|pu être ouverte?|inaccessible|extraction|recouper|directement|maintenance|erreur \d{3}|retrouvée?|relevée?s?|premiers caractères|réservée? aux abonnés|payant|tronqué|à vérifier|à ajouter|à ne pas|ne pas en tirer|parcourue?s?/iu;

/** Public part of a source note, without the clauses about how much of the source was read. */
export function notePublique(note: string | undefined): string | undefined {
  if (!note) return undefined;
  const texte = note.replace(/\s+/g, ' ').trim();
  if (!NOTE_ATELIER.test(texte)) return texte;
  const clauses = texte
    // A workshop remark in brackets goes, the sentence around it stays.
    .replace(/\s*\([^()]*\)/g, (m) => (NOTE_ATELIER.test(m) ? '' : m))
    .split(/(?<=\.)\s+|\s+;\s+/)
    .map((c) => {
      let clause = c.trim().replace(/\.$/, '');
      // "Rapport de la Cour des comptes, lu par ce compte rendu" keeps its first part.
      for (;;) {
        const m = clause.match(/^(.*),\s([^,()]*)$/);
        if (!m || !NOTE_ATELIER.test(m[2])) break;
        clause = m[1];
      }
      return clause;
    })
    .filter((c) => c && !NOTE_ATELIER.test(c));
  if (clauses.length === 0) return undefined;
  return clauses.map((c) => c.charAt(0).toUpperCase() + c.slice(1)).join('. ') + '.';
}
