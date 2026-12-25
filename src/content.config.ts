import { defineCollection, reference } from 'astro:content';
import { glob } from 'astro/loaders';
import { z } from 'astro/zod';

// Dates can be exact (2026-05-22) or partial (2024-09, 2024) when the source
// does not give the day. YAML parses full dates as Date objects, so both forms
// are normalised to an ISO-like string.
const fuzzyDate = z.union([
  z.date().transform((d) => d.toISOString().slice(0, 10)),
  // A bare year (2026) is parsed by YAML as a number.
  z
    .number()
    .int()
    .min(1900)
    .max(2100)
    .transform((y) => String(y)),
  z.string().regex(/^\d{4}(-\d{2}(-\d{2})?)?$/, 'Date attendue : AAAA, AAAA-MM ou AAAA-MM-JJ'),
]);

// The three levels that must never be mixed: verifiable fact, position declared
// by the candidate or party, judgement made by someone else (always attributed).
const nature = z.enum(['fait', 'position', 'jugement']);

const sourcesList = z.array(reference('sources')).min(1, 'Au moins une source');

// An order of magnitude that helps a reader picture a figure (e.g. "15 GW" in reactors or in a share of
// today's fleet). Always a computation shown step by step from sourced data, never a rhetorical comparison;
// the same kind of reference is used for every candidate.
const repere = z.strictObject({
  // Key question of the theme this reference illustrates: the overview table shows it only in that column.
  question: z.string().optional(),
  mesure: z.string(),
  equivalent: z.string(),
  calcul: z.string(),
  sources: sourcesList,
});

const quote = z.strictObject({
  texte: z.string(),
  date: fuzzyDate,
  contexte: z.string(),
});

// A sourced statement block, reused in several places (vision, theme overview...).
const sourcedItem = z
  .strictObject({
    nature,
    // Fixed heading of the block (the candidate's "vision" uses the same headings for everyone).
    titre: z.string().optional(),
    texte: z.string(),
    auteur: z.string().optional(),
    date: fuzzyDate,
    sources: sourcesList,
    // Key figures quoted from `texte`, shown as large numbers at the top of a theme page.
    chiffres_cles: z.array(z.strictObject({ valeur: z.string(), libelle: z.string() })).default([]),
    reperes: z.array(repere).default([]),
    // Placeholder items attached to real records (e.g. a theme overview), hidden in production.
    demo: z.boolean().default(false),
  })
  .refine((d) => d.nature !== 'jugement' || !!d.auteur, {
    message: 'Un jugement doit être attribué (champ auteur)',
    path: ['auteur'],
  });

// What the proposal rests on, as argued by the candidate. `faits`: data, study or foreign model invoked (or the
// mention that none is cited). `raisonnement`: theory, principle or hypothesis. Both are declared positions, never
// our assessment. `donnees`: figure published by an official body on a checkable point the candidate invokes:
// figure, date and scope only, no verdict; says so when the measure differs or when nothing was found.
const appui = z
  .strictObject({
    faits: z.string().optional(),
    raisonnement: z.string().optional(),
    sources: sourcesList,
    donnees: z.array(z.strictObject({ texte: z.string(), sources: sourcesList })).default([]),
  })
  .refine((d) => !!d.faits || !!d.raisonnement, { message: 'Un appui donne des faits invoqués ou un raisonnement' });

// One debate of a theme: readings by named authors, then which candidates stand where. Candidates are listed by
// reference so that their positions stay in their entries (never entered twice).
const raisonnement = z.strictObject({
  question: z.string(),
  lectures: z
    // A reading is an attributed opinion unless it reports a checkable fact or a court decision.
    .array(z.strictObject({ auteur: z.string(), date: fuzzyDate, texte: z.string(), nature: nature.default('jugement'), sources: sourcesList }))
    .min(1),
  camps: z.array(z.strictObject({ libelle: z.string(), candidats: z.array(reference('candidats')).min(1) })).default([]),
});

const yaml = (base: string) => glob({ pattern: '**/*.yaml', base });

