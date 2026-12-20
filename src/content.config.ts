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
const repere = z.object({
  // Key question of the theme this reference illustrates: the overview table shows it only in that column.
  question: z.string().optional(),
  mesure: z.string(),
  equivalent: z.string(),
  calcul: z.string(),
  sources: sourcesList,
});

const quote = z.object({
  texte: z.string(),
  date: fuzzyDate,
  contexte: z.string(),
});

// A sourced statement block, reused in several places (vision, theme overview...).
const sourcedItem = z
  .object({
    nature,
    // Fixed heading of the block (the candidate's "vision" uses the same headings for everyone).
    titre: z.string().optional(),
    texte: z.string(),
    auteur: z.string().optional(),
    date: fuzzyDate,
    sources: sourcesList,
    // Key figures quoted from `texte`, shown as large numbers at the top of a theme page.
    chiffres_cles: z.array(z.object({ valeur: z.string(), libelle: z.string() })).default([]),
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
  .object({
    faits: z.string().optional(),
    raisonnement: z.string().optional(),
    sources: sourcesList,
    donnees: z.array(z.object({ texte: z.string(), sources: sourcesList })).default([]),
  })
  .refine((d) => !!d.faits || !!d.raisonnement, { message: 'Un appui donne des faits invoqués ou un raisonnement' });

// One debate of a theme: readings by named authors, then which candidates stand where. Candidates are listed by
// reference so that their positions stay in their entries (never entered twice).
const raisonnement = z.object({
  question: z.string(),
  lectures: z
    // A reading is an attributed opinion unless it reports a checkable fact or a court decision.
    .array(z.object({ auteur: z.string(), date: fuzzyDate, texte: z.string(), nature: nature.default('jugement'), sources: sourcesList }))
    .min(1),
  camps: z.array(z.object({ libelle: z.string(), candidats: z.array(reference('candidats')).min(1) })).default([]),
});

const yaml = (base: string) => glob({ pattern: '**/*.yaml', base });

const sources = defineCollection({
  loader: yaml('./content/sources'),
  schema: z.object({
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
    note: z.string().optional(),
  }),
});

const candidats = defineCollection({
  loader: yaml('./content/candidats'),
  schema: z.object({
    prenom: z.string(),
    nom: z.string(),
    // Grammatical gender for generated sentences (« cette candidate n'est pas suivie »).
    genre: z.enum(['f', 'm']),
    parti: z.string(),
    fiche: z.enum(['complete', 'courte']),
    // Demo entries hold placeholder text to validate the design; hidden in production.
    demo: z.boolean().default(false),
    fonction: z.string().optional(),
    candidature: z.object({
      texte: z.string(),
      date: fuzzyDate,
      sources: sourcesList,
    }),
    en_30_secondes: z
      .object({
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
      .object({ libelle: z.string(), verifie_le: fuzzyDate, lien: reference('sources').optional() })
      .optional(),
    vision: z.array(sourcedItem).default([]),
    // What was searched for each section, shown when the section is empty.
    recherches: z.record(z.string(), z.string()).default({}),
    // Why a theme has no summary for this candidate, by theme id. Without an entry the cell reads
    // "pas encore cherché"; an entry says what was looked for, or that the programme is not published.
    absences: z
      .record(
        z.string(),
        z.object({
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
  schema: z.object({
    titre: z.string(),
    ordre: z.number(),
    accroche: z.string(),
    etat_des_lieux: z.array(sourcedItem).default([]),
    // Key questions used as columns of the overview table and rows of the comparator.
    questions: z.array(z.object({ id: z.string(), libelle: z.string() })).default([]),
    raisonnements: z.array(raisonnement).default([]),
    // Chart of the opening "état des lieux": a few dated values per series, each series on its own scale.
    // Values must already be stated in the état des lieux texts (checked); projections are marked as such.
    etat_graphique: z
      .object({
        titre: z.string(),
        legende: z.string(),
        auteur: z.string(),
        series: z
          .array(
            z.object({
              libelle: z.string(),
              unite: z.string(),
              points: z
                .array(z.object({ annee: z.number(), valeur: z.number(), projection: z.boolean().default(false) }))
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
  schema: z.object({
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

// A leading supporter of a candidate. Rule, same for all: national function held since 2012 (minister, party leader,
// president of a parliamentary group) or official role in the campaign (spokesperson, campaign director). Their own
// record, statements and checked claims are entries carrying `soutien`, shown in a block of their own on the candidate
// page, never mixed with the candidate's. Someone who changes camp gets a new dated record, not an overwrite.
const soutiens = defineCollection({
  loader: yaml('./content/soutiens'),
  schema: z.object({
    prenom: z.string(),
    nom: z.string(),
    candidat: reference('candidats'),
    // Why the person falls under the rule, in a few words (« ancien Premier ministre », « porte-parole de campagne »).
    role: z.string(),
    // When and how the support was given. `type`: official support (campaign role or the candidate's own camp),
    // rallying (someone coming from another party or camp), or favourable statement without commitment;
    // `conditionnel` when the person attaches a condition (rally, primary...). Shown instead of a generic "Fait" tag.
    ralliement: z.object({
      texte: z.string(),
      date: fuzzyDate,
      sources: sourcesList,
      type: z.enum(['officiel', 'ralliement', 'favorable']).optional(),
      conditionnel: z.boolean().default(false),
    }),
    // National functions since 2012, most recent first.
    fonctions: z
      .array(z.object({ intitule: z.string(), debut: fuzzyDate, fin: fuzzyDate.optional(), sources: sourcesList }))
      .default([]),
    // What was searched for this person, shown under the block (same scope for every supporter).
    recherche: z.string(),
  }),
});

// The base unit: one candidate x one theme x one measure, statement, record item...
const entrees = defineCollection({
  loader: yaml('./content/entrees'),
  schema: z
    .object({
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
      // statement made before the candidacy, or campaign statement. Shown instead of « Position »; `nature` stays.
      etiquette: z.enum(['declaration', 'declaration_ancienne', 'declaration_campagne']).optional(),
      auteur: z.string().optional(),
      titre: z.string(),
      // For rubrique "promesse": `promesse` is what was promised, `texte` what was actually done.
      promesse: quote.optional(),
      texte: z.string(),
      appui: appui.optional(),
      citation: quote.optional(),
      chiffres: z
        .array(z.object({ libelle: z.string(), valeur: z.string(), nature }))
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
  schema: z.object({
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
    date: fuzzyDate,
    sources: sourcesList,
  }),
});

const avis = defineCollection({
  loader: yaml('./content/avis'),
  schema: z.object({
    institution: reference('institutions'),
    candidats: z.array(reference('candidats')).min(1),
    theme: reference('themes').optional(),
    date: fuzzyDate,
    perimetre: z.string(),
    resume: z.string(),
    sources: sourcesList,
  }),
});

const verifications = defineCollection({
  loader: yaml('./content/verifications'),
  schema: z.object({
    candidat: reference('candidats'),
    // Set when the checked statement was made by one of the candidate's leading supporters.
    soutien: reference('soutiens').optional(),
    theme: reference('themes').optional(),
    declaration: quote,
    verificateur: z.string(),
    // The checker's own verdict wording, never ours.
    verdict: z.string(),
    resume: z.string(),
    date_verification: fuzzyDate,
    sources: sourcesList,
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
  schema: z.object({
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
      .array(z.object({ date: fuzzyDate, stade, juridiction: z.string(), decision: z.string() }))
      .min(1),
    prochaine_etape: z.string().optional(),
    sources: sourcesList,
  }),
});

export const collections = {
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
