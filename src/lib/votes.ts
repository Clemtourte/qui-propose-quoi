// Past votes: which label a candidate gets on a scrutin, derived from the scrutin and the candidate's dated career.
// Pure functions on plain data (no Astro import) so that `node --test` can exercise them directly.

export type Etiquette = 'personnel' | 'absent' | 'gouvernement' | 'formation' | 'sans_groupe' | 'sans_role';
export type Position = 'pour' | 'contre' | 'abstention' | 'non_votant' | 'absent';

export type Periode = { intitule: string; debut: string; fin?: string; sources: string[] };
export type Mandat = Periode & { assemblee: 'an' | 'senat' | 'pe' };
export type Poste = Periode & { gouvernement: string; premier_ministre: boolean };
export type Direction = Periode & { type: 'chef_de_parti' | 'president_groupe' | 'fondateur'; formation: string };
// Plain membership of a party the candidate does not lead: never gives that party's group votes.
export type Appartenance = Periode & { formation: string };
export type Parcours = { mandats: Mandat[]; gouvernement: Poste[]; direction: Direction[]; appartenances?: Appartenance[] };

export type GroupeFormation = { assemblee: 'an' | 'senat'; legislature: number; nom: string; sources: string[] };
export type Formation = { id: string; nom: string; groupes: GroupeFormation[]; sources: string[] };

export type Groupe = {
  nom: string;
  chambre?: 'an' | 'senat';
  membres: number;
  pour: number;
  contre: number;
  abstention: number;
  non_votant: number;
};

export type VoteRecord = {
  position?: Position;
  groupe?: string;
  delegation: 'oui' | 'non' | 'non_documente';
  porteur?: 'ministre' | 'premier_ministre' | 'auteur';
  direction?: string | false;
  groupe_formation?: string | false;
  etiquette?: Etiquette;
  justification?: string;
  sources: string[];
};

export type Scrutin = {
  id: string;
  assemblee: 'an' | 'senat' | 'congres';
  legislature: number;
  date: string;
  objet: 'ensemble' | 'article' | 'motion_censure' | 'confiance' | 'declaration' | 'motion_rejet';
  groupes: Groupe[];
  votes: Record<string, VoteRecord>;
  // undefined: not researched; null: the Senate held no public vote on this text.
  equivalent_senat?: string | null;
  sources: string[];
};

export type Ligne = {
  etiquette: Etiquette;
  // True when the label comes from the scrutin's record (`etiquette`), not from the dates.
  surchargee: boolean;
  justification?: string;
  // The vote shown: the candidate's own (in this scrutin or its Senate equivalent).
  vote?: { scrutin: Scrutin; position: Position; groupe?: string; delegation: VoteRecord['delegation'] };
  poste?: Poste;
  direction?: Direction;
  formation?: Formation;
  // Group of the candidate's formation in this scrutin, with its counts.
  groupe?: Groupe;
  porteur?: VoteRecord['porteur'];
  // Seat held in another assembly, which did not vote on this (a senator on a censure motion, with no other role).
  mandat?: Mandat;
  // Party the candidate belonged to without leading it, on a line without a seat or a post.
  appartenance?: Appartenance;
  // The scrutin's own page, its Senate equivalent's, and the career period behind the label. Nothing else.
  sources: string[];
  // What backs the author or presenter role written on the line, when it is not the scrutin's page itself.
  sourcesRole: string[];
};

/** Was this period running on that date? Both ends included: a role ending on the day of the vote still counts. */
export const enCours = (p: { debut: string; fin?: string }, date: string) =>
  p.debut <= date && (!p.fin || date <= p.fin);

const VOTES_EXPRIMES: Position[] = ['pour', 'contre', 'abstention'];

// Order of the direction types when a candidate held several at once: party head first.
const ORDRE_DIRECTION: Direction['type'][] = ['chef_de_parti', 'president_groupe', 'fondateur'];

/** The scrutin's own page comes first in its record; press articles and official lists that follow are not shown. */
const page = (s: Scrutin) => s.sources.slice(0, 1);

/** Group of a formation in the analysis of this scrutin (Assemblée side for the Congrès), or undefined. */
export function groupeDeFormation(s: Scrutin, f: Formation): Groupe | undefined {
  const chambre = s.assemblee === 'senat' ? 'senat' : 'an';
  const noms = new Set(f.groupes.filter((g) => g.assemblee === chambre && g.legislature === s.legislature).map((g) => g.nom));
  return s.groupes.find((g) => noms.has(g.nom) && (s.assemblee !== 'congres' || g.chambre === 'an'));
}

/**
 * The line of one candidate on one scrutin.
 * Order: label written in the record; own recorded vote (this scrutin, then its Senate equivalent); member of the
 * government; lead role of a party or group (its group's vote, or no group); nothing.
 * Throws when the data is incomplete: a seat in the assembly without a record, or a senator without a decision on
 * the Senate equivalent. The record must say it explicitly, absences included.
 */