const sources = defineCollection({
  loader: yaml('./content/sources'),
  schema: z.strictObject({
    url: z.url(),
    titre: z.string(),
    media: z.string(),
    auteur: z.string().optional(),
    date_publication: fuzzyDate,
    date_consultation: fuzzyDate,
    type: z.enum(['primaire', 'presse', 'institution', 'agregateur']),
    // Short label for an outlet with a declared or widely described editorial line (community, movement or
    // national angle), shown next to the link like the orientation of think tanks. Our own wording: keep it factual.
    orientation: z.string().optional(),
    // Shown to readers: language, nature of the document, date it was updated. Nothing about how it was read.
    note: z.string().optional(),
    // Workshop remarks (what was read, what could not be opened). Never displayed.
    note_interne: z.string().optional(),
  }),
});

const candidats = defineCollection({
  loader: yaml('./content/candidats'),
  schema: z.strictObject({
    prenom: z.string(),
    nom: z.string(),
    // Grammatical gender for generated sentences (« cette candidate n'est pas suivie »).
    genre: z.enum(['f', 'm']),
    parti: z.string(),
    fiche: z.enum(['complete', 'courte']),
    // Why the candidate is followed theme by theme, as stated on « À propos »: a supporting party had members elected at
    // the 2024 European election, or an editorial exception, named there. Required on every full page (checked).
    selection: z.enum(['elus_2024', 'choix_editorial']).optional(),
    // Demo entries hold placeholder text to validate the design; hidden in production.
    demo: z.boolean().default(false),
    // Functions shown under the name, in display order. `periode` points to the dated career (content/parcours), by list
    // and start date, for every function recorded there: an ended period may only be shown as « ancien… » (checked), so
    // a header cannot outlive the function. Functions outside the career (mayor, MEP…) carry their own check date.
    fonctions: z
      .array(
        z.strictObject({
          intitule: z.string(),
          periode: z.strictObject({ liste: z.enum(['mandats', 'gouvernement', 'direction']), debut: fuzzyDate }).optional(),
          verifie_le: fuzzyDate,
          sources: sourcesList,
        }),
      )
      .default([]),
    candidature: z.strictObject({
      texte: z.string(),
      date: fuzzyDate,
      sources: sourcesList,
    }),
    en_30_secondes: z
      .strictObject({
        parcours: z.string(),
        // Empty until the programme is published: the page then shows the theme summaries instead.
        propose: z.array(z.string()).max(3).default([]),
        // Quick-read layer of the page: up to five lines of one idea each (same rule for every candidate), condensed
        // from `propose`. When present, the page leads with them and folds the full presentation below; every figure
        // must appear in `propose` (checked).
        essentiel: z.array(z.string()).max(5).default([]),
        sources: sourcesList,
      })
      .optional(),
    // State of the presidential programme, one label from the common list (« Programme publié le… », « Programme
    // partiel : … », « Programme par livrets : … », « Programme pas encore publié, vérifié le… »), shown at the top of
    // every candidate page, with the official programme page when there is one. Detailed in « Où en est le programme ».
    programme_statut: z
      .strictObject({ libelle: z.string(), verifie_le: fuzzyDate, lien: reference('sources').optional() })
      .optional(),
    vision: z.array(sourcedItem).default([]),
    // Shown at the top of « Bilan » when there is little to show for a structural reason (no executive office).
    bilan_explication: z.string().optional(),
    // Date the past record and promises were last checked (scope in `recherches.bilan`, which may be a rereading without
    // a new search): it dates the « aucun bilan documenté » line of theme cards. Changes only when that check is done
    // again. Required for a full page (checked).
    bilan_verifie_le: fuzzyDate.optional(),
    // Dated absences, refusals to rally and defections around the candidate, at most three (same search for everyone),
    // shown under the leading supporters. Not supporters: never counted in the badge nor in the coverage.
    mouvements_soutiens: z
      .array(z.strictObject({ date: fuzzyDate, texte: z.string(), sources: sourcesList }))
      .max(3)
      .default([]),
    // What was searched for each section, shown when the section is empty.
    recherches: z.record(z.string(), z.string()).default({}),
    // Date and trail of the last search of a section, shown when it is empty: « Rien trouvé au…, recherche : … ».
    // A field of its own: a date is never guessed from the prose above. Required on a full page (checked).
    derniere_recherche: z.record(z.string(), z.strictObject({ date: fuzzyDate, piste: z.string().min(1) })).default({}),
    // Why a theme has no summary for this candidate, by theme id. Without an entry the cell reads
    // "pas encore cherché"; an entry says what was looked for, or that the programme is not published.
    absences: z
      .record(
        z.string(),
        z.strictObject({
          statut: z.enum(['non_trouve', 'programme_attendu', 'pas_cherche']),
          note: z.string().optional(),
          sources: z.array(reference('sources')).default([]),
        }),
      )
      .default({}),
    derniere_verification: fuzzyDate,
  }),
});

