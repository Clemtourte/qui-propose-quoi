// Past votes read from the content collections: the core list of scrutins, each candidate's line on it, and the
// career summary shown above it. The labels themselves come from the pure functions of ./votes.ts.
import { getCollection, type CollectionEntry } from 'astro:content';
import { ligneVote, type Formation, type Ligne, type Parcours, type Scrutin } from './votes';

const ids = (refs: { id: string }[] | undefined) => (refs ?? []).map((r) => r.id);

function versScrutin(e: CollectionEntry<'scrutins'>): Scrutin {
  const d = e.data;
  return {
    id: e.id,
    assemblee: d.assemblee,
    legislature: d.legislature,
    date: d.date,
    objet: d.objet,
    groupes: d.groupes,
    equivalent_senat: d.equivalent_senat === null ? null : d.equivalent_senat?.id,
    votes: Object.fromEntries(Object.entries(d.votes).map(([k, v]) => [k, { ...v, sources: ids(v.sources) }])),
    sources: ids(d.sources),
  };
}

function versParcours(e: CollectionEntry<'parcours'>): Parcours {
  const d = e.data;
  const per = <T extends { sources: { id: string }[] }>(p: T) => ({ ...p, sources: ids(p.sources) });
  return {
    mandats: d.mandats.map(per),
    gouvernement: d.gouvernement.map(per),
    direction: d.direction.map((x) => ({ ...per(x), formation: x.formation.id })),
  };
}

function versFormation(e: CollectionEntry<'formations'>): Formation {
  return {
    id: e.id,
    nom: e.data.nom,
    groupes: e.data.groupes.map((g) => ({ ...g, sources: ids(g.sources) })),
    sources: ids(e.data.sources),
  };
}

export type LigneAffichee = Ligne & { scrutin: CollectionEntry<'scrutins'>; voteScrutin?: CollectionEntry<'scrutins'> };
export type VotesCandidat = { parcours?: CollectionEntry<'parcours'>; lignes: LigneAffichee[] };

let cache: Promise<Map<string, VotesCandidat>> | undefined;

/**
 * Every candidate with a career file, and their line on each core scrutin outside the Senate (Assemblée and Congrès),
 * most recent first. Senate scrutins appear only as the vote shown for a senator.
 */
export function getVotes(): Promise<Map<string, VotesCandidat>> {
  cache ??= (async () => {
    const entrees = await getCollection('scrutins');
    const parId = new Map(entrees.map((e) => [e.id, e]));
    const scrutins = new Map(entrees.map((e) => [e.id, versScrutin(e)]));
    const formations = new Map((await getCollection('formations')).map((f) => [f.id, versFormation(f)]));
    const noyau = entrees
      .filter((e) => e.data.rang === 'noyau' && e.data.assemblee !== 'senat')
      .sort((a, b) => b.data.date.localeCompare(a.data.date));
    const out = new Map<string, VotesCandidat>();
    for (const p of await getCollection('parcours')) {
      const cid = p.data.candidat.id;
      const parcours = versParcours(p);
      const lignes = noyau.map((e) => {
        const l = ligneVote(scrutins.get(e.id)!, cid, parcours, formations, scrutins);
        // The scrutin's own page is always cited: its result is shown on every line.
        return { ...l, sources: [...new Set([...ids(e.data.sources), ...l.sources])], scrutin: e, voteScrutin: l.vote ? parId.get(l.vote.scrutin.id) : undefined };
      });
      out.set(cid, { parcours: p, lignes });
    }
    return out;
  })();
  return cache;
}

/** Sources of the career summary: every dated role listed in the candidate's career file. */
export const sourcesParcours = (p: CollectionEntry<'parcours'>) =>
  [...new Set([...p.data.mandats, ...p.data.gouvernement, ...p.data.direction].flatMap((x) => ids(x.sources)))];

export const versRefs = (sources: string[]) => sources.map((id) => ({ collection: 'sources' as const, id }));