export function ligneVote(
  s: Scrutin,
  candidat: string,
  parcours: Parcours,
  formations: Map<string, Formation>,
  scrutins: Map<string, Scrutin>,
): Ligne {
  const r = s.votes[candidat];
  const sourcesRole = (v: VoteRecord | undefined, x: Scrutin) => (v?.porteur ? v.sources.filter((i) => !x.sources.includes(i)) : []);
  const base = { surchargee: false, porteur: r?.porteur, sources: page(s), sourcesRole: sourcesRole(r, s) };
  const date = s.date;
  const siege = (assemblee: Mandat['assemblee']) => parcours.mandats.find((m) => m.assemblee === assemblee && enCours(m, date));
  const poste = parcours.gouvernement.find((p) => enCours(p, date));
  const directions = parcours.direction
    .filter((d) => enCours(d, date))
    .sort((a, b) => ORDRE_DIRECTION.indexOf(a.type) - ORDRE_DIRECTION.indexOf(b.type));

  const appartenance = parcours.appartenances?.find((a) => enCours(a, date));

  const ligneFormation = (): Ligne | undefined => {
    if (r?.direction === false) return undefined;
    const d = directions[0];
    if (!d) return undefined;
    const f = formations.get(d.formation);
    if (!f) throw new Error(`formation inconnue « ${d.formation} »`);
    let g: Groupe | undefined;
    if (typeof r?.groupe_formation === 'string') {
      g = s.groupes.find((x) => x.nom === r.groupe_formation);
      if (!g) throw new Error(`scrutins/${s.id} : groupe « ${r.groupe_formation} » absent de l'analyse`);
    } else if (r?.groupe_formation !== false) {
      g = groupeDeFormation(s, f);
    }
    const sources = [...base.sources, ...d.sources];
    if (g) return { ...base, etiquette: 'formation', direction: d, formation: f, groupe: g, sources };
    return { ...base, etiquette: 'sans_groupe', direction: d, formation: f, appartenance, sources: [...sources, ...(appartenance?.sources ?? [])] };
  };

  // 1. A label written in the record wins, with its justification.
  if (r?.etiquette) {
    const derivee = r.etiquette === 'formation' || r.etiquette === 'sans_groupe' ? ligneFormation() : undefined;
    return {
      ...(derivee ?? base),
      etiquette: r.etiquette,
      surchargee: true,
      justification: r.justification,
      vote: r.position ? { scrutin: s, position: r.position, groupe: r.groupe, delegation: r.delegation } : undefined,
      poste: r.etiquette === 'gouvernement' ? poste : undefined,
    };
  }

  // 2. Own record in this scrutin.
  if (r?.position) {
    return {
      ...base,
      etiquette: VOTES_EXPRIMES.includes(r.position) ? 'personnel' : 'absent',
      vote: { scrutin: s, position: r.position, groupe: r.groupe, delegation: r.delegation },
    };
  }
  const chambre = s.assemblee === 'senat' ? 'senat' : 'an';
  const membre = siege(chambre) ?? (s.assemblee === 'congres' ? siege('senat') : undefined);
  if (membre && !poste) {
    throw new Error(`scrutins/${s.id} : ${candidat} siégeait (${membre.intitule}) mais n'a pas de ligne dans votes`);
  }

  // 3. Senator on an Assemblée vote: the Senate's vote on the same text, when there was a public one.
  if (s.assemblee === 'an' && siege('senat') && !poste) {
    if (s.equivalent_senat === undefined) {
      throw new Error(`scrutins/${s.id} : ${candidat} était sénateur, equivalent_senat doit être renseigné (id ou null)`);
    }
    const eq = s.equivalent_senat ? scrutins.get(s.equivalent_senat) : undefined;
    if (s.equivalent_senat && !eq) throw new Error(`scrutins/${s.id} : équivalent Sénat inconnu ${s.equivalent_senat}`);
    const re = eq?.votes[candidat];
    if (eq && !re?.position) throw new Error(`scrutins/${eq.id} : pas de ligne pour ${candidat}, sénateur à cette date`);
    if (eq && re?.position) {
      return {
        ...base,
        etiquette: VOTES_EXPRIMES.includes(re.position) ? 'personnel' : 'absent',
        vote: { scrutin: eq, position: re.position, groupe: re.groupe, delegation: re.delegation },
        porteur: re.porteur ?? base.porteur,
        sources: [...base.sources, ...page(eq)],
        sourcesRole: re.porteur ? sourcesRole(re, eq) : base.sourcesRole,
      };
    }
  }

  // 4. Member of the government at the date.
  if (poste) return { ...base, etiquette: 'gouvernement', poste, sources: [...base.sources, ...poste.sources] };

  // 5. Lead role in a party or group: that group's vote, or no group of the party in this assembly.
  const autre = siege('senat');
  return (
    ligneFormation() ?? {
      ...base,
      etiquette: 'sans_role',
      mandat: autre,
      appartenance,
      sources: [...base.sources, ...(autre?.sources ?? []), ...(appartenance?.sources ?? [])],
    }
  );
}