const themes = defineCollection({
  loader: yaml('./content/themes'),
  schema: z.strictObject({
    titre: z.string(),
    ordre: z.number(),
    accroche: z.string(),
    etat_des_lieux: z.array(sourcedItem).default([]),
    // Key questions used as columns of the overview table and rows of the comparator.
    questions: z.array(z.strictObject({ id: z.string(), libelle: z.string() })).default([]),
    raisonnements: z.array(raisonnement).default([]),
    // Chart of the opening "état des lieux": a few dated values per series, each series on its own scale.
    // Values must already be stated in the état des lieux texts (checked); projections are marked as such.
    etat_graphique: z
      .strictObject({
        titre: z.string(),
        legende: z.string(),
        auteur: z.string(),
        series: z
          .array(
            z.strictObject({
              libelle: z.string(),
              unite: z.string(),
              points: z
                .array(z.strictObject({ annee: z.number(), valeur: z.number(), projection: z.boolean().default(false) }))
                .min(2),
            }),
          )
          .min(1),
        sources: sourcesList,
      })
      .optional(),
    // What was searched for each section of the theme page, shown when the section is empty.
    recherches: z.record(z.string(), z.string()).default({}),
    derniere_verification: fuzzyDate.optional(),
  }),
});

const institutions = defineCollection({
  loader: yaml('./content/institutions'),
  schema: z.strictObject({
    nom: z.string(),
    sigle: z.string().optional(),
    categorie: z.enum([
      'institution_publique',
      'autorite_independante',
      'institution_europeenne',
      'organisation_internationale',
      'recherche',
      'think_tank',
    ]),
    // Think tanks are labelled with their orientation, as described by themselves or the press.
    orientation: z.string().optional(),
    url: z.url(),
  }),
});

// A leading supporter of a candidate. Rule, same for all: has been minister, party leader, president of a parliamentary
// group or presidential candidate, holds an official role in the campaign (spokesperson, campaign director...), or has
// just left the national leadership of another party to join the candidate (rule widened on 23 Dec. 2026). Five detailed supporters per candidate at most (donnees/soutiens/manifeste-soutiens.yaml). Their own
// record, statements and checked claims are entries carrying `soutien`, shown in a block of their own on the candidate
// page, never mixed with the candidate's. Someone who changes camp gets a new dated record, not an overwrite.
const soutiens = defineCollection({
  loader: yaml('./content/soutiens'),
  schema: z.strictObject({
    prenom: z.string(),
    nom: z.string(),
    candidat: reference('candidats'),
    // Why the person falls under the rule, in a few words (« ancien Premier ministre », « porte-parole de campagne »).
    role: z.string(),
    // When and how the support was given. `type`: official support (campaign role or the candidate's own camp),
    // rallying (someone coming from another party or camp), or favourable statement without commitment;
    // `conditionnel` when the person attaches a condition (rally, primary...). Shown instead of a generic "Fait" tag.
    ralliement: z
      .strictObject({
        texte: z.string(),
        date: fuzzyDate,
        sources: sourcesList,
        type: z.enum(['officiel', 'ralliement', 'favorable']),
        conditionnel: z.boolean().default(false),
      })
      .refine((r) => !r.conditionnel || r.type === 'favorable', {
        message: 'conditionnel ne vaut que pour une déclaration favorable',
      }),
    // National functions since 2012, most recent first.
    fonctions: z
      .array(z.strictObject({ intitule: z.string(), debut: fuzzyDate, fin: fuzzyDate.optional(), sources: sourcesList }))
      .default([]),
    // What was searched for this person, shown under the block (same scope for every supporter).
    recherche: z.string(),
  }),
});

// The base unit: one candidate x one theme x one measure, statement, record item...
const entrees = defineCollection({
  loader: yaml('./content/entrees'),
  schema: z
    .strictObject({
      candidat: reference('candidats'),
      // Set when the entry is about one of the candidate's leading supporters, not the candidate.
      soutien: reference('soutiens').optional(),
      theme: reference('themes').optional(),
      rubrique: z.enum(['mesure', 'bilan', 'promesse', 'participation', 'declaration', 'soutien_adversaire', 'discriminations']),
      // Also listed (as a link) under "Place laissée à la population" on the candidate page.
      aussi_participation: z.boolean().default(false),
      // Also listed (as a link) under "Racisme et discriminations" on the candidate page.
      aussi_discriminations: z.boolean().default(false),
      nature,
      // Finer label for a declared position that is a statement rather than a programme measure: dated statement,
      // statement made before the candidacy, campaign statement, or position of an earlier election. Shown instead of « Position »; `nature` stays.
      etiquette: z.enum(['declaration', 'declaration_ancienne', 'declaration_campagne', 'position_ancienne']).optional(),
      // `date` is that of the article reporting the statement; the day it was made was not found.
      rapportee: z.boolean().default(false),
      auteur: z.string().optional(),
      titre: z.string(),
      // For rubrique "promesse": `promesse` is what was promised, `texte` what was actually done.
      promesse: quote.optional(),
      // A promise is « testée » only if its author then held the office that could carry it out. Only then does it
      // get a status; otherwise we record what became of it in the 2027 campaign. Rules checked by check_content.py.
      // For rubrique « bilan » : an act signed or carried in an executive office, the running of a town, or anything
      // else (vote, announcement, statement, project never adopted). Rules checked by check_content.py.
      type_bilan: z.enum(['decision', 'gestion_locale', 'hors_decision']).optional(),
      type_promesse: z.enum(['testee', 'non_testee']).optional(),
      statut: z.enum(['tenue', 'partiellement_tenue', 'non_tenue', 'abandonnee']).optional(),
      sort_2027: z.enum(['reprise', 'modifiee', 'abandonnee', 'non_documente', 'sans_objet']).optional(),
      texte: z.string(),
      appui: appui.optional(),
      citation: quote.optional(),
      chiffres: z
        .array(z.strictObject({ libelle: z.string(), valeur: z.string(), nature }))
        .default([]),
      reperes: z.array(repere).default([]),
      // Ids of the theme's key questions this entry details: the overview table links to it.
      questions: z.array(z.string()).default([]),
      date: fuzzyDate,
      sources: sourcesList,
    })
    .refine((d) => d.nature !== 'jugement' || !!d.auteur, {
      message: 'Un jugement doit être attribué (champ auteur)',
      path: ['auteur'],
    })
    .refine((d) => d.rubrique !== 'promesse' || !!d.promesse, {
      message: 'Une entrée « promesse » doit citer la promesse (champ promesse)',
      path: ['promesse'],
    }),
});

// One short, faithful summary of a candidate's position on a theme, plus short
// answers to the theme's key questions. Always a declared position.
const syntheses = defineCollection({
  loader: yaml('./content/syntheses'),
  schema: z.strictObject({
    candidat: reference('candidats'),
    theme: reference('themes'),
    phrase: z.string(),
    // 'sans_position_2027': the card documents earlier statements only; no 2027 campaign position is published.
    // Such a card is shown but not counted in the theme's coverage of campaign positions.
    statut: z.enum(['sans_position_2027']).optional(),
    reponses: z.record(z.string(), z.string()).default({}),
    // Quick-read layer: a few words per key question, shown in the overview table with the full answer one click
    // away. Same compression rule for every candidate; `npm run check` ties each one to a full answer and its figures.
    // Rules: « avec exceptions » when the answer has exceptions; attributions kept (« selon le RN », « selon lui »);
    // separate figures stay separate; hedges and conditions kept (« à terme », « voire », « dans un premier temps »);
    // no word or figure absent from the full answer; no short value when the full answer is already short (70 characters or less, checked).
    courtes: z.record(z.string(), z.string()).default({}),
    // What was looked for on a key question and what the answer is worth. Only « programme_2027 » (official programme
    // or campaign site) counts in the column's « x / 8 ». « absence »: nothing found, so no answer, but the date and
    // the trail of the search. A question has a record for every candidate or for none (`npm run check`).
    releves: z
      .record(
        z.string(),
        z
          .strictObject({
            etiquette: z.enum([
              'programme_2027',
              'declaration_campagne',
              'declaration',
              'declaration_ancienne',
              'position_ancienne',
              'absence',
            ]),
            // Date of the position; none for an absence.
            date: fuzzyDate.optional(),
            // The date is that of the article reporting the statement; the day it was made was not found.
            rapportee: z.boolean().default(false),
            recherche_le: fuzzyDate,
            piste: z.string(),
          })
          .refine((r) => (r.etiquette === 'absence') === !r.date, {
            message: 'date : obligatoire pour une position, interdite pour une absence',
            path: ['date'],
          }),
      )
      .default({}),
    date: fuzzyDate,
    sources: sourcesList,
  }),
});

const avis = defineCollection({
  loader: yaml('./content/avis'),
  schema: z.strictObject({
    institution: reference('institutions'),
    candidats: z.array(reference('candidats')).min(1),
    theme: reference('themes').optional(),
    date: fuzzyDate,
    perimetre: z.string(),
    resume: z.string(),
    sources: sourcesList,
  }),
});

const verdictRendu = {
  verificateur: z.string(),
  // The checker's own verdict wording, never ours.
  verdict: z.string(),
  resume: z.string(),
  date_verification: fuzzyDate,
  sources: sourcesList,
};

const verifications = defineCollection({
  loader: yaml('./content/verifications'),
  schema: z.strictObject({
    candidat: reference('candidats'),
    // Set when the checked statement was made by one of the candidate's leading supporters.
    soutien: reference('soutiens').optional(),
    // Required: the statement is shown on the candidate page and on this theme's page, and both totals must agree.
    theme: reference('themes'),
    declaration: quote,
    ...verdictRendu,
    // Same statement checked by someone else: one record per statement, so that it is counted once.
    autres_verdicts: z.array(z.strictObject(verdictRendu)).default([]),
  }),
});

const stade = z.enum([
  'enquete',
  'mise_en_examen',
  'premiere_instance',
  'appel',
  'cassation',
  'definitive',
  'relaxe',
  'non_lieu',
  'classement',
]);

const justice = defineCollection({
  loader: yaml('./content/justice'),
  schema: z.strictObject({
    candidat: reference('candidats'),
    affaire: z.string(),
    // The candidate's own position in the case (defendant, assisted witness, not charged...).
    role: z.string(),
    // 'campagne': investigation into one of the candidate's own election campaigns in which
    // the candidate is not personally charged; listed apart on the page.
    concerne: z.enum(['candidat', 'campagne']).default('candidat'),
    faits: z.string(),
    stade,
    // 'non_documente': no source states whether the decision became final.
    definitive: z.union([z.boolean(), z.literal('non_documente')]),
    etapes: z
      .array(z.strictObject({ date: fuzzyDate, stade, juridiction: z.string(), decision: z.string() }))
      .min(1),
    prochaine_etape: z.string().optional(),
    sources: sourcesList,
  }),
});

// ---------------------------------------------------------------------------------------------------------------
// Past votes (« votes passés »). A scrutin is entered once; each candidate's line is derived from the scrutin and
// from the candidate's dated career (`parcours`), unless the scrutin's `votes` record says otherwise with a reason.

// How the candidate is recorded in the analysis of the scrutin. `absent`: was a member of that assembly at the
// date but is not listed (the Assemblée's analyses list neither absentees nor, for a censure motion, those who did
// not vote for it). `non_votant`: listed as « non-votant » (president of the sitting, member of the government...).
const positionVote = z.enum(['pour', 'contre', 'abstention', 'non_votant', 'absent']);

// The label shown for a candidate on a scrutin. Derived from the dates unless overridden (`etiquette` + `justification`).
// personnel: own recorded vote; absent: sat but did not vote; gouvernement: member of the government at the date;
// formation: led a party or group whose group voted (its counts are shown, never presented as the candidate's vote);
// sans_groupe: led a party that had no group in that assembly; sans_role: no seat, no government post, no lead role.
export const ETIQUETTES_VOTE = ['personnel', 'absent', 'gouvernement', 'formation', 'sans_groupe', 'sans_role'] as const;
const etiquetteVote = z.enum(ETIQUETTES_VOTE);

const scrutins = defineCollection({
  loader: yaml('./content/scrutins'),
  schema: z
    .strictObject({
      assemblee: z.enum(['an', 'senat', 'congres']),
      // Assemblée and Congrès: legislature number of the Assemblée (15, 16, 17). Sénat: first year of the session (2022 for 2022-2023).
      legislature: z.number().int(),
      // Number of the scrutin in its assembly; absent for the Congrès, whose votes are not numbered.
      numero: z.number().int().optional(),
      date: fuzzyDate,
      // Short name of the text, as a reader knows it (« Loi immigration »).
      titre: z.string(),
      // Official wording of the scrutin, copied from the analysis page.
      intitule: z.string(),
      // What was voted: whole text, one article, a censure motion, a confidence vote (49.1), a government
      // declaration (50-1), or a motion rejecting the whole text (question préalable, motion de rejet).
      objet: z.enum(['ensemble', 'article', 'motion_censure', 'confiance', 'declaration', 'motion_rejet']),
      lecture: z.string().optional(),
      // noyau: common list of major texts; censure: censure and confidence votes kept by the common rule;
      // specifique: other votes kept for one candidate under a written rule (European Parliament, Senate...).
      rang: z.enum(['noyau', 'censure', 'specifique']),
      // Candidates for whom this scrutin is kept, when the rule keeps it for some of them only (a motion they tabled,
      // their party's budget motion). Absent: shown for every candidate.
      candidats: z.array(reference('candidats')).optional(),
      // Common key for the votes of the same text in several assemblies or stages (AN, Sénat, censures).
      texte: z.string(),
      theme: reference('themes').optional(),
      initiative: z.enum(['gouvernement', 'parlementaire']).optional(),
      // Government in office (targeted by a censure motion), by its Prime minister's name.
      gouvernement: z.string().optional(),
      deposants: z.string().optional(),
      // Senate vote paired with an Assemblée vote of the same text (same stage, else the Senate's last public vote on
      // the whole text or on a motion rejecting it). `null`: the Senate held no public vote on it (say why in `note`).
      equivalent_senat: z.union([reference('scrutins'), z.null()]).optional(),
      majorite_requise: z.string(),
      resultat: z.enum(['adopte', 'rejete']),
      totaux: z.strictObject({
        votants: z.number().int().optional(),
        exprimes: z.number().int().optional(),
        pour: z.number().int(),
        // Votes needed for a censure motion to pass (majority of the members of the Assemblée), from its official list.
        requis: z.number().int().optional(),
        contre: z.number().int().optional(),
        abstention: z.number().int().optional(),
      }),
      // Every group as printed in the analysis, with its exact name at the date. `chambre` for the Congrès.
      groupes: z
        .array(
          z.strictObject({
            nom: z.string(),
            chambre: z.enum(['an', 'senat']).optional(),
            membres: z.number().int(),
            pour: z.number().int().default(0),
            contre: z.number().int().default(0),
            abstention: z.number().int().default(0),
            non_votant: z.number().int().default(0),
          }),
        )
        .min(1),
      // One record per candidate concerned by this scrutin. Every field is explicit; any of them overrides the
      // label derived from the dates, and an override (`etiquette`) needs a written `justification`.
      votes: z
        .record(
          z.string(),
          z
            .strictObject({
              position: positionVote.optional(),
              // Group under which the candidate is listed in the analysis.
              groupe: z.string().optional(),
              // Whether the vote was cast by delegation. The analysis pages of both assemblies do not say it.
              delegation: z.enum(['oui', 'non', 'non_documente']).default('non_documente'),
              // Role on the text: minister in charge or Prime minister presenting it (government side), or author of
              // the bill (parliament side). Needs a source in `sources`.
              porteur: z.enum(['ministre', 'premier_ministre', 'auteur']).optional(),
              // Override of what the dates say: the lead role held at the date (false: none) and the group of
              // the candidate's party in this vote (false: the party had none).
              direction: z.union([z.string(), z.literal(false)]).optional(),
              groupe_formation: z.union([z.string(), z.literal(false)]).optional(),
              etiquette: etiquetteVote.optional(),
              justification: z.string().optional(),
              sources: z.array(reference('sources')).default([]),
            })
            .refine((v) => !v.etiquette || !!v.justification, {
              message: 'Une étiquette surchargée doit être justifiée (champ justification)',
              path: ['justification'],
            })
            .refine((v) => !v.porteur || v.sources.length > 0, {
              message: 'Le rôle de porteur du texte doit être sourcé',
              path: ['sources'],
            }),
        )
        .default({}),
      // The official page prints groups that do not add up to its totals; both are kept as printed and the note says
      // where (checked by npm run check, which otherwise requires totals = sum of the groups).
      ecart_imprime: z.boolean().optional(),
      // Factual context (content of the text, split of a group...), never a judgement.
      note: z.string().optional(),
      sources: sourcesList,
    })
    .refine((d) => d.assemblee !== 'an' || d.objet !== 'motion_censure' || !!d.gouvernement, {
      message: 'Une motion de censure indique le gouvernement visé',
      path: ['gouvernement'],
    }),
});

// Dated career of a candidate since 2017: seats, government posts and lead roles. « Dirigeait » means one of the
// three `direction` types, each with the exact title held and its dates.
const periode = {
  intitule: z.string(),
  debut: fuzzyDate,
  // Absent while the role is held.
  fin: fuzzyDate.optional(),
  sources: sourcesList,
};

const parcours = defineCollection({
  loader: yaml('./content/parcours'),
  schema: z.strictObject({
    candidat: reference('candidats'),
    mandats: z.array(z.strictObject({ assemblee: z.enum(['an', 'senat', 'pe']), ...periode })).default([]),
    gouvernement: z
      .array(z.strictObject({ gouvernement: z.string(), premier_ministre: z.boolean().default(false), ...periode }))
      .default([]),
    // chef_de_parti: elected head of a party, under its statutory title (président, secrétaire général...);
    // president_groupe: president of a parliamentary group; fondateur: recognised founder (named as such by the party
    // or by the press), with the exact wording of the role in `intitule`.
    direction: z
      .array(
        z.strictObject({
          type: z.enum(['chef_de_parti', 'president_groupe', 'fondateur']),
          formation: reference('formations'),
          ...periode,
        }),
      )
      .default([]),
    // Plain membership of a party the candidate does not lead: named on the lines without a seat or a post, and that
    // party's group votes are never shown as theirs. `intitule` reads as a label (« Membre des Républicains »).
    appartenances: z.array(z.strictObject({ formation: reference('formations'), ...periode })).default([]),
    // Period covered, written for the top of the « Bilan » section.
    resume: z.string(),
  }),
});

// A party and the parliamentary groups that are its own, by legislature and exact name at the time.
const formations = defineCollection({
  loader: yaml('./content/formations'),
  schema: z.strictObject({
    nom: z.string(),
    groupes: z
      .array(
        z.strictObject({
          assemblee: z.enum(['an', 'senat']),
          legislature: z.number().int(),
          nom: z.string(),
          sources: sourcesList,
        }),
      )
      .default([]),
    // Why the party has no group of its own, when it has none (its members sit elsewhere...).
    note: z.string().optional(),
    sources: z.array(reference('sources')).default([]),
  }),
});

// Public log of corrections (/corrections/): something wrong or missing on the site, and what replaced it.
const corrections = defineCollection({
  loader: yaml('./content/corrections'),
  schema: z.strictObject({
    date: z.iso.date(),
    titre: z.string(),
    // What was wrong or missing, then what was corrected.
    avant: z.string(),
    apres: z.string(),
    candidats: z.array(reference('candidats')).default([]),
    themes: z.array(reference('themes')).default([]),
  }),
});

export const collections = {
  corrections,
  scrutins,
  parcours,
  formations,
  sources,
  candidats,
  themes,
  institutions,
  entrees,
  syntheses,
  avis,
  verifications,
  justice,
  soutiens,
};
