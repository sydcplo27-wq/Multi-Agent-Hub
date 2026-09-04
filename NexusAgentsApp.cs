// NexusAgentsApp.cs
// ============================================================================
// Nexus Agents — Console de test (application Windows native, WinForms).
//
// Interface 100 % dessinée (GDI+), sans dépendance externe : fenêtre sans
// bordure arrondie avec ombre native, barre de titre custom, cartes, boutons,
// sélecteurs et barres de progression dessinés dans la palette Nexus de
// nexus-preview.html (fond #1A1D24, cartes #232834, primaire indigo #7C88F0).
//
// Miroir desktop de la simulation `nexus-preview.html` et du backend Python :
// Init minimale, test de bout en bout, missions pour les 7 agents
// spécialisés (Veille, Stratège, Créateur, Publishing, Engagement, Sales,
// Analytics) + Main Agent, évaluations, métriques et journal d'événements.
// L'état est persisté dans
// %APPDATA%\NexusAgents\state.xml et rechargé au démarrage.
//
// Vérification headless :  NexusAgents.exe --selftest
//   exécute l'init + missions + commandes sans UI, écrit le rapport dans
//   %TEMP%\nexus_agents_selftest.txt et sort avec le code 0/1.
// ============================================================================

using System;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Text;
using System.Globalization;
using System.Runtime.InteropServices;
using System.IO;
using System.Linq;
using System.Text;
using System.Threading.Tasks;
using System.Windows.Forms;
using System.Xml.Serialization;

namespace NexusAgents
{
    // ========================================================================
    // Modèles d'état (miroir des tables agents / system_state / events)
    // ========================================================================

    public class CatScore
    {
        public int Count;
        public double Avg;
    }

    public class AgentState
    {
        public string Key;
        public string Name;
        public string Role;
        public string AgentType = "specialist";
        public bool Placeholder;
        public bool Archived;
        public string Status = "training";
        public string Version = "V1";
        public int TasksGenerated;
        public int TasksTarget = 11000;
        public double Avg;
        [System.Xml.Serialization.XmlIgnore]
        public Dictionary<string, CatScore> ByCategory = new Dictionary<string, CatScore>();
        [System.Xml.Serialization.XmlIgnore]
        public Dictionary<string, CatScore> ByDifficulty = new Dictionary<string, CatScore>();
        // variantes sérialisables (XmlSerializer ne gère pas IDictionary)
        public List<KV> ByCategoryList = new List<KV>();
        public List<KV> ByDifficultyList = new List<KV>();
        public List<string> Strengths = new List<string>();
        public List<string> Weaknesses = new List<string>();
        public DateTime? LastTaskAt;
    }

    public class BrandProfile
    {
        public string Sector;
        public string Type;
        public string Positioning;
        public List<string> SocialNetworks = new List<string>();
        public List<string> BusinessObjectives = new List<string>();
        public string BrandVoice;
        public string CrmTools;
    }

    public class SystemState
    {
        public BrandProfile Profile;
        public DateTime? TrainingStartedAt;
        public DateTime? LastUpdatedAt;
    }

    public class EventEntry
    {
        public int Id;
        public string Agent;
        public string Type;
        public string Details;
        public DateTime Ts;
    }

    public class AgentResponse
    {
        public string Agent;
        public string AgentName;
        public string TaskId;
        public string ResponseId;
        public string Status;
        public string Category;
        public string Difficulty;
        public string ResponseText;
        public double? Score;
    }

    // Sérialisation XML (XmlSerializer ne gère pas IDictionary : listes KV)
    public class KV
    {
        public string Key;
        public CatScore Value;
    }

    public class StateFile
    {
        public AgentState[] Agents;
        public BrandProfile Profile;
        public DateTime? TrainingStartedAt;
        public DateTime? LastUpdatedAt;
        public EventEntry[] Events;
        public int NextTaskId = 1;
        public int NextEventId = 1;
        public int NextResponseId = 1;
        public int Seq;
        public int PendingVeille;
    }

    // ========================================================================
    // Simulation (miroir de la logique de nexus-preview.html / Python)
    // ========================================================================

    public static class Sim
    {
        public static Dictionary<string, AgentState> Agents = new Dictionary<string, AgentState>();
        public static SystemState System = new SystemState();
        public static List<EventEntry> Events = new List<EventEntry>();
        public static int NextTaskId = 1, NextEventId = 1, NextResponseId = 1, Seq = 0, PendingVeille = 0;

        public static readonly BrandProfile TestProfile = new BrandProfile
        {
            Sector = "SaaS B2B",
            Type = "B2B, éditeur de logiciels, PME en croissance",
            Positioning = "Productivité des équipes commerciales",
            SocialNetworks = new List<string> { "LinkedIn", "X" },
            BusinessObjectives = new List<string> { "notoriété", "leads" },
            BrandVoice = "pro & friendly",
            CrmTools = "HubSpot"
        };

        public class AgentDef
        {
            public string Name;
            public string Role;
            public string Type;
            public string Tone;
            public string Ini;
        }

        public static readonly Dictionary<string, AgentDef> AgentDefs = new Dictionary<string, AgentDef>
        {
            { "main",     new AgentDef { Name = "main_agent",       Role = "Meta-Trainer & Orchestrateur",            Type = "orchestrator", Tone = "indigo", Ini = "MA" } },
            { "veille",   new AgentDef { Name = "veille_insights",  Role = "Senior Market & Social Intelligence Analyst", Type = "specialist", Tone = "teal",   Ini = "VE" } },
            { "strategie",new AgentDef { Name = "strategie_marketing", Role = "Stratège Marketing & Social",           Type = "specialist", Tone = "amber",  Ini = "ST" } },
            { "createur", new AgentDef { Name = "createur_contenu", Role = "Senior Social Content Creator & Copywriter", Type = "specialist", Tone = "rose",   Ini = "CR" } },
            { "publishing", new AgentDef { Name = "publishing_scheduling", Role = "Social Media Publishing & Scheduling Operator", Type = "specialist", Tone = "emerald", Ini = "PU" } },
            { "engagement", new AgentDef { Name = "engagement_support", Role = "Community Engagement & Support Specialist", Type = "specialist", Tone = "sky",    Ini = "EG" } },
            { "sales", new AgentDef { Name = "sales_lead", Role = "Sales & Lead Qualification Specialist", Type = "specialist", Tone = "violet", Ini = "SA" } },
            { "analytics", new AgentDef { Name = "analytics_optimization", Role = "Performance Analytics & Optimisation Analyst", Type = "specialist", Tone = "orange", Ini = "AN" } }
        };

        public static readonly string[] Order = { "main", "veille", "strategie", "createur", "publishing", "engagement", "sales", "analytics" };

        public static readonly string[] VeilleSections = new[]
        {
            "Synthèse exécutive", "Tendances de fond", "Signaux faibles émergents",
            "Conversations & douleurs clients récurrentes", "Opportunités de contenu",
            "Opportunités commerciales", "Sources & liens"
        };
        private static readonly double[] VeilleWeights = { 2.0, 2.0, 1.5, 1.5, 1.5, 1.5, 1.0 };

        public static readonly string[] StrategieSections = new[]
        {
            "Synthèse exécutive", "Recommandations stratégiques",
            "Piliers & angles de contenu", "Calendrier proposé", "Indicateurs de succès"
        };

        public static readonly string[] CreateurSections = new[]
        {
            "Objet / titre", "Corps", "Appel à l'action", "Note de ton" // spec officielle (Plume)
        };

        public static readonly string[] PublishingSections = new[]
        {
            "Brief retenu", "Plan de publication", "Justification des créneaux",
            "Checklist pré-publication", "Risques & garde-fous"
        };

        public static readonly string[] EngagementSections = new[]
        {
            "Synthèse", "Messages de réponse proposés", "Triage & escalades",
            "Retours à remonter", "Garde-fous & validation"
        };

        public static readonly string[] SalesSections = new[]
        {
            "Synthèse de qualification", "Qualification des leads", "Messages de prospection & relances",
            "Objections à anticiper & réponses", "Prochaines étapes", "Garde-fous"
        };

        public static readonly string[] AnalyticsSections = new[]
        {
            "Synthèse", "Indicateurs clés", "Analyse par canal & format",
            "Corrélations & insights", "Recommandations d'optimisation", "Alertes & limites"
        };

        // ---------- utilitaires ----------

        public static string Rel(DateTime? d)
        {
            if (!d.HasValue) return "—";
            double s = Math.Max(0, Math.Floor((DateTime.UtcNow - d.Value.ToUniversalTime()).TotalSeconds));
            if (s < 10) return "à l'instant";
            if (s < 60) return "il y a " + (int)s + " s";
            double m = Math.Floor(s / 60);
            if (m < 60) return "il y a " + (int)m + " min";
            double h = Math.Floor(m / 60);
            if (h < 24) return "il y a " + (int)h + " h";
            return "il y a " + (int)Math.Floor(h / 24) + " j";
        }

        public static void AddEvent(string agent, string type, string details)
        {
            Events.Insert(0, new EventEntry { Id = NextEventId++, Agent = agent, Type = type, Details = details, Ts = DateTime.UtcNow });
            if (Events.Count > 100) Events.RemoveRange(100, Events.Count - 100);
            Save();
        }

        public static AgentState FreshAgent(AgentDef def, bool placeholder)
        {
            return new AgentState
            {
                Key = FindKey(def.Name) ?? def.Name,
                Name = def.Name,
                Role = def.Role,
                AgentType = def.Type,
                Placeholder = placeholder,
                Status = "training",
                Version = "V1",
                TasksGenerated = 0,
                TasksTarget = 11000,
                Avg = 0
            };
        }

        public static string FindKey(string name)
        {
            foreach (var kv in AgentDefs)
                if (kv.Value.Name == name) return kv.Key;
            return null;
        }

        public static AgentState EnsureAgent(string key, bool silent)
        {
            AgentState a;
            if (Agents.TryGetValue(key, out a)) return a;
            var def = AgentDefs[key];
            a = FreshAgent(def, false);
            Agents[key] = a;
            if (!silent)
                AddEvent(null, "system", "Agent " + def.Name + " enregistré — rôle : " + def.Role + " (instanciation de la classe).");
            return a;
        }

        public static AgentState RegisterPlaceholder(string name, int target)
        {
            AgentState a;
            if (Agents.TryGetValue(name, out a))
            {
                a.TasksTarget = target > 0 ? target : 11000;
                return a;
            }
            a = FreshAgent(new AgentDef { Name = name, Role = "Agent " + name, Type = "specialist" }, true);
            a.TasksTarget = target > 0 ? target : 11000;
            Agents[name] = a;
            AddEvent(null, "system", "Agent " + name + " enregistré (placeholder — classe à venir).");
            return a;
        }

        public static void SetBrandProfile()
        {
            System.Profile = new BrandProfile
            {
                Sector = TestProfile.Sector,
                Type = TestProfile.Type,
                Positioning = TestProfile.Positioning,
                SocialNetworks = new List<string>(TestProfile.SocialNetworks),
                BusinessObjectives = new List<string>(TestProfile.BusinessObjectives),
                BrandVoice = TestProfile.BrandVoice,
                CrmTools = TestProfile.CrmTools
            };
            System.LastUpdatedAt = DateTime.UtcNow;
        }

        public static bool SetPaused(string key, bool paused)
        {
            AgentState a;
            if (!Agents.TryGetValue(key, out a)) return false;
            if (a.Archived && paused) return false;
            a.Status = paused ? "paused" : "training";
            AddEvent(a.Name, paused ? "agent_paused" : "agent_resumed", paused ? "Agent mis en pause — plus aucune mission ne sera exécutée." : "Agent repris — les missions sont de nouveau autorisées.");
            Save();
            return true;
        }

        public static bool SetArchived(string key, bool archived)
        {
            AgentState a;
            if (!Agents.TryGetValue(key, out a)) return false;
            a.Archived = archived;
            if (archived) a.Status = "paused"; else a.Status = "training";
            AddEvent(a.Name, archived ? "agent_archived" : "agent_restored", archived ? "Agent archivé — invisible des filtres actifs, restauration possible." : "Agent restauré — de retour dans la flotte active.");
            Save();
            return true;
        }

        public static void InitMinimal()
        {
            bool fresh = Agents.Count == 0;
            EnsureAgent("main", true);
            EnsureAgent("veille", true);
            EnsureAgent("strategie", true);
            if (!System.TrainingStartedAt.HasValue) System.TrainingStartedAt = DateTime.UtcNow;
            SetBrandProfile();
            if (fresh)
                AddEvent(null, "system", "Base initialisée : main_agent, veille_insights, strategie_marketing + agent_metrics (11 000) + system_state (profil test).");
            else
                Save();
        }

        public static void Reset()
        {
            Agents.Clear();
            System = new SystemState();
            Events.Clear();
            NextTaskId = 1; NextEventId = 1; NextResponseId = 1; Seq = 0; PendingVeille = 0;
            try { if (File.Exists(StatePath)) File.Delete(StatePath); } catch { }
        }

        // ---------- évaluations (miroir de training/evaluate.py) ----------

        public static double[] EvaluateVeille(string text)
        {
            if (string.IsNullOrWhiteSpace(text)) return new[] { 0.0, 0.0 };
            double found = 0;
            for (int i = 0; i < VeilleSections.Length; i++)
                if (text.Contains("## " + VeilleSections[i])) found += VeilleWeights[i];
            double strukt = 10 * found / 11;
            double quality = text.Length >= 300 ? 1 : 0;
            double score = Math.Min(strukt * 0.8 + quality, 10);
            return new[] { Math.Round(score, 2), 1.0 };
        }

        public static double[] EvaluateGeneric(string text, string[] sections)
        {
            if (string.IsNullOrWhiteSpace(text)) return new[] { 0.0, 0.0 };
            double baseScore = 7.0;
            foreach (var s in sections)
                if (text.Contains("## " + s)) baseScore += 0.4;
            if (text.Length < 300) baseScore -= 2.0;
            return new[] { Math.Min(Math.Round(baseScore, 2), 10), 1.0 };
        }

        // ---------- générateurs de réponses (mêmes formats que les prompts) ----------

        public static string VeilleReport(string mission, int seq, BrandProfile ctx)
        {
            string secteur = ctx.Sector ?? "SaaS B2B";
            string nets = string.Join(", ", ctx.SocialNetworks ?? new List<string>());
            if (nets.Length == 0) nets = "LinkedIn, X";
            bool omitSignaux = seq % 3 == 1, omitSources = seq % 3 == 2, omitOpp = seq % 5 == 4;
            var parts = new List<string>
            {
                "## Synthèse exécutive\n- Mission : " + mission + "\n- Sur " + nets + ", la conversation autour du secteur " + secteur + " reste soutenue et orientée achat.\n- Trois enseignements se dégagent ci-dessous, avec leur implication directe pour la marque.",
                "## Tendances de fond\n- Adoption croissante de l'automatisation commerciale chez les équipes " + secteur + ".\n- Preuves : hausse des mentions dans les groupes d'acheteurs et les pages carrières des concurrents.\n- Implication : renforcer les contenus comparatifs et les démonstrations par l'exemple."
            };
            if (!omitSignaux)
                parts.Add("## Signaux faibles émergents\n- Premiers retours positifs sur les essais gratuits auto-gérés.\n- Quelques acheteurs expérimentent des alternatives internes (feuilles de calcul partagées).");
            parts.Add("## Conversations & douleurs clients récurrentes\n- Le prix reste l'objection la plus citée dans les commentaires.\n- Les équipes support évoquent un onboarding trop long.\n- Verbatim anonymisé : « on a perdu trois semaines à configurer » (responsable avant-vente).");
            parts.Add("## Opportunités de contenu\n- Comparatif avant-après : un trimestre avec l'outil.\n- Checklist d'adoption en 30 jours, format carrousel.\n- Étude de cas chiffrée sur la réduction du cycle de vente.");
            if (!omitOpp)
                parts.Add("## Opportunités commerciales\n- Signes d'intention d'achat : questions sur les offres enterprise et la sécurité des données.\n- Pistes de leads : responsables avant-vente actifs sur " + nets + " cette semaine.");
            if (!omitSources)
                parts.Add("## Sources & liens\n- (source fictive) Fil LinkedIn — groupe « Ventes B2B », semaine en cours.\n- (source fictive) Compte X — veille concurrentielle " + secteur + ".");
            return string.Join("\n\n", parts);
        }

        public static string StrategieReport(string mission, int seq, BrandProfile ctx)
        {
            string secteur = ctx.Sector ?? "SaaS B2B";
            return string.Join("\n\n", new[]
            {
                "## Synthèse exécutive\n- Mission : " + mission + ".\n- Objectif prioritaire : générer des leads qualifiés tout en renforçant la notoriété sur LinkedIn.\n- Trois recommandations ci-dessous, chacune rattachée à un KPI.",
                "## Recommandations stratégiques\n- **Pilier preuve** (objectif : leads) — publier une étude de cas chiffrée par semaine ; KPI : demandes de démo.\n- **Pilier conversation** (objectif : notoriété) — répondre aux questions avant-vente publiquement ; KPI : portée et partages.\n- **Pilier adoption** (objectif : rétention) — checklist « 30 jours » ; KPI : activation des essais.",
                "## Piliers & angles de contenu\n- Preuves clients (résultats chiffrés, avant-après).\n- Méthode & coulisses (process d'adoption, erreurs à éviter).\n- Comparatifs & benchmarks (positionnement face au marché).",
                "## Calendrier proposé\n- J1 : étude de cas (LinkedIn, leads).\n- J2 : fil de discussion « objections avant-vente » (X, notoriété).\n- J3 : carrousel checklist 30 jours (LinkedIn, adoption).\n- J4 : témoignage client en vidéo courte (X, preuve).\n- J5 : article long « erreurs d'implémentation CRM » (LinkedIn, SEO + leads).\n- J6 : récap mensuel en carrousel (LinkedIn, notoriété).\n- J7 : post question « quel est votre plus gros frein à l'adoption ? » (engagement).",
                "## Arguments de vente & objections à anticiper\n- Argument : réduction mesurable du cycle de vente dès le premier trimestre.\n- Objection : « trop long à configurer » → réponse : checklist 30 jours + accompagnement.\n- Objection : « déjà un CRM » → réponse : intégrations et migration assistée.",
                "## Indicateurs de succès\n- Leads qualifiés : +25 % sur le trimestre.\n- Portée moyenne des posts : +40 %.\n- Taux d'engagement : ≥ 4 % sur les posts piliers.",
                "## Risques & garde-fous\n- Ne pas publier de chiffres clients non validés ([À VÉRIFIER] sinon).\n- Rester dans la brand voice « pro & friendly » — pas de jargon technique brut."
            });
        }

        public static string CreateurReport(string mission, int seq, BrandProfile ctx)
        {
            return string.Join("\n\n", new[]
            {
                "## Objet / titre\nAnnonce de lancement — « Le reporting automatique est arrivé »\nVariante : « Votre équipe perd combien de temps à copier-coller ? »",
                "## Corps\nLe reporting manuel, c'est fini : les données remontent automatiquement chaque matin, prêtes pour le point d'équipe.\nAccroche : moins de copier-coller, plus de décisions.\nPreuve : vos commerciaux retrouvent du temps pour vendre.\nVariantes d'accroche :\n1. « On a réduit notre cycle de vente de 3 semaines. Voici comment. »\n2. « Le rapport qui nous fait gagner 2 h par jour. »\n3. « Nouveau : le reporting automatique est arrivé. »",
                "## Appel à l'action\n- Principal : « Demandez une démo de 20 minutes. »\n- Variante : « Essayez gratuitement pendant 14 jours. »",
                "## Note de ton\nTon direct, chaleureux, sans jargon — conforme à la brand voice pro & friendly. Chiffres à valider avant publication ([À VÉRIFIER] si besoin)."
            });
        }

        public static string PublishingReport(string mission, int seq, BrandProfile ctx)
        {
            string nets = string.Join(", ", ctx.SocialNetworks ?? new List<string>());
            if (nets.Length == 0) nets = "LinkedIn, X";
            string c1 = "Post 1 : lancement fonctionnalité reporting";
            string c2 = "Post 2 : cas client — cycle de vente réduit";
            string c3 = "Post 3 : tips productivité commerciale";
            string c4 = "Post 4 : annonce webinar adoption";
            string c5 = "Post 5 : contenu UGC / citation client";
            string j1 = "Lun 09:00", j2 = "Mar 09:00", j3 = "Mer 09:00", j4 = "Jeu 09:00", j5 = "Ven 09:00";
            int shift = seq % 2;
            if (shift == 1) { j1 = "Lun 08:30"; j2 = "Mar 12:30"; j3 = "Mer 17:00"; j4 = "Jeu 08:30"; j5 = "Ven 12:30"; }
            return string.Join("\n\n", new[]
            {
                "## Brief retenu\n- Mission : " + mission + ".\n- Canaux : " + nets + " — fenêtre : les 2 prochaines semaines.\n- 5 contenus validés à répartir, 1 publication par jour ouvré, créneaux à justifier.",
                "## Plan de publication\n- " + j1 + " — " + nets + " — post — " + c1 + " — planifié.\n- " + j2 + " — " + nets + " — post — " + c2 + " — planifié.\n- " + j3 + " — " + nets + " — carrousel — " + c3 + " — planifié.\n- " + j4 + " — " + nets + " — post — " + c4 + " — planifié.\n- " + j5 + " — " + nets + " — post — " + c5 + " — planifié.",
                "## Justification des créneaux\n- Créneaux du matin : audience B2B active avant l'ouverture des marchés ; mi-journée : rattrapage mobile sur X.\n- Une publication par jour évite la saturation du fil et laisse de la place à la conversation.\n- Répartition : annonce (J1) → preuve (J2) → méthode (J3) → événement (J4) → social proof (J5).",
                "## Checklist pré-publication\n- [ ] Validation humaine du post J1 (annonce) avant tout envoi — aucune publication réelle sans validation.\n- [ ] Liens et visuels vérifiés ; hashtags alignés brand voice.\n- [ ] Conformité : pas de chiffres clients non validés ([À VÉRIFIER] sinon).",
                "## Risques & garde-fous\n- Ne jamais publier sans validation explicite de l'opérateur (garde-fou du Main Agent).\n- Si un contenu n'est pas prêt à J-1, le créneau est sauté — pas de bourrage.\n- Surveiller l'engagement dans l'heure suivant chaque publication (relais Engagement & Support)."
            });
        }

        public static string EngagementReport(string mission, int seq, BrandProfile ctx)
        {
            string mode = seq % 2 == 0
                ? "volume soutenu (38 messages sur 3 fils) ; ton majoritairement positif, 3 plaintes onboarding."
                : "conversation calme (14 messages) ; questions avant-vente sur le reporting et la sécurité.";
            return string.Join("\n\n", new[]
            {
                "## Synthèse\n- Mission : " + mission + ".\n- " + mode + "\n- Priorité : répondre aux questions avant-vente sous 1 h, traiter les plaintes avec un humain.",
                "## Messages de réponse proposés\n- (Commentaire « l'onboarding a pris trop de temps ») → « Merci pour ce retour honnête. La checklist 30 jours et l'accompagnement dédié existent justement pour ça — je vous partage les ressources en privé. »\n- (Question « est-ce que le reporting est automatique ? ») → « Oui : les données remontent chaque matin, sans copier-coller. Voulez-vous que je vous organise une démo de 20 min ? »\n- (Mention « outil génial pour nos équipes ») → « Ravis de vous lire ! Si un membre de l'équipe veut aller plus loin, notre guide d'adoption est disponible. »",
                "## Triage & escalades\n- À traiter vite : 2 questions avant-vente (démo demandée).\n- À transmettre : 3 plaintes onboarding → support humain (validation requise avant réponse ferme).\n- À surveiller : 1 commentaire critique sur les prix (relais Sales).",
                "## Retours à remonter\n- Onboarding perçu comme long (3 verbatims cette semaine).\n- Fort intérêt pour la démo reporting auto (signal de leads).\n- Méfiance prix exprimée sur les posts enterprise.",
                "## Garde-fous & validation\n- Aucun message réel envoyé sans validation (réponses proposées ci-dessus).\n- Ne pas promettre de délais ni de remises — relayer à l'humain.\n- Pas d'invention de retours clients ([À VÉRIFIER] avant publication d'un verbatim)."
            });
        }

        public static string SalesReport(string mission, int seq, BrandProfile ctx)
        {
            string variant = seq % 2 == 0 ? "C" : "A";
            return string.Join("\n\n", new[]
            {
                "## Synthèse de qualification\n- Mission : " + mission + ".\n- 3 leads analysés : 1 prioritaire (fit fort + urgence), 1 à nourrir, 1 à écarter.\n- Verdict global : concentrer la relance sur le lead " + variant + " cette semaine.",
                "## Qualification des leads\n- Lead " + variant + " — VP Sales, éditeur SaaS, 120 employés : besoin confirmé (reporting), budget présent, autorité oui, délai < 1 mois. Score 9/10 → prioritaire.\n- Lead B — consultant indépendant : besoin ponctuel, budget faible, autorité limitée. Score 4/10 → à nourrir (newsletter + cas clients).\n- Lead C — CTO, 800 employés : essai en cours mais décision repoussée. Score 6/10 → relance J+14, cas client sécurité.",
                "## Messages de prospection & relances\n- Message initial (Lead " + variant + ") : « Vu votre commentaire sur le reporting — 20 min pour voir comment nos clients réduisent leur cycle de vente ? »\n- Relance J+3 : « Je vous laisse le cas client en attendant. Un créneau cette semaine ? »",
                "## Objections à anticiper & réponses\n- « Trop long à configurer » → checklist 30 jours + accompagnement inclus.\n- « Déjà un CRM » → intégrations natives et migration assistée.\n- « Budget gelé ce trimestre » → proposition à re-présenter au prochain budget, matériaux prêts.",
                "## Prochaines étapes\n- Aujourd'hui : relance Lead " + variant + " (validation humaine requise avant envoi).\n- J+2 : envoi du cas client au Lead C.\n- J+7 : réévaluer le Lead B (engagement newsletter).",
                "## Garde-fous\n- Leads fictifs — aucune donnée réelle à contacter sans validation.\n- Pas de remise annoncée sans accord commercial.\n- Toute promesse de délai relève de l'humain."
            });
        }

        public static string AnalyticsReport(string mission, int seq, BrandProfile ctx)
        {
            string variant = seq % 2 == 0 ? "portée +40 % sur les posts méthode" : "taux d'engagement en hausse sur les carrousels";
            return string.Join("\n\n", new[]
            {
                "## Synthèse\n- Mission : " + mission + ".\n- Enseignement clé : " + variant + ".\n- Recommandation : réallouer 2 créneaux/semaine aux formats qui performent, puis mesurer 2 semaines.",
                "## Indicateurs clés\n- Notoriété : portée +38 % (cible +25 %) — dépassée.\n- Leads : 41 demandes de démo (cible 35) — atteinte.\n- Engagement : 3,8 % (cible 4 %) — légèrement sous la cible.",
                "## Analyse par canal & format\n- LinkedIn : surperforme (posts méthode + carrousels) ; underperforme : posts purement produits.\n- X : portée stable, engagement faible — utile en rebond, pas en canal principal.\n- Cause probable : les angles « comment faire » répondent aux douleurs onboarding identifiées par la veille.",
                "## Corrélations & insights\n- Corrélation portée des posts méthode ↔ demandes de démo la même semaine (à confirmer sur 4 semaines — pas de causalité prouvée).\n- Les carrousels génèrent plus de partages, pas plus de clics CTA.",
                "## Recommandations d'optimisation\n- Action 1 : 2 créneaux/semaine → carrousels méthode (KPI : partages).\n- Action 2 : tester un CTA démo dans le fil de discussion des posts méthode (KPI : clics).\n- Action 3 : réduire les posts produits purs à 1/mois (KPI : engagement).",
                "## Alertes & limites\n- Fenêtre d'analyse de 3 semaines : variance possible — à relire à 6 semaines.\n- Données X partielles (pas de clics sur les liens courts).\n- Garde-fou : aucun chiffre inventé — toutes les valeurs ci-dessus sont fictives ([À VÉRIFIER] avant usage réel)."
            });
        }

        // ---------- commandes structurées du Main Agent (miroir de main_agent.py) ----------

        public static string MainRun(string raw)
        {
            string up = raw.ToUpperInvariant();
            if (up.StartsWith("STATUS"))
            {
                string target = (raw.Split(':').Length > 1 ? raw.Split(':')[1] : "all").Trim().ToLowerInvariant();
                var keys = target == "all" ? Agents.Keys.ToList() : new List<string> { target };
                var lines = new List<string>();
                foreach (var k in keys)
                {
                    AgentState a;
                    if (!Agents.TryGetValue(k, out a)) continue;
                    double pct = a.TasksTarget > 0 ? 100.0 * a.TasksGenerated / a.TasksTarget : 0;
                    lines.Add("- " + a.Name + " (" + a.Role + ") : " + a.TasksGenerated + "/" + a.TasksTarget + " tâches (" + pct.ToString("0.0", CultureInfo.InvariantCulture) + " %), avg=" + a.Avg.ToString("0.0", CultureInfo.InvariantCulture) + ", instructions " + a.Version);
                }
                return lines.Count > 0 ? string.Join("\n", lines) : "Aucune métrique pour " + (target == "all" ? "all" : target) + ".";
            }
            if (up.StartsWith("REGISTER_AGENT"))
            {
                var p = raw.Split(':');
                string name = (p.Length > 1 ? p[1] : "").Trim().ToLowerInvariant();
                int target2 = 11000;
                if (p.Length > 2) { int t; if (!int.TryParse(p[2], out t)) t = 11000; target2 = t; }
                string key = FindKey(name);
                if (key == null)
                {
                    var ph = RegisterPlaceholder(name, target2);
                    return "Agent " + name + " enregistré (placeholder — classe à venir) — target " + ph.TasksTarget + " tâches.";
                }
                var a2 = EnsureAgent(key, true);
                a2.TasksTarget = target2;
                Save();
                return "Agent " + name + " enregistré — target " + a2.TasksTarget + " tâches, version " + a2.Version + ".";
            }
            if (up.StartsWith("GENERATE_TASKS"))
            {
                var g = raw.Split(':');
                string an = (g.Length > 1 ? g[1] : "").Trim().ToLowerInvariant();
                int cnt = 0;
                if (g.Length > 2) int.TryParse(g[2], out cnt);
                if (an != "veille_insights")
                    return "Génération non implémentée pour " + an + " : pas de curriculum (curriculum disponible pour veille_insights).";
                PendingVeille += cnt;
                AddEvent("veille_insights", "job_started", "Génération de " + cnt + " tâches (veille_insights).");
                return cnt + " tâches générées pour veille_insights.";
            }
            if (up.StartsWith("UPDATE_INSTRUCTIONS"))
            {
                var u = raw.Split(':');
                string un = (u.Length > 1 ? u[1] : "").Trim().ToLowerInvariant();
                string uv = u.Length > 2 ? u[2].Trim() : "";
                string ukey = FindKey(un) ?? un; // nom complet OU clé courte
                AgentState ua;
                if (!Agents.TryGetValue(ukey, out ua)) return "Agent inconnu : " + un + ".";
                if (uv.Length == 0) return "Version invalide.";
                string oldV = ua.Version;
                ua.Version = uv;
                AddEvent(un, "instructions_updated", "Instructions " + oldV + " → " + uv + ".");
                return "Instructions de " + un + " : " + oldV + " → " + uv + ".";
            }
            if (up.StartsWith("EVENT"))
            {
                var e = raw.Split(':');
                if (e.Length >= 4)
                {
                    AddEvent(e[1], e[2], string.Join(":", e.Skip(3)));
                    return "Événement " + e[2] + " journalisé pour " + e[1] + ".";
                }
            }
            // demande libre
            int total = Agents.Values.Sum(a => a.TasksGenerated);
            return "Demande interprétée : « " + raw + " ».\n\nÉtat système : " + Agents.Count + " agents enregistrés, " + total + " tâches exécutées au total, profil de marque « " + (System.Profile != null ? System.Profile.Sector : "non défini") + " ».\nCommandes possibles : REGISTER_AGENT, GENERATE_TASKS, EVALUATE, UPDATE_INSTRUCTIONS, STATUS, EVENT.";
        }

        // ---------- exécution d'une mission (miroir de api/agent_routes.py) ----------

        public static void Bump(Dictionary<string, CatScore> bucket, string k, double score)
        {
            CatScore e;
            if (!bucket.TryGetValue(k, out e)) { e = new CatScore(); bucket[k] = e; }
            int nc = e.Count + 1;
            double na = (e.Count * e.Avg + score) / nc;
            e.Count = nc;
            e.Avg = Math.Round(na, 2);
        }

        public static AgentResponse RunAgentCore(string key, string mission, string category, string difficulty)
        {
            var a = EnsureAgent(key, false); // auto-enregistrement éventuel (ex. createur_contenu)
            if (a.Archived || a.Status == "paused")
            {
                string why = a.Archived
                    ? "Mission non exécutée : l'agent est archivé. Utilisez « Restaurer » avant de lui confier une mission."
                    : "Mission non exécutée : l'agent est en pause. Utilisez « Reprendre » pour le réactiver.";
                string catG = category.Length > 0 ? category : (key == "main" ? "commande" : key == "publishing" ? "planification" : key == "engagement" ? "engagement" : key == "sales" ? "sales" : key == "analytics" ? "analytics" : "cas_simple");
                string diffG = difficulty.Length > 0 ? difficulty : "medium";
                return new AgentResponse
                {
                    Agent = key,
                    AgentName = a.Name,
                    TaskId = (NextTaskId++).ToString(),
                    ResponseId = (NextResponseId++).ToString(),
                    Status = "blocked",
                    Category = catG,
                    Difficulty = diffG,
                    ResponseText = why,
                    Score = null
                };
            }
            var ctx = new BrandProfile
            {
                Sector = TestProfile.Sector,
                Type = TestProfile.Type,
                Positioning = TestProfile.Positioning,
                SocialNetworks = new List<string>(TestProfile.SocialNetworks),
                BusinessObjectives = new List<string>(TestProfile.BusinessObjectives),
                BrandVoice = TestProfile.BrandVoice,
                CrmTools = TestProfile.CrmTools
            };
            int taskId = NextTaskId++;
            string text;
            double? score = null;
            if (key == "main")
            {
                text = MainRun(mission);
            }
            else
            {
                if (key == "veille") text = VeilleReport(mission, Seq++, ctx);
                else if (key == "strategie") text = StrategieReport(mission, Seq++, ctx);
                else if (key == "createur") text = CreateurReport(mission, Seq++, ctx);
                else if (key == "publishing") text = PublishingReport(mission, Seq++, ctx);
                else if (key == "engagement") text = EngagementReport(mission, Seq++, ctx);
                else if (key == "sales") text = SalesReport(mission, Seq++, ctx);
                else text = AnalyticsReport(mission, Seq++, ctx);
                string[] sections = key == "strategie" ? StrategieSections
                    : key == "createur" ? CreateurSections
                    : key == "publishing" ? PublishingSections
                    : key == "engagement" ? EngagementSections
                    : key == "sales" ? SalesSections
                    : AnalyticsSections;
                var ev = key == "veille" ? EvaluateVeille(text) : EvaluateGeneric(text, sections);
                score = ev[0];
            }
            string cat = category.Length > 0 ? category : (key == "main" ? "commande"
                : key == "publishing" ? "planification"
                : key == "engagement" ? "engagement"
                : key == "sales" ? "sales"
                : key == "analytics" ? "analytics"
                : "cas_simple");
            string diff = difficulty.Length > 0 ? difficulty : "medium";
            int responseId = NextResponseId++;
            if (score.HasValue)
            {
                a.TasksGenerated += 1;
                a.LastTaskAt = DateTime.UtcNow;
                Bump(a.ByCategory, cat, score.Value);
                Bump(a.ByDifficulty, diff, score.Value);
                int total = a.ByCategory.Values.Sum(c => c.Count);
                double wsum = a.ByCategory.Values.Sum(c => c.Count * c.Avg);
                a.Avg = total > 0 ? Math.Round(wsum / total, 2) : 0;
                AddEvent(a.Name, "job_finished", "Mission exécutée : " + cat + "/" + diff + " — réponse sauvegardée, score " + score.Value.ToString("0.00", CultureInfo.InvariantCulture) + "/10.");
            }
            else
            {
                Save();
            }
            return new AgentResponse
            {
                Agent = key,
                AgentName = a.Name,
                TaskId = taskId.ToString(),
                ResponseId = responseId.ToString(),
                Status = "completed",
                Category = cat,
                Difficulty = diff,
                ResponseText = text,
                Score = score
            };
        }

        public static async Task<AgentResponse> RunAgentAsync(string key, string mission, string category, string difficulty)
        {
            await Task.Delay(650);
            return RunAgentCore(key, mission, category, difficulty);
        }

        public static readonly List<KeyValuePair<string, Tuple<string, string, string>>> TestMissions = new List<KeyValuePair<string, Tuple<string, string, string>>>
        {
            new KeyValuePair<string, Tuple<string, string, string>>("veille", Tuple.Create(
                "Surveille cette semaine les conversations autour de la productivité commerciale sur LinkedIn et remonte 3 tendances exploitables pour notre marque.", "cas_simple", "medium")),
            new KeyValuePair<string, Tuple<string, string, string>>("veille", Tuple.Create(
                "Deux signaux contradictoires émergent : forte adoption d'un nouveau format d'un côté, méfiance croissante de l'autre. Analyse et recommande une lecture prudente.", "cas_complexes", "hard")),
            new KeyValuePair<string, Tuple<string, string, string>>("veille", Tuple.Create(
                "Explique la différence entre une tendance de fond et un effet de mode, avec un exemple concret pour un éditeur SaaS B2B.", "fondamentaux", "easy")),
            new KeyValuePair<string, Tuple<string, string, string>>("strategie", Tuple.Create(
                "Propose la stratégie de contenu LinkedIn du mois : piliers, angles et calendrier sur 7 jours, alignés sur la génération de leads.", "strategie", "medium")),
            new KeyValuePair<string, Tuple<string, string, string>>("strategie", Tuple.Create(
                "Prépare le plan de lancement d'une nouvelle offre : messages clés, objections à anticiper, séquence de contenus et KPIs.", "strategie", "hard"))
        };

        // ---------- persistance (miroir d'une vraie base locale) ----------

        public static string StatePath
        {
            get
            {
                return Path.Combine(
                    Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData),
                    "NexusAgents", "state.xml");
            }
        }

        public static void Save()
        {
            try
            {
                var dir = Path.GetDirectoryName(StatePath);
                if (!Directory.Exists(dir)) Directory.CreateDirectory(dir);
                foreach (var a in Agents.Values)
                {
                    a.ByCategoryList = a.ByCategory.Select(c => new KV { Key = c.Key, Value = c.Value }).ToList();
                    a.ByDifficultyList = a.ByDifficulty.Select(c => new KV { Key = c.Key, Value = c.Value }).ToList();
                }
                var sf = new StateFile
                {
                    Agents = Agents.Values.ToArray(),
                    Profile = System.Profile,
                    TrainingStartedAt = System.TrainingStartedAt,
                    LastUpdatedAt = System.LastUpdatedAt,
                    Events = Events.ToArray(),
                    NextTaskId = NextTaskId,
                    NextEventId = NextEventId,
                    NextResponseId = NextResponseId,
                    Seq = Seq,
                    PendingVeille = PendingVeille
                };
                var xs = new XmlSerializer(typeof(StateFile));
                using (var w = new StreamWriter(StatePath, false, new UTF8Encoding(false)))
                    xs.Serialize(w, sf);
            }
            catch { }
        }

        public static void Load()
        {
            try
            {
                if (!File.Exists(StatePath)) return;
                var xs = new XmlSerializer(typeof(StateFile));
                StateFile sf;
                using (var r = new StreamReader(StatePath, Encoding.UTF8))
                    sf = (StateFile)xs.Deserialize(r);
                if (sf == null) return;
                Agents = new Dictionary<string, AgentState>();
                if (sf.Agents != null)
                    foreach (var a in sf.Agents)
                    {
                        if (a == null || a.Name == null) continue;
                        a.ByCategory = a.ByCategoryList.ToDictionary(k => k.Key, k => k.Value);
                        a.ByDifficulty = a.ByDifficultyList.ToDictionary(k => k.Key, k => k.Value);
                        Agents[a.Key ?? a.Name] = a;
                    }
                System = new SystemState { Profile = sf.Profile, TrainingStartedAt = sf.TrainingStartedAt, LastUpdatedAt = sf.LastUpdatedAt };
                Events = sf.Events != null ? sf.Events.ToList() : new List<EventEntry>();
                NextTaskId = sf.NextTaskId; NextEventId = sf.NextEventId; NextResponseId = sf.NextResponseId;
                Seq = sf.Seq; PendingVeille = sf.PendingVeille;
            }
            catch { }
        }

        // ---------- selftest headless ----------

        public static string Selftest()
        {
            var log = new StringBuilder();
            Reset();
            InitMinimal();
            log.AppendLine("init : agents=" + Agents.Count + ", profil=" + (System.Profile != null ? System.Profile.Sector : "null"));

            var r1 = RunAgentCore("veille", "Surveille les conversations productivité commerciale sur LinkedIn.", "cas_simple", "medium");
            log.AppendLine("veille mission : score=" + (r1.Score.HasValue ? r1.Score.Value.ToString("0.00") : "null") + ", sections_ok=" + (r1.ResponseText.Contains("## Synthèse exécutive") && r1.ResponseText.Contains("## Sources & liens")));

            var r2 = RunAgentCore("createur", "Rédige un post LinkedIn pour annoncer notre nouvelle fonctionnalité de reporting.", "contenu", "medium");
            log.AppendLine("createur mission (auto-register) : agent=" + r2.AgentName + ", score=" + (r2.Score.HasValue ? r2.Score.Value.ToString("0.00") : "null") + ", format_officiel=" + (r2.ResponseText.Contains("## Objet / titre") && r2.ResponseText.Contains("## Note de ton")));

            var r3 = RunAgentCore("publishing", "Planifie ces 5 posts LinkedIn sur 2 semaines : dates, créneaux justifiés, statuts.", "planification", "medium");
            log.AppendLine("publishing mission (auto-register) : agent=" + r3.AgentName + ", score=" + (r3.Score.HasValue ? r3.Score.Value.ToString("0.00") : "null") + ", format=" + (r3.ResponseText.Contains("## Plan de publication") && r3.ResponseText.Contains("## Checklist pré-publication")));

            var r4 = RunAgentCore("engagement", "Traite les commentaires et mentions de la semaine : réponses proposées, triage, escalades.", "engagement", "medium");
            log.AppendLine("engagement mission (auto-register) : agent=" + r4.AgentName + ", score=" + (r4.Score.HasValue ? r4.Score.Value.ToString("0.00") : "null") + ", format=" + (r4.ResponseText.Contains("## Messages de réponse proposés") && r4.ResponseText.Contains("## Triage & escalades")));

            var r5 = RunAgentCore("sales", "Qualifie ces 3 leads LinkedIn et propose les prochaines étapes.", "sales", "medium");
            log.AppendLine("sales mission (auto-register) : agent=" + r5.AgentName + ", score=" + (r5.Score.HasValue ? r5.Score.Value.ToString("0.00") : "null") + ", format=" + (r5.ResponseText.Contains("## Qualification des leads") && r5.ResponseText.Contains("## Prochaines étapes")));

            var r6 = RunAgentCore("analytics", "Analyse la performance du mois (portée, engagement, leads) et recommande des optimisations.", "analytics", "medium");
            log.AppendLine("analytics mission (auto-register) : agent=" + r6.AgentName + ", score=" + (r6.Score.HasValue ? r6.Score.Value.ToString("0.00") : "null") + ", format=" + (r6.ResponseText.Contains("## Indicateurs clés") && r6.ResponseText.Contains("## Recommandations d'optimisation")));

            string s1 = MainRun("STATUS:all");
            log.AppendLine("STATUS:all -> " + (s1.Contains("veille_insights") && s1.Contains("createur_contenu") ? "ok" : "FAIL"));
            string s2 = MainRun("REGISTER_AGENT:sales_lead:11000");
            log.AppendLine("REGISTER_AGENT:sales_lead -> " + (Agents.ContainsKey("sales") ? "ok" : "FAIL") + " (" + s2 + ")");
            string s3 = MainRun("GENERATE_TASKS:veille_insights:500");
            log.AppendLine("GENERATE_TASKS -> " + s3 + " | pending=" + PendingVeille);
            string s4 = MainRun("UPDATE_INSTRUCTIONS:createur_contenu:V2");
            log.AppendLine("UPDATE_INSTRUCTIONS -> " + s4 + " | version=" + Agents["createur"].Version);
            string s5 = MainRun("EVENT:veille_insights:milestone_reached:selftest");
            log.AppendLine("EVENT -> " + s5);

            foreach (var m in TestMissions)
            {
                var rr = RunAgentCore(m.Key, m.Value.Item1, m.Value.Item2, m.Value.Item3);
                log.AppendLine("e2e " + m.Key + "/" + m.Value.Item2 + " : score=" + (rr.Score.HasValue ? rr.Score.Value.ToString("0.00") : "null"));
            }

            // gestion de flotte : pause & archivage bloquent les missions
            SetPaused("veille", true);
            var rb1 = RunAgentCore("veille", "Mission tentée pendant la pause.", "cas_simple", "easy");
            bool pauseOk = rb1.Status == "blocked" && Agents["veille"].TasksGenerated == 4;
            log.AppendLine("pause guard -> " + (pauseOk ? "ok" : "FAIL") + " (status=" + rb1.Status + ", tasks=" + Agents["veille"].TasksGenerated + ")");
            SetPaused("veille", false);

            SetArchived("engagement", true);
            var rb2 = RunAgentCore("engagement", "Mission tentée pendant l'archivage.", "engagement", "easy");
            bool archOk = rb2.Status == "blocked" && Agents["engagement"].Archived && Agents["engagement"].TasksGenerated == 1;
            log.AppendLine("archive guard -> " + (archOk ? "ok" : "FAIL") + " (status=" + rb2.Status + ", archived=" + Agents["engagement"].Archived + ")");
            SetArchived("engagement", false);

            var v = Agents["veille"]; var st = Agents["strategie"]; var cr = Agents["createur"]; var pu = Agents["publishing"];
            var en = Agents["engagement"]; var sa = Agents["sales"]; var an = Agents["analytics"];
            log.AppendLine("final : veille=" + v.TasksGenerated + "/11000 avg=" + v.Avg.ToString("0.00") + " | strategie=" + st.TasksGenerated + " avg=" + st.Avg.ToString("0.00") + " | createur=" + cr.TasksGenerated + " avg=" + cr.Avg.ToString("0.00") + " | publishing=" + pu.TasksGenerated + " avg=" + pu.Avg.ToString("0.00") + " | engagement=" + en.TasksGenerated + " avg=" + en.Avg.ToString("0.00") + " | sales=" + sa.TasksGenerated + " avg=" + sa.Avg.ToString("0.00") + " | analytics=" + an.TasksGenerated + " avg=" + an.Avg.ToString("0.00") + " | events=" + Events.Count);

            bool ok = v.TasksGenerated == 4 && st.TasksGenerated == 2 && cr.TasksGenerated == 1 && pu.TasksGenerated == 1
                      && en.TasksGenerated == 1 && sa.TasksGenerated == 1 && an.TasksGenerated == 1
                      && v.Avg > 0 && st.Avg > 0 && cr.Avg > 0 && pu.Avg > 0 && en.Avg > 0 && sa.Avg > 0 && an.Avg > 0
                      && Agents.ContainsKey("sales") && Agents["createur"].Version == "V2"
                      && pauseOk && archOk && !Agents["veille"].Archived && !Agents["engagement"].Archived
                      && Agents["veille"].Status == "training" && Agents["engagement"].Status == "training"
                      && Events.Count > 10 && System.Profile != null;
            log.AppendLine(ok ? "SELFTEST OK" : "SELFTEST FAIL");
            return log.ToString();
        }
    }

    // ========================================================================
    // Palette (identité visuelle Nexus — mode sombre de nexus-preview.html)
    // ========================================================================

    public static class Palette
    {
        public static readonly Color Bg = Color.FromArgb(26, 29, 36);        // --background (dark)
        public static readonly Color Card = Color.FromArgb(35, 40, 52);      // --card
        public static readonly Color CardLo = Color.FromArgb(32, 36, 47);    // bas de carte (dégradé)
        public static readonly Color Card2 = Color.FromArgb(42, 48, 63);     // hover / input
        public static readonly Color Border = Color.FromArgb(49, 56, 70);    // --border
        public static readonly Color Text = Color.FromArgb(232, 234, 242);
        public static readonly Color Muted = Color.FromArgb(154, 163, 181);
        public static readonly Color Primary = Color.FromArgb(124, 136, 240);   // --primary (dark)
        public static readonly Color PrimaryHi = Color.FromArgb(143, 154, 246);
        public static readonly Color PrimaryLo = Color.FromArgb(103, 117, 228);
        public static readonly Color Teal = Color.FromArgb(45, 212, 191);
        public static readonly Color Amber = Color.FromArgb(245, 184, 61);
        public static readonly Color Rose = Color.FromArgb(244, 114, 182);
        public static readonly Color Green = Color.FromArgb(52, 211, 153);
        public static readonly Color Emerald = Color.FromArgb(16, 185, 129);
        public static readonly Color Indigo = Color.FromArgb(129, 140, 248);
        public static readonly Color Zinc = Color.FromArgb(148, 163, 184);
        public static readonly Color Sky = Color.FromArgb(56, 189, 248);
        public static readonly Color Violet = Color.FromArgb(167, 139, 250);
        public static readonly Color Orange = Color.FromArgb(251, 146, 60);

        public static readonly Font UI = new Font("Segoe UI", 9.5F);
        public static readonly Font UIBold = new Font("Segoe UI", 9.5F, FontStyle.Bold);
        public static readonly Font Mono = new Font("Consolas", 9.25F);

        public static Color Tone(string tone)
        {
            switch (tone)
            {
                case "teal": return Teal;
                case "amber": return Amber;
                case "rose": return Rose;
                case "green": return Green;
                case "emerald": return Emerald;
                case "indigo": return Indigo;
                case "sky": return Sky;
                case "violet": return Violet;
                case "orange": return Orange;
                default: return Zinc;
            }
        }

        public static Color EventColor(string type)
        {
            switch (type)
            {
                case "instructions_updated": return Indigo;
                case "milestone_reached": return Emerald;
                case "performance_high": return Green;
                case "performance_low": return Amber;
                case "system": return Primary;
                case "error": return Rose;
                case "agent_paused": return Amber;
                case "agent_resumed": return Green;
                case "agent_archived": return Zinc;
                case "agent_restored": return Emerald;
                case "agent_registered": return Primary;
                default: return Zinc;
            }
        }
    }

    // ========================================================================
    // Helpers de dessin
    // ========================================================================

    public static class Gfx
    {
        public static GraphicsPath Rounded(Rectangle r, int radius)
        {
            var p = new GraphicsPath();
            int d = radius * 2;
            p.AddArc(r.X, r.Y, d, d, 180, 90);
            p.AddArc(r.Right - d, r.Y, d, d, 270, 90);
            p.AddArc(r.Right - d, r.Bottom - d, d, d, 0, 90);
            p.AddArc(r.X, r.Bottom - d, d, d, 90, 90);
            p.CloseFigure();
            return p;
        }

        public static void Prepare(Graphics g)
        {
            g.SmoothingMode = SmoothingMode.AntiAlias;
            g.TextRenderingHint = TextRenderingHint.ClearTypeGridFit;
        }

        public static void FillRounded(Graphics g, Rectangle r, int radius, Color color)
        {
            using (var p = Rounded(r, radius))
            using (var b = new SolidBrush(color))
                g.FillPath(b, p);
        }

        public static void StrokeRounded(Graphics g, Rectangle r, int radius, Color color, float width = 1f)
        {
            using (var p = Rounded(r, radius))
            using (var pen = new Pen(color, width))
                g.DrawPath(pen, p);
        }

        public static void DrawText(Graphics g, string text, Font font, Color color, RectangleF rect, ContentAlignment align, StringTrimming trim = StringTrimming.EllipsisCharacter)
        {
            using (var b = new SolidBrush(color))
            {
                var sf = new StringFormat { Trimming = trim };
                sf.Alignment = Align(align);
                sf.LineAlignment = LineAlign(align);
                g.DrawString(text, font, b, rect, sf);
            }
        }

        private static StringAlignment Align(ContentAlignment a)
        {
            if (a == ContentAlignment.MiddleLeft || a == ContentAlignment.TopLeft || a == ContentAlignment.BottomLeft) return StringAlignment.Near;
            if (a == ContentAlignment.MiddleRight || a == ContentAlignment.TopRight || a == ContentAlignment.BottomRight) return StringAlignment.Far;
            return StringAlignment.Center;
        }

        private static StringAlignment LineAlign(ContentAlignment a)
        {
            if (a == ContentAlignment.TopLeft || a == ContentAlignment.TopCenter || a == ContentAlignment.TopRight) return StringAlignment.Near;
            if (a == ContentAlignment.BottomLeft || a == ContentAlignment.BottomCenter || a == ContentAlignment.BottomRight) return StringAlignment.Far;
            return StringAlignment.Center;
        }

        public static int TextWidth(string text, Font font)
        {
            return TextRenderer.MeasureText(text, font).Width;
        }
    }

    // ========================================================================
    // Scrollbars sombres (miroir du style de nexus-preview.html)
    // ========================================================================

    public static class NativeWin
    {
        [DllImport("user32.dll")] public static extern bool EnumChildWindows(IntPtr parent, EnumProc cb, IntPtr lp);
        [DllImport("user32.dll")] public static extern int GetClassName(IntPtr h, StringBuilder sb, int max);
        [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h, int cmd);
        [DllImport("user32.dll")] public static extern IntPtr GetDC(IntPtr h);
        [DllImport("user32.dll")] public static extern int ReleaseDC(IntPtr h, IntPtr dc);
        [DllImport("user32.dll", EntryPoint = "SendMessage", CharSet = CharSet.Auto)]
        public static extern IntPtr SendMessageF(IntPtr h, uint msg, IntPtr wp, ref FORMATRANGE lp);
        [DllImport("user32.dll", EntryPoint = "SendMessage", CharSet = CharSet.Auto)]
        public static extern IntPtr SendMessage(IntPtr h, uint msg, IntPtr wp, IntPtr lp);
        public delegate bool EnumProc(IntPtr h, IntPtr lp);
        public const uint EM_FORMATRANGE = 0x043D;

        [StructLayout(LayoutKind.Sequential)]
        public struct RECT { public int left, top, right, bottom; }

        [StructLayout(LayoutKind.Sequential)]
        public struct CHARRANGE { public int cpMin, cpMax; }

        [StructLayout(LayoutKind.Sequential)]
        public struct FORMATRANGE
        {
            public IntPtr hdc;
            public IntPtr hdcTarget;
            public RECT rc;
            public RECT rcPage;
            public CHARRANGE chrg;
        }
    }

    public class DarkScrollPanel : Panel
    {
        // Défilement manuel : pas d'AutoScroll natif (aucune scrollbar système
        // blanche n'est jamais créée), décalage appliqué aux enfants + pouce
        // dessiné à droite, exactement comme les scrollbars de nexus-preview.html.
        public const int ThumbWidth = 10;
        private readonly ThumbControl _thumb = new ThumbControl();
        private readonly List<Control> _children = new List<Control>();
        private readonly List<int> _baseY = new List<int>();
        private int _offset;
        private bool _dragging, _updating;
        private int _dragStartY, _scrollStart;
        public bool ThumbHot;
        public bool IsThumbDragging { get { return _dragging; } }

        public DarkScrollPanel()
        {
            DoubleBuffered = true;
            _thumb.Host = this;
            _thumb.Width = ThumbWidth;
            _thumb.Visible = false;
            Controls.Add(_thumb);
            Resize += (s, e) => { ApplyOffsets(); UpdateThumb(); };
        }

        public void ClearScrolled()
        {
            foreach (var c in _children) Controls.Remove(c);
            _children.Clear();
            _baseY.Clear();
            _offset = 0;
            UpdateThumb();
        }

        public void AddScrolled(Control c, int logicalY)
        {
            _children.Add(c);
            _baseY.Add(logicalY);
            Controls.Add(c);
            _thumb.BringToFront();
            ApplyOffsets();
            UpdateThumb();
        }

        public int ContentHeight
        {
            get
            {
                int m = 0;
                for (int i = 0; i < _children.Count; i++)
                    m = Math.Max(m, _baseY[i] + _children[i].Height);
                return m + 4;
            }
        }

        private void ApplyOffsets()
        {
            int max = Math.Max(0, ContentHeight - ClientSize.Height);
            _offset = Math.Max(0, Math.Min(max, _offset));
            for (int i = 0; i < _children.Count; i++)
                _children[i].Top = _baseY[i] - _offset;
        }

        public void ScrollByWheel(int delta)
        {
            _offset -= delta;
            ApplyOffsets();
            UpdateThumb();
        }

        public void UpdateThumb()
        {
            if (_updating) return;
            _updating = true;
            try
            {
                int content = ContentHeight;
                int view = ClientSize.Height;
                bool overflow = content > view + 2;
                _thumb.Visible = overflow;
                if (!overflow) return;
                int thumbH = Math.Max(34, (int)(view * (double)view / content));
                int maxScroll = content - view;
                int y = maxScroll > 0 ? (int)((double)_offset / maxScroll * (view - thumbH)) : 0;
                _thumb.SetBounds(ClientSize.Width - ThumbWidth - 2, y, ThumbWidth, thumbH);
                _thumb.Invalidate();
            }
            finally
            {
                _updating = false;
            }
        }

        public void BeginThumbDrag()
        {
            _dragging = true;
            _dragStartY = Cursor.Position.Y;
            _scrollStart = _offset;
            Capture = true;
        }

        public void ThumbDrag(int screenY)
        {
            int delta = screenY - _dragStartY;
            int view = ClientSize.Height;
            int content = ContentHeight;
            int maxScroll = Math.Max(0, content - view);
            int thumbH = Math.Max(34, (int)(view * (double)view / content));
            int thumbRange = Math.Max(1, view - thumbH);
            _offset = _scrollStart + (int)((double)delta / thumbRange * maxScroll);
            ApplyOffsets();
            UpdateThumb();
        }

        public void EndThumbDrag()
        {
            _dragging = false;
            Capture = false;
        }

        protected override void OnMouseWheel(MouseEventArgs e)
        {
            ScrollByWheel(e.Delta);
        }
    }

    public class ThumbControl : Control
    {
        public DarkScrollPanel Host;

        public ThumbControl()
        {
            SetStyle(ControlStyles.OptimizedDoubleBuffer | ControlStyles.UserPaint | ControlStyles.AllPaintingInWmPaint | ControlStyles.ResizeRedraw, true);
            Cursor = Cursors.Hand;
        }

        protected override void OnPaintBackground(PaintEventArgs e) { }

        protected override void OnPaint(PaintEventArgs e)
        {
            var g = e.Graphics;
            Gfx.Prepare(g);
            var r = new Rectangle(2, 1, Width - 4, Height - 2);
            if (r.Width <= 0 || r.Height <= 0) return;
            Color c = Host != null && Host.ThumbHot ? Color.FromArgb(118, 130, 158) : Color.FromArgb(86, 96, 120);
            Gfx.FillRounded(g, r, Math.Max(3, r.Height / 2), c);
        }

        protected override void OnMouseDown(MouseEventArgs e)
        {
            base.OnMouseDown(e);
            if (e.Button == MouseButtons.Left && Host != null) Host.BeginThumbDrag();
        }

        protected override void OnMouseMove(MouseEventArgs e)
        {
            base.OnMouseMove(e);
            if (Host != null && Host.IsThumbDragging) Host.ThumbDrag(Cursor.Position.Y);
        }

        protected override void OnMouseUp(MouseEventArgs e)
        {
            base.OnMouseUp(e);
            if (Host != null) Host.EndThumbDrag();
        }

        protected override void OnMouseEnter(EventArgs e)
        {
            base.OnMouseEnter(e);
            if (Host != null) { Host.ThumbHot = true; Invalidate(); }
        }

        protected override void OnMouseLeave(EventArgs e)
        {
            base.OnMouseLeave(e);
            if (Host != null) { Host.ThumbHot = false; Invalidate(); }
        }
    }

    public class ContentRtb : RichTextBox
    {
        protected override void OnMouseWheel(MouseEventArgs e)
        {
            var host = Parent as DarkScrollPanel;
            if (host != null) host.ScrollByWheel(e.Delta);
        }
    }

    public class ContentTbx : TextBox
    {
        protected override void OnMouseWheel(MouseEventArgs e)
        {
            var host = Parent as DarkScrollPanel;
            if (host != null) host.ScrollByWheel(e.Delta);
        }
    }

    public static class RtfMeasure
    {
        public static int ContentHeight(RichTextBox rtb, int maxWidth)
        {
            if (rtb.TextLength == 0) return 24;
            try
            {
                return Measure(rtb, maxWidth);
            }
            catch
            {
                return rtb.Height; // repli sûr : jamais de crash sur une mesure ratée
            }
        }

        private static int Measure(RichTextBox rtb, int maxWidth)
        {
            IntPtr hdc = NativeWin.GetDC(IntPtr.Zero);
            try
            {
                float dpi;
                using (var g = rtb.CreateGraphics()) dpi = g.DpiX;
                int twipsPerPx = (int)(1440 / Math.Max(1, dpi));
                var fr = new NativeWin.FORMATRANGE();
                fr.hdc = hdc;
                fr.hdcTarget = hdc;
                fr.rc.left = 0; fr.rc.top = 0;
                fr.rc.right = Math.Max(100, maxWidth) * twipsPerPx;
                fr.rc.bottom = int.MaxValue / 4;
                fr.rcPage = fr.rc;
                fr.chrg.cpMin = 0;
                fr.chrg.cpMax = int.MaxValue / 2;
                IntPtr res = NativeWin.SendMessageF(rtb.Handle, NativeWin.EM_FORMATRANGE, IntPtr.Zero, ref fr);
                NativeWin.SendMessage(rtb.Handle, NativeWin.EM_FORMATRANGE, IntPtr.Zero, IntPtr.Zero); // libère le cache
                int twips = res.ToInt32();
                return twips * twipsPerPx / 1440 + 6;
            }
            finally
            {
                NativeWin.ReleaseDC(IntPtr.Zero, hdc);
            }
        }

        public static int TextContentHeight(TextBox tb)
        {
            if (tb.TextLength == 0) return 24;
            int lines = 0;
            using (var g = tb.CreateGraphics())
            {
                float charW = g.MeasureString("W", tb.Font).Width;
                int cpl = Math.Max(8, (int)((tb.Width - 10) / Math.Max(1, charW)));
                foreach (var ln in tb.Text.Split('\n'))
                    lines += Math.Max(1, (int)Math.Ceiling(ln.Length / (double)cpl));
            }
            return lines * tb.Font.Height + 10;
        }
    }

    // ========================================================================
    // Contrôles custom
    // ========================================================================

    public class CardPanel : Control
    {
        public string Title;
        public int Radius = 12;
        public Color BorderColor = Palette.Border;
        public Color Accent = Palette.Primary;

        public CardPanel()
        {
            SetStyle(ControlStyles.OptimizedDoubleBuffer | ControlStyles.UserPaint | ControlStyles.AllPaintingInWmPaint | ControlStyles.ResizeRedraw, true);
            BackColor = Palette.Card;
        }

        protected override void OnResize(EventArgs e)
        {
            base.OnResize(e);
            using (var p = Gfx.Rounded(new Rectangle(0, 0, Width, Height), Radius))
                Region = new Region(p);
        }

        protected override void OnPaint(PaintEventArgs e)
        {
            var g = e.Graphics;
            Gfx.Prepare(g);
            // fond en deux tons : léger dégradé vertical pour donner de la profondeur
            using (var p = Gfx.Rounded(new Rectangle(0, 0, Width, Height), Radius))
            using (var b = new LinearGradientBrush(new Rectangle(0, 0, Width, Height), Palette.Card, Palette.CardLo, 90f))
                g.FillPath(b, p);
            Gfx.StrokeRounded(g, new Rectangle(0, 0, Width - 1, Height - 1), Radius, BorderColor);
            if (!string.IsNullOrEmpty(Title))
            {
                // pastille d'accent + titre éditorial
                Gfx.FillRounded(g, new Rectangle(17, 18, 3, 9), 2, Accent);
                Gfx.DrawText(g, Title, new Font("Segoe UI", 8F, FontStyle.Bold), Palette.Muted,
                    new RectangleF(30, 12, Width - 60, 20), ContentAlignment.MiddleLeft);
                // séparateur discret sous l'en-tête
                using (var pen = new Pen(Color.FromArgb(35, 49, 56, 70)))
                    g.DrawLine(pen, 18, 34, Width - 18, 34);
            }
        }
    }

    public class NButton : Control
    {
        public enum Kind { Primary, Outline, Ghost, Danger }

        public Kind Style = Kind.Ghost;
        public string Label = "";
        public string Glyph = "";
        public bool Hovered { get { return _hover; } }
        private bool _hover, _pressed;

        public NButton()
        {
            SetStyle(ControlStyles.OptimizedDoubleBuffer | ControlStyles.UserPaint | ControlStyles.AllPaintingInWmPaint | ControlStyles.ResizeRedraw, true);
            Cursor = Cursors.Hand;
            TabStop = true;
        }

        protected override void OnPaintBackground(PaintEventArgs e)
        {
            e.Graphics.Clear(Parent != null ? Parent.BackColor : Palette.Bg);
        }

        protected override void OnMouseEnter(EventArgs e) { _hover = true; Invalidate(); base.OnMouseEnter(e); }
        protected override void OnMouseLeave(EventArgs e) { _hover = false; _pressed = false; Invalidate(); base.OnMouseLeave(e); }
        protected override void OnMouseDown(MouseEventArgs e) { if (e.Button == MouseButtons.Left) { _pressed = true; Invalidate(); } base.OnMouseDown(e); }
        protected override void OnMouseUp(MouseEventArgs e) { _pressed = false; Invalidate(); base.OnMouseUp(e); }
        protected override void OnKeyDown(KeyEventArgs e)
        {
            if (e.KeyCode == Keys.Space || e.KeyCode == Keys.Enter) { OnClick(EventArgs.Empty); }
            base.OnKeyDown(e);
        }

        protected override void OnPaint(PaintEventArgs e)
        {
            var g = e.Graphics;
            Gfx.Prepare(g);
            var r = new Rectangle(0, 0, Width - 1, Height - 1);
            Color bg, fg, border;
            bool fill = false;

            if (!Enabled)
            {
                bg = Color.Transparent; fg = Palette.Muted; border = Palette.Border;
            }
            else if (Style == Kind.Primary)
            {
                bg = _pressed ? Palette.PrimaryLo : (_hover ? Palette.PrimaryHi : Palette.Primary);
                fg = Color.White; border = bg; fill = true;
            }
            else if (Style == Kind.Outline)
            {
                bg = _hover ? Color.FromArgb(28, 124, 136, 240) : Color.Transparent;
                fg = Palette.PrimaryHi; border = Palette.Primary; fill = _hover;
            }
            else if (Style == Kind.Danger)
            {
                bg = _hover ? Color.FromArgb(40, 244, 114, 182) : Color.Transparent;
                fg = Palette.Rose; border = Color.FromArgb(120, 244, 114, 182);
            }
            else // Ghost
            {
                bg = _pressed ? Palette.Card2 : (_hover ? Color.FromArgb(45, 49, 56, 70) : Color.Transparent);
                fg = _hover ? Palette.Text : Palette.Muted; border = Palette.Border;
            }

            if (Style == Kind.Primary && Enabled)
            {
                // dégradé indigo — le geste signature de la marque
                var top = _hover ? Palette.PrimaryHi : Palette.Primary;
                var bottom = _pressed ? Palette.PrimaryLo : Palette.PrimaryLo;
                using (var p = Gfx.Rounded(r, 8))
                using (var b = new LinearGradientBrush(new Rectangle(0, 0, Width, Height), top, bottom, 90f))
                    g.FillPath(b, p);
                using (var pen = new Pen(Color.FromArgb(60, 255, 255, 255)))
                    g.DrawLine(pen, 9, 2, Width - 9, 2); // liseré supérieur lumineux
                Gfx.StrokeRounded(g, r, 8, Color.FromArgb(60, 124, 136, 240));
            }
            else
            {
                if (fill)
                {
                    using (var p = Gfx.Rounded(r, 8))
                    using (var b = new SolidBrush(bg))
                        g.FillPath(b, p);
                }
                Gfx.StrokeRounded(g, r, 8, border);
            }

            if (Focused && ShowFocusCues)
                Gfx.StrokeRounded(g, new Rectangle(2, 2, Width - 5, Height - 5), 7, Palette.PrimaryHi, 1f);

            string full = Glyph.Length > 0 ? Glyph + "  " + Label : Label;
            Gfx.DrawText(g, full, Palette.UIBold, fg, new RectangleF(0, 0, Width, Height), ContentAlignment.MiddleCenter);
        }
    }

    public class NSelect : Control
    {
        private string[] _items = new string[0];
        private bool _hover;
        private ContextMenuStrip _menu;

        public int SelectedIndex = -1;
        public string SelectedText { get { return SelectedIndex >= 0 && SelectedIndex < _items.Length ? _items[SelectedIndex] : ""; } }
        public event Action SelectedIndexChanged;

        public NSelect()
        {
            SetStyle(ControlStyles.OptimizedDoubleBuffer | ControlStyles.UserPaint | ControlStyles.AllPaintingInWmPaint | ControlStyles.ResizeRedraw, true);
            Cursor = Cursors.Hand;
            TabStop = true;
        }

        protected override void OnPaintBackground(PaintEventArgs e)
        {
            e.Graphics.Clear(Parent != null ? Parent.BackColor : Palette.Bg);
        }

        public void SetItems(params string[] items)
        {
            _items = items ?? new string[0];
            SelectedIndex = -1;
            Invalidate();
        }

        protected override void OnMouseEnter(EventArgs e) { _hover = true; Invalidate(); base.OnMouseEnter(e); }
        protected override void OnMouseLeave(EventArgs e) { _hover = false; Invalidate(); base.OnMouseLeave(e); }

        protected override void OnMouseDown(MouseEventArgs e)
        {
            base.OnMouseDown(e);
            if (e.Button != MouseButtons.Left) return;
            ShowMenu();
        }

        public void ShowMenu()
        {
            _menu = new ContextMenuStrip { Renderer = new DarkMenuRenderer(), BackColor = Palette.Card, ForeColor = Palette.Text, Font = new Font("Segoe UI", 9F), ShowImageMargin = false, Padding = new Padding(4) };
            for (int i = 0; i < _items.Length; i++)
            {
                string it = _items[i];
                var mi = new ToolStripMenuItem(it) { Tag = i, ForeColor = Palette.Text, BackColor = Palette.Card };
                if (i == SelectedIndex) mi.Checked = true;
                mi.Click += (s2, e2) =>
                {
                    SelectedIndex = (int)((ToolStripMenuItem)s2).Tag;
                    Invalidate();
                    if (SelectedIndexChanged != null) SelectedIndexChanged();
                };
                _menu.Items.Add(mi);
            }
            _menu.Show(this, new Point(0, Height + 2));
        }

        protected override void OnPaint(PaintEventArgs e)
        {
            var g = e.Graphics;
            Gfx.Prepare(g);
            var r = new Rectangle(0, 0, Width - 1, Height - 1);
            Gfx.FillRounded(g, r, 8, Palette.Card2);
            Gfx.StrokeRounded(g, r, 8, _hover ? Color.FromArgb(110, 136, 240) : Palette.Border);
            Gfx.DrawText(g, SelectedText.Length > 0 ? SelectedText : "—", new Font("Segoe UI", 9.5F), SelectedText.Length > 0 ? Palette.Text : Palette.Muted,
                new RectangleF(12, 0, Width - 36, Height), ContentAlignment.MiddleLeft);
            // chevron
            int cx = Width - 16, cy = Height / 2;
            using (var b = new SolidBrush(Palette.Muted))
            {
                var pts = new[] { new Point(cx - 4, cy - 2), new Point(cx + 4, cy - 2), new Point(cx, cy + 3) };
                g.FillPolygon(b, pts);
            }
        }
    }

    public class NTextBox : Control
    {
        public TextBox Inner;
        private bool _focus;

        public NTextBox(bool multiline)
        {
            SetStyle(ControlStyles.OptimizedDoubleBuffer | ControlStyles.UserPaint | ControlStyles.AllPaintingInWmPaint | ControlStyles.ResizeRedraw, true);
            Inner = new TextBox
            {
                BorderStyle = BorderStyle.None,
                BackColor = Palette.Card2,
                ForeColor = Palette.Text,
                Font = new Font("Segoe UI", 10F),
                Multiline = multiline,
                ScrollBars = multiline ? ScrollBars.Vertical : ScrollBars.None
            };
            Inner.Enter += (s, e) => { _focus = true; Invalidate(); };
            Inner.Leave += (s, e) => { _focus = false; Invalidate(); };
            Controls.Add(Inner);
        }

        protected override void OnResize(EventArgs e)
        {
            base.OnResize(e);
            LayoutInner();
        }

        private void LayoutInner()
        {
            Inner.Location = new Point(12, multiline ? 10 : 5);
            Inner.Size = new Size(Math.Max(10, Width - 24), Math.Max(10, Height - (multiline ? 20 : 10)));
        }

        protected override void OnPaint(PaintEventArgs e)
        {
            var g = e.Graphics;
            Gfx.Prepare(g);
            var r = new Rectangle(0, 0, Width - 1, Height - 1);
            Gfx.FillRounded(g, r, 8, Palette.Card2);
            Gfx.StrokeRounded(g, r, 8, _focus ? Palette.Primary : Palette.Border);
        }

        public bool multiline { get { return Inner.Multiline; } }
    }

    public class LogoBox : Control
    {
        public LogoBox()
        {
            SetStyle(ControlStyles.OptimizedDoubleBuffer | ControlStyles.UserPaint | ControlStyles.AllPaintingInWmPaint, true);
        }

        protected override void OnPaintBackground(PaintEventArgs e)
        {
            e.Graphics.Clear(Parent != null ? Parent.BackColor : Palette.Bg);
        }

        protected override void OnPaint(PaintEventArgs e)
        {
            var g = e.Graphics;
            Gfx.Prepare(g);
            var r = new Rectangle(0, 0, Width - 1, Height - 1);
            using (var p = Gfx.Rounded(r, 8))
            using (var b = new LinearGradientBrush(r, Color.FromArgb(140, 150, 250), Color.FromArgb(56, 92, 246), 135f))
                g.FillPath(b, p);
            // reflet diagonal subtil
            using (var p2 = Gfx.Rounded(new Rectangle(0, 0, Width - 1, Height - 1), 8))
            using (var b2 = new LinearGradientBrush(new Rectangle(0, 0, Width, Height / 2), Color.FromArgb(70, 255, 255, 255), Color.Transparent, 90f))
                g.FillPath(b2, p2);
            using (var f = new Font("Segoe UI", 11F, FontStyle.Bold))
            using (var b = new SolidBrush(Color.White))
            {
                var sf = new StringFormat { Alignment = StringAlignment.Center, LineAlignment = StringAlignment.Center };
                g.DrawString("N", f, b, new RectangleF(0, -1, Width, Height), sf);
            }
        }
    }

    public class StatusPill : Control
    {
        public string Label = "Prêt";
        public Color Dot = Palette.Green;

        public StatusPill()
        {
            SetStyle(ControlStyles.OptimizedDoubleBuffer | ControlStyles.UserPaint | ControlStyles.AllPaintingInWmPaint | ControlStyles.ResizeRedraw, true);
        }

        protected override void OnPaintBackground(PaintEventArgs e)
        {
            e.Graphics.Clear(Parent != null ? Parent.BackColor : Palette.Bg);
        }

        protected override void OnPaint(PaintEventArgs e)
        {
            var g = e.Graphics;
            Gfx.Prepare(g);
            var r = new Rectangle(0, 0, Width - 1, Height - 1);
            Gfx.FillRounded(g, r, 11, Color.FromArgb(30, 34, 44));
            Gfx.StrokeRounded(g, r, 11, Palette.Border);
            using (var b = new SolidBrush(Dot))
                g.FillEllipse(b, 12, Height / 2 - 3, 6, 6);
            Gfx.DrawText(g, Label, new Font("Segoe UI", 9F), Palette.Text, new RectangleF(26, 0, Width - 32, Height), ContentAlignment.MiddleLeft);
        }
    }

    public class FleetRow : Control
    {
        public AgentState Agent;
        public Color Accent;
        public string Initials;
        public bool Busy;
        public bool Placeholder;
        public bool Active;
        private bool _hover;

        private static Color Lighten(Color c, int amount)
        {
            return Color.FromArgb(255,
                Math.Min(255, c.R + amount),
                Math.Min(255, c.G + amount),
                Math.Min(255, c.B + amount));
        }

        public FleetRow()
        {
            SetStyle(ControlStyles.OptimizedDoubleBuffer | ControlStyles.UserPaint | ControlStyles.AllPaintingInWmPaint | ControlStyles.ResizeRedraw, true);
            Cursor = Cursors.Hand;
        }

        protected override void OnPaintBackground(PaintEventArgs e)
        {
            e.Graphics.Clear(Parent != null ? Parent.BackColor : Palette.Bg);
        }

        protected override void OnMouseEnter(EventArgs e) { _hover = true; Invalidate(); base.OnMouseEnter(e); }
        protected override void OnMouseLeave(EventArgs e) { _hover = false; Invalidate(); base.OnMouseLeave(e); }

        protected override void OnPaint(PaintEventArgs e)
        {
            var g = e.Graphics;
            Gfx.Prepare(g);
            var r = new Rectangle(0, 0, Width - 1, Height - 1);
            Gfx.FillRounded(g, r, 10, Active ? Palette.Card2 : (_hover ? Color.FromArgb(38, 40, 47) : Palette.Card));
            Gfx.StrokeRounded(g, r, 10, Active ? Color.FromArgb(150, 136, 240) : (_hover ? Color.FromArgb(90, 136, 240) : Palette.Border));

            // rail latéral : marque l'agent actif / survolé
            if (Active || _hover)
            {
                using (var p = Gfx.Rounded(new Rectangle(3, 18, 4, Height - 36), 2))
                using (var b = new LinearGradientBrush(new Rectangle(3, 18, 4, Height - 36), Lighten(Accent, 60), Accent, 90f))
                    g.FillPath(b, p);
            }

            // avatar « squircle » en dégradé
            var avR = new Rectangle(16, 16, 38, 38);
            using (var p = Gfx.Rounded(avR, 11))
            using (var b = new LinearGradientBrush(avR, Lighten(Accent, 70), Accent, 135f))
                g.FillPath(b, p);
            using (var b = new SolidBrush(Color.FromArgb(40, 255, 255, 255)))
                g.FillEllipse(b, avR.Right - 14, avR.Top + 3, 9, 9); // reflet
            using (var f = new Font("Segoe UI", 10F, FontStyle.Bold))
            using (var b = new SolidBrush(Color.White))
            {
                var sf = new StringFormat { Alignment = StringAlignment.Center, LineAlignment = StringAlignment.Center };
                g.DrawString(Initials, f, b, avR, sf);
            }

            // nom + chip (version, pause, archivage)
            string name = Agent.Name + (Busy ? "  …" : "");
            bool paused = Agent.Status == "paused";
            Gfx.DrawText(g, name, new Font("Consolas", 9.5F), Busy ? Palette.Amber : (Agent.Archived ? Color.FromArgb(150, 163, 184) : Palette.Text), new RectangleF(66, 13, Width - 180, 18), ContentAlignment.MiddleLeft);
            int nameW = Gfx.TextWidth(name, new Font("Consolas", 9.5F));
            string chipText = Placeholder ? "placeholder" : Agent.Archived ? "archivé" : paused ? "en pause" : Agent.Version;
            Color chipFg = Agent.Archived ? Palette.Zinc : paused ? Palette.Amber : Palette.Muted;
            int chipW = Gfx.TextWidth(chipText, new Font("Segoe UI", 7.5F, FontStyle.Bold)) + 14;
            var chipR = new Rectangle(66 + nameW + 8, 16, chipW, 18);
            Gfx.FillRounded(g, chipR, 9, Palette.Bg);
            Gfx.StrokeRounded(g, chipR, 9, Agent.Archived ? Color.FromArgb(80, 148, 163, 184) : paused ? Color.FromArgb(90, 245, 184, 61) : Palette.Border);
            Gfx.DrawText(g, chipText, new Font("Segoe UI", 7.5F, FontStyle.Bold), chipFg, chipR, ContentAlignment.MiddleCenter);

            // rôle
            Gfx.DrawText(g, Agent.Role, new Font("Segoe UI", 9F), Palette.Muted, new RectangleF(66, 40, Width - 90, 17), ContentAlignment.MiddleLeft);

            // progression — piste fine + dégradé de remplissage
            var track = new Rectangle(66, 66, Width - 90, 7);
            Gfx.FillRounded(g, track, 4, Color.FromArgb(43, 49, 64));
            double pct = Agent.TasksTarget > 0 ? 100.0 * Agent.TasksGenerated / Agent.TasksTarget : 0;
            if (pct > 0)
            {
                var fillR = new Rectangle(66, 66, Math.Max(10, (int)((Width - 90) * pct / 100)), 7);
                using (var p = Gfx.Rounded(fillR, 4))
                using (var b = new LinearGradientBrush(fillR, Busy ? Palette.Amber : Lighten(Accent, 55), Busy ? Lighten(Palette.Amber, -60) : Accent, 0f))
                    g.FillPath(b, p);
            }

            // stats
            string stats = Agent.TasksGenerated + "/" + Agent.TasksTarget + " · avg " + Agent.Avg.ToString("0.0", CultureInfo.InvariantCulture) + " · " + Sim.Rel(Agent.LastTaskAt);
            Gfx.DrawText(g, stats, new Font("Segoe UI", 8.75F), Palette.Muted, new RectangleF(66, 82, Width - 90, 16), ContentAlignment.MiddleLeft);

            // agent archivé : voile sombre sur toute la ligne
            if (Agent.Archived)
            {
                using (var p = Gfx.Rounded(r, 10))
                using (var b = new SolidBrush(Color.FromArgb(92, 20, 22, 28)))
                    g.FillPath(b, p);
            }
        }
    }

    public class EventItem : Control
    {
        public EventEntry Ev;

        public EventItem()
        {
            SetStyle(ControlStyles.OptimizedDoubleBuffer | ControlStyles.UserPaint | ControlStyles.AllPaintingInWmPaint | ControlStyles.ResizeRedraw, true);
        }

        protected override void OnPaintBackground(PaintEventArgs e)
        {
            e.Graphics.Clear(Parent != null ? Parent.BackColor : Palette.Bg);
        }

        protected override void OnPaint(PaintEventArgs e)
        {
            var g = e.Graphics;
            Gfx.Prepare(g);
            using (var b = new SolidBrush(Palette.EventColor(Ev.Type)))
                g.FillEllipse(b, 14, Height / 2 - 4, 9, 9);
            string who = Ev.Agent ?? "système";
            Gfx.DrawText(g, who, new Font("Consolas", 9F), Palette.Text, new RectangleF(32, 9, Width - 130, 17), ContentAlignment.MiddleLeft);
            Gfx.DrawText(g, Ev.Type, new Font("Segoe UI", 8F, FontStyle.Bold), Palette.Muted, new RectangleF(32 + Gfx.TextWidth(who, new Font("Consolas", 9F)) + 12, 9, Width - 170, 17), ContentAlignment.MiddleLeft);
            Gfx.DrawText(g, Ev.Details, new Font("Segoe UI", 8.75F), Palette.Muted, new RectangleF(32, 32, Width - 56, 18), ContentAlignment.MiddleLeft);
            Gfx.DrawText(g, Sim.Rel(Ev.Ts), new Font("Segoe UI", 8.5F), Palette.Muted, new RectangleF(Width - 110, 9, 100, 16), ContentAlignment.MiddleRight);
        }
    }

    public class DarkMenuRenderer : ToolStripProfessionalRenderer
    {
        public DarkMenuRenderer() : base(new DarkColorTable()) { }

        protected override void OnRenderMenuItemBackground(ToolStripItemRenderEventArgs e)
        {
            var r = new Rectangle(Point.Empty, e.Item.Size);
            if (e.Item.Selected)
                Gfx.FillRounded(e.Graphics, r, 6, Color.FromArgb(60, 124, 136, 240));
            else
                Gfx.FillRounded(e.Graphics, r, 6, Color.Transparent);
        }

        protected override void OnRenderToolStripBackground(ToolStripRenderEventArgs e)
        {
            Gfx.FillRounded(e.Graphics, new Rectangle(0, 0, e.AffectedBounds.Width, e.AffectedBounds.Height), 8, Palette.Card);
        }

        protected override void OnRenderToolStripBorder(ToolStripRenderEventArgs e)
        {
            Gfx.StrokeRounded(e.Graphics, new Rectangle(0, 0, e.AffectedBounds.Width - 1, e.AffectedBounds.Height - 1), 8, Palette.Border);
        }

        private class DarkColorTable : ProfessionalColorTable
        {
            public override Color MenuItemSelected { get { return Color.Transparent; } }
            public override Color MenuItemBorder { get { return Color.Transparent; } }
            public override Color MenuBorder { get { return Palette.Border; } }
            public override Color ToolStripDropDownBackground { get { return Palette.Card; } }
        }
    }

    // ========================================================================
    // Fenêtre principale
    // ========================================================================

    public class MainForm : Form
    {
        private const int TITLE_H = 60;

        private readonly DarkScrollPanel _fleetPanel = new DarkScrollPanel();
        private readonly StatusPill _statusPill = new StatusPill();
        private readonly NSelect _agentSelect = new NSelect();
        private readonly NTextBox _category = new NTextBox(false);
        private readonly NSelect _difficulty = new NSelect();
        private readonly NTextBox _mission = new NTextBox(true);
        private readonly FlowLayoutPanel _presets = new FlowLayoutPanel();
        private readonly NButton _runBtn = new NButton { Style = NButton.Kind.Primary, Label = "Exécuter", Glyph = "▶" };
        private readonly NButton _initBtn = new NButton { Style = NButton.Kind.Outline, Label = "Init minimale" };
        private readonly NButton _testBtn = new NButton { Style = NButton.Kind.Primary, Label = "Test de bout en bout" };
        private readonly NButton _resetBtn = new NButton { Style = NButton.Kind.Ghost, Label = "Réinitialiser" };
        private readonly NButton _jsonToggle = new NButton { Style = NButton.Kind.Ghost, Label = "Payload & réponse JSON" };
        private readonly Label _endpoint = new Label();
        private readonly ContentRtb _response = new ContentRtb();
        private readonly DarkScrollPanel _responseHost = new DarkScrollPanel();
        private readonly ContentTbx _jsonBox = new ContentTbx();
        private readonly DarkScrollPanel _jsonHost = new DarkScrollPanel();
        private readonly ContentRtb _stateBox = new ContentRtb();
        private readonly DarkScrollPanel _stateHost = new DarkScrollPanel();
        private readonly ContentRtb _metricsBox = new ContentRtb();
        private readonly DarkScrollPanel _metricsHost = new DarkScrollPanel();
        private readonly DarkScrollPanel _eventsPanel = new DarkScrollPanel();
        private readonly Timer _pulse = new Timer();
        private readonly List<FleetRow> _fleetRows = new List<FleetRow>();
        private readonly NSelect _filterSel = new NSelect();
        private readonly Label _fleetCount = new Label();
        private readonly NButton _pauseBtn = new NButton { Style = NButton.Kind.Ghost, Label = "Pause" };
        private readonly NButton _archiveBtn = new NButton { Style = NButton.Kind.Ghost, Label = "Archiver" };
        private readonly NButton _addBtn = new NButton { Style = NButton.Kind.Ghost, Label = "+ Agent" };

        private string _selKey = "veille";
        private string _fleetSel;
        private bool _busy;

        private static readonly string[] AgentKeys = { "main", "veille", "strategie", "createur", "publishing", "engagement", "sales", "analytics" };
        private static readonly Dictionary<string, string> DefCategory = new Dictionary<string, string>
        {
            { "main", "commande" }, { "veille", "cas_simple" }, { "strategie", "strategie" }, { "createur", "contenu" },
            { "publishing", "planification" }, { "engagement", "engagement" }, { "sales", "sales" }, { "analytics", "analytics" }
        };

        private static readonly Dictionary<string, List<Tuple<string, string, string>>> Presets = new Dictionary<string, List<Tuple<string, string, string>>>
        {
            { "main", new List<Tuple<string, string, string>>
                {
                    Tuple.Create("STATUS:all", "STATUS:all", "medium"),
                    Tuple.Create("REGISTER_AGENT:sales_lead", "REGISTER_AGENT:sales_lead:11000", "medium"),
                    Tuple.Create("GENERATE_TASKS:veille_insights:500", "GENERATE_TASKS:veille_insights:500", "medium"),
                    Tuple.Create("Demande libre", "Que recommandes-tu de lancer cette semaine pour nourrir la notoriété ?", "medium")
                } },
            { "veille", new List<Tuple<string, string, string>>
                {
                    Tuple.Create("3 tendances LinkedIn", "Surveille cette semaine les conversations autour de la productivité commerciale sur LinkedIn et remonte 3 tendances exploitables pour notre marque.", "medium"),
                    Tuple.Create("Signaux contradictoires", "Deux signaux contradictoires émergent : forte adoption d'un nouveau format d'un côté, méfiance croissante de l'autre. Analyse les deux et recommande une lecture prudente.", "hard"),
                    Tuple.Create("Douleurs clients", "Identifie les douleurs clients exprimées en commentaires sur LinkedIn à propos de nos délais d'onboarding et traduis-les en arguments de vente.", "easy")
                } },
            { "strategie", new List<Tuple<string, string, string>>
                {
                    Tuple.Create("Stratégie LinkedIn du mois", "Propose la stratégie de contenu LinkedIn du mois : piliers, angles et calendrier sur 7 jours, alignés sur la génération de leads.", "medium"),
                    Tuple.Create("Plan de lancement d'offre", "Prépare le plan de lancement d'une nouvelle offre : messages clés, objections à anticiper, séquence de contenus et KPIs.", "hard")
                } },
            { "createur", new List<Tuple<string, string, string>>
                {
                    Tuple.Create("Post LinkedIn — reporting", "Rédige un post LinkedIn pour annoncer notre nouvelle fonctionnalité de reporting, ton pro & friendly, avec hooks et CTA.", "medium"),
                    Tuple.Create("Carrousel adoption", "Écris le contenu d'un carrousel « checklist d'adoption en 30 jours » : 8 slides, avec légende et hashtags.", "medium")
                } },
            { "publishing", new List<Tuple<string, string, string>>
                {
                    Tuple.Create("5 posts sur 2 semaines", "Planifie ces 5 posts LinkedIn sur 2 semaines (annonce reporting, cas client, tips productivité, webinar, UGC) : dates, créneaux justifiés, statuts.", "medium"),
                    Tuple.Create("Semaine de lancement", "Construis le calendrier de publication de la semaine de lancement : 6 créneaux sur LinkedIn + X, avec checklist pré-publication.", "hard")
                } },
            { "engagement", new List<Tuple<string, string, string>>
                {
                    Tuple.Create("Répondre aux commentaires", "Traite les commentaires et mentions de la semaine : propose les réponses en brand voice, le triage et les escalades à remonter.", "medium"),
                    Tuple.Create("Crise onboarding", "3 plaintes onboarding simultanées sur LinkedIn : propose la réponse publique, le message privé et l'escalade support humain.", "hard")
                } },
            { "sales", new List<Tuple<string, string, string>>
                {
                    Tuple.Create("Qualifier 3 leads", "Qualifie ces 3 leads LinkedIn (VP Sales 120 employés, consultant indépendant, CTO 800 employés en essai) et propose les prochaines étapes.", "medium"),
                    Tuple.Create("Relance de démo", "Prépare la relance J+3 d'un prospect qui n'a pas répondu à la demande de démo : message, objections probables, timing.", "easy")
                } },
            { "analytics", new List<Tuple<string, string, string>>
                {
                    Tuple.Create("Bilan du mois", "Analyse la performance du mois (portée, engagement, leads par canal) et recommande les optimisations priorisées.", "medium"),
                    Tuple.Create("Anomalie portée", "La portée a chuté de 40 % la semaine dernière sur X : analyse les causes probables et propose un plan de vérification.", "hard")
                } }
        };

        public MainForm()
        {
            Text = "Nexus Agents — Console de test";
            StartPosition = FormStartPosition.CenterScreen;
            ClientSize = new Size(1920, 1080);
            MinimumSize = new Size(1100, 700);
            FormBorderStyle = FormBorderStyle.None;
            BackColor = Palette.Bg;
            Font = Palette.UI;

            try { Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath); } catch { }

            _pulse.Interval = 350;
            _pulse.Tick += (s, e) =>
            {
                if (_busy) foreach (var row in _fleetRows) if (row.Busy) row.Invalidate();
            };

            BuildUi();
            UpdatePresets();
            RenderAll();
            ShowResponse(null);
            RefreshManage();
            UpdateRegion();
            // lancement en plein écran (restauration possible via le bouton □)
            WindowState = FormWindowState.Maximized;
        }

        protected override CreateParams CreateParams
        {
            get
            {
                var cp = base.CreateParams;
                cp.ClassStyle |= 0x00020000;   // CS_DROPSHADOW
                return cp;
            }
        }

        protected override void OnResize(EventArgs e)
        {
            base.OnResize(e);
            UpdateRegion();
        }

        private void UpdateRegion()
        {
            if (WindowState == FormWindowState.Maximized)
            {
                Region = null;
                return;
            }
            using (var p = Gfx.Rounded(new Rectangle(0, 0, Width, Height), 14))
                Region = new Region(p);
        }

        protected override void WndProc(ref Message m)
        {
            const int WM_NCHITTEST = 0x84;
            const int HTCAPTION = 2, HTLEFT = 10, HTRIGHT = 11, HTTOP = 12, HTTOPLEFT = 13, HTTOPRIGHT = 14, HTBOTTOM = 15, HTBOTTOMLEFT = 16, HTBOTTOMRIGHT = 17;
            if (m.Msg == WM_NCHITTEST)
            {
                int x = unchecked((short)((long)m.LParam & 0xFFFF));
                int y = unchecked((short)(((long)m.LParam >> 16) & 0xFFFF));
                var p = PointToClient(new Point(x, y));
                int edge = 7;
                bool l = p.X < edge, r = p.X >= Width - edge, t = p.Y < edge, b = p.Y >= Height - edge;
                if (t && l) { m.Result = (IntPtr)HTTOPLEFT; return; }
                if (t && r) { m.Result = (IntPtr)HTTOPRIGHT; return; }
                if (b && l) { m.Result = (IntPtr)HTBOTTOMLEFT; return; }
                if (b && r) { m.Result = (IntPtr)HTBOTTOMRIGHT; return; }
                if (l) { m.Result = (IntPtr)HTLEFT; return; }
                if (r) { m.Result = (IntPtr)HTRIGHT; return; }
                if (t) { m.Result = (IntPtr)HTTOP; return; }
                if (b) { m.Result = (IntPtr)HTBOTTOM; return; }
                if (p.Y < TITLE_H) { m.Result = (IntPtr)HTCAPTION; return; }
            }
            base.WndProc(ref m);
        }

        // ---------- construction ----------

        private void BuildUi()
        {
            // ---- barre de titre ----
            var titleBar = new Panel { Dock = DockStyle.Top, Height = TITLE_H, BackColor = Color.FromArgb(30, 34, 44) };
            titleBar.Paint += (s, e) =>
            {
                var g = e.Graphics;
                // filet dégradé indigo → teal sous la barre (signature Nexus)
                using (var b = new LinearGradientBrush(new Rectangle(0, 0, titleBar.Width, 2), Palette.Primary, Palette.Teal, 0f))
                    g.FillRectangle(b, 0, titleBar.Height - 2, titleBar.Width, 2);
            };

            // halo très léger en haut de la barre pour la profondeur
            titleBar.Paint += (s, e) =>
            {
                var g = e.Graphics;
                using (var b = new LinearGradientBrush(new Rectangle(0, 0, titleBar.Width, 26), Color.FromArgb(18, 255, 255, 255), Color.Transparent, 90f))
                    g.FillRectangle(b, 0, 0, titleBar.Width, 26);
            };

            var logo = new LogoBox { Size = new Size(30, 30), Location = new Point(18, 15) };
            var title = new Label
            {
                Text = "Nexus Agents",
                Font = new Font("Segoe UI", 13F, FontStyle.Bold),
                ForeColor = Palette.Text,
                AutoSize = true,
                Location = new Point(56, 9),
                BackColor = Color.Transparent
            };
            var sub = new Label
            {
                Text = "Console de test — flotte d'agents IA",
                Font = new Font("Segoe UI", 9F),
                ForeColor = Palette.Muted,
                AutoSize = true,
                Location = new Point(57, 35),
                BackColor = Color.Transparent
            };

            _statusPill.Size = new Size(180, 30);
            _statusPill.Anchor = AnchorStyles.Top | AnchorStyles.Right;

            _initBtn.Size = new Size(132, 34);
            _initBtn.Anchor = AnchorStyles.Top | AnchorStyles.Right;
            _initBtn.Click += (s, e) => { Sim.InitMinimal(); RenderAll(); SetStatus("Init minimale exécutée — 3 agents + profil + metrics.", Palette.Green); };

            _testBtn.Size = new Size(172, 34);
            _testBtn.Anchor = AnchorStyles.Top | AnchorStyles.Right;
            _testBtn.Click += async (s, e) => await RunTestLive();

            _resetBtn.Size = new Size(122, 34);
            _resetBtn.Anchor = AnchorStyles.Top | AnchorStyles.Right;
            _resetBtn.Click += (s, e) =>
            {
                Sim.Reset();
                ShowResponse(null);
                RenderAll();
                SetStatus("État réinitialisé.", Palette.Muted);
            };

            var minBtn = MakeTitleButton("–", false);
            minBtn.Click += (s, e) => WindowState = FormWindowState.Minimized;
            var maxBtn = MakeTitleButton("□", false);
            maxBtn.Click += (s, e) => WindowState = WindowState == FormWindowState.Maximized ? FormWindowState.Normal : FormWindowState.Maximized;
            var closeBtn = MakeTitleButton("×", true);
            closeBtn.Click += (s, e) => Close();

            titleBar.Controls.Add(logo); titleBar.Controls.Add(title); titleBar.Controls.Add(sub);
            titleBar.Controls.Add(_statusPill); titleBar.Controls.Add(_resetBtn);
            titleBar.Controls.Add(_initBtn); titleBar.Controls.Add(_testBtn);
            titleBar.Controls.Add(minBtn); titleBar.Controls.Add(maxBtn); titleBar.Controls.Add(closeBtn);
            LayoutTitleBar(titleBar, minBtn, maxBtn, closeBtn);
            Controls.Add(titleBar);

            // ---- corps ----
            var body = new Panel { Dock = DockStyle.Fill, BackColor = Palette.Bg, Padding = new Padding(18) };

            // ---- colonne flotte : en-tête (filtre + gestion) puis liste défilante ----
            var fleetCol = new Panel { Dock = DockStyle.Left, Width = 400, BackColor = Palette.Bg };
            var fleetStrip = new Panel { Dock = DockStyle.Top, Height = 84, BackColor = Palette.Bg };
            fleetStrip.Paint += (s, e) =>
            {
                var g = e.Graphics;
                Gfx.Prepare(g);
                using (var pen = new Pen(Palette.Border))
                    g.DrawLine(pen, 4, fleetStrip.Height - 1, fleetStrip.Width - 16, fleetStrip.Height - 1);
            };

            var fleetHead = new Label
            {
                Text = "FLOTTE — TRACK DB",
                Font = new Font("Segoe UI", 8F, FontStyle.Bold),
                ForeColor = Palette.Muted,
                AutoSize = true,
                Location = new Point(4, 12),
                BackColor = Color.Transparent
            };
            _fleetCount.Text = "";
            _fleetCount.Font = new Font("Segoe UI", 8F);
            _fleetCount.ForeColor = Palette.Muted;
            _fleetCount.AutoSize = true;
            _fleetCount.Location = new Point(4, 30);
            _fleetCount.BackColor = Color.Transparent;

            _filterSel.Size = new Size(146, 26);
            _filterSel.Location = new Point(250, 8);
            _filterSel.SetItems("Tous", "Actifs", "En pause", "Archivés");
            _filterSel.SelectedIndex = 0;
            _filterSel.SelectedIndexChanged += () => { RenderFleet(); };

            _pauseBtn.Size = new Size(92, 27);
            _pauseBtn.Location = new Point(4, 46);
            _pauseBtn.Click += (s, e) => TogglePause();
            _archiveBtn.Size = new Size(100, 27);
            _archiveBtn.Location = new Point(102, 46);
            _archiveBtn.Click += (s, e) => ToggleArchive();
            _addBtn.Size = new Size(88, 27);
            _addBtn.Location = new Point(208, 46);
            _addBtn.Click += (s, e) => ShowAddAgentDialog();

            fleetStrip.Controls.Add(fleetHead); fleetStrip.Controls.Add(_fleetCount); fleetStrip.Controls.Add(_filterSel);
            fleetStrip.Controls.Add(_pauseBtn); fleetStrip.Controls.Add(_archiveBtn); fleetStrip.Controls.Add(_addBtn);
            _fleetPanel.Dock = DockStyle.Fill;
            _fleetPanel.BackColor = Palette.Bg;

            fleetCol.Controls.Add(fleetStrip);
            fleetCol.Controls.Add(_fleetPanel);
            body.Controls.Add(fleetCol);

            var mainCol = new Panel { Dock = DockStyle.Fill, BackColor = Palette.Bg };

            // ---- rangée basse : état / métriques / événements ----
            var bottomRow = new TableLayoutPanel { Dock = DockStyle.Bottom, Height = 268, BackColor = Palette.Bg, ColumnCount = 3 };
            bottomRow.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 24f));
            bottomRow.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 28f));
            bottomRow.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 48f));
            bottomRow.RowStyles.Add(new RowStyle(SizeType.Percent, 100f));
            bottomRow.Margin = new Padding(0);

            var stateCard = new CardPanel { Title = "ÉTAT SYSTÈME", Accent = Palette.Emerald, Dock = DockStyle.Fill, Margin = new Padding(0, 0, 6, 0) };
            _stateHost.Location = new Point(16, 34);
            _stateHost.Size = new Size(stateCard.Width - 32, stateCard.Height - 48);
            _stateHost.Anchor = AnchorStyles.Top | AnchorStyles.Bottom | AnchorStyles.Left | AnchorStyles.Right;
            StyleMono(_stateBox);
            _stateBox.Location = new Point(0, 0);
            _stateBox.Anchor = AnchorStyles.Top | AnchorStyles.Left | AnchorStyles.Right;
            _stateHost.Controls.Add(_stateBox);
            _stateHost.Resize += (s, e) => FitRtb(_stateHost, _stateBox);
            stateCard.Controls.Add(_stateHost);

            var metricsCard = new CardPanel { Title = "MÉTRIQUES PAR AGENT", Accent = Palette.Indigo, Dock = DockStyle.Fill, Margin = new Padding(6, 0, 6, 0) };
            _metricsHost.Location = new Point(16, 34);
            _metricsHost.Size = new Size(metricsCard.Width - 32, metricsCard.Height - 48);
            _metricsHost.Anchor = AnchorStyles.Top | AnchorStyles.Bottom | AnchorStyles.Left | AnchorStyles.Right;
            StyleMono(_metricsBox);
            _metricsBox.Location = new Point(0, 0);
            _metricsBox.Anchor = AnchorStyles.Top | AnchorStyles.Left | AnchorStyles.Right;
            _metricsHost.Controls.Add(_metricsBox);
            _metricsHost.Resize += (s, e) => FitRtb(_metricsHost, _metricsBox);
            metricsCard.Controls.Add(_metricsHost);

            var eventsCard = new CardPanel { Title = "ÉVÉNEMENTS RÉCENTS", Accent = Palette.Amber, Dock = DockStyle.Fill, Margin = new Padding(6, 0, 0, 0) };
            _eventsPanel.Location = new Point(14, 34);
            _eventsPanel.Size = new Size(eventsCard.Width - 28, eventsCard.Height - 48);
            _eventsPanel.Anchor = AnchorStyles.Top | AnchorStyles.Bottom | AnchorStyles.Left | AnchorStyles.Right;
            _eventsPanel.BackColor = Palette.Card;
            eventsCard.Controls.Add(_eventsPanel);

            bottomRow.Controls.Add(stateCard);
            bottomRow.Controls.Add(metricsCard);
            bottomRow.Controls.Add(eventsCard);
            mainCol.Controls.Add(bottomRow);

            // ---- réponse ----
            var responseCard = new CardPanel { Title = "RÉPONSE DE L'AGENT", Accent = Palette.Teal, Dock = DockStyle.Fill };
            _responseHost.Location = new Point(16, 34);
            _responseHost.Size = new Size(responseCard.Width - 32, responseCard.Height - 130);
            _responseHost.Anchor = AnchorStyles.Top | AnchorStyles.Bottom | AnchorStyles.Left | AnchorStyles.Right;
            _response.BackColor = Palette.Bg;
            _response.ForeColor = Palette.Text;
            _response.BorderStyle = BorderStyle.None;
            _response.ReadOnly = true;
            _response.ScrollBars = RichTextBoxScrollBars.None;
            _response.Font = new Font("Segoe UI", 10F);
            _response.HideSelection = true;
            _response.Location = new Point(0, 0);
            _response.Anchor = AnchorStyles.Top | AnchorStyles.Left | AnchorStyles.Right;

            _jsonToggle.Size = new Size(170, 26);
            _jsonToggle.Anchor = AnchorStyles.Bottom | AnchorStyles.Left;
            _jsonToggle.Click += (s, e) => { _jsonHost.Visible = !_jsonHost.Visible; };

            _jsonHost.Visible = false;
            _jsonHost.Anchor = AnchorStyles.Bottom | AnchorStyles.Left | AnchorStyles.Right;
            _jsonHost.Height = 64;
            _jsonBox.Multiline = true;
            _jsonBox.ReadOnly = true;
            _jsonBox.BackColor = Palette.Bg;
            _jsonBox.ForeColor = Palette.Muted;
            _jsonBox.BorderStyle = BorderStyle.None;
            _jsonBox.Font = new Font("Consolas", 8.75F);
            _jsonBox.Location = new Point(0, 0);
            _jsonBox.Anchor = AnchorStyles.Top | AnchorStyles.Left | AnchorStyles.Right;

            responseCard.Controls.Add(_responseHost);
            responseCard.Controls.Add(_jsonToggle);
            responseCard.Controls.Add(_jsonHost);
            _responseHost.Controls.Add(_response);
            _jsonHost.Controls.Add(_jsonBox);
            _responseHost.Resize += (s, e) => FitRtb(_responseHost, _response);
            _jsonHost.Resize += (s, e) => FitJson();
            PositionResponseExtras(responseCard);
            mainCol.Controls.Add(responseCard);

            // ---- console ----
            var consoleCard = new CardPanel { Title = "EXÉCUTER UNE MISSION", Accent = Palette.Primary, Dock = DockStyle.Top, Height = 248 };

            var agentLabel = SmallLabel("AGENT", 18, 40);
            _agentSelect.Size = new Size(270, 36);
            _agentSelect.Location = new Point(18, 56);
            _agentSelect.SetItems("main_agent — Meta-Trainer", "veille_insights — Veille", "strategie_marketing — Stratège", "createur_contenu — Créateur", "publishing_scheduling — Publishing", "engagement_support — Engagement", "sales_lead — Sales", "analytics_optimization — Analytics");
            _agentSelect.SelectedIndex = 1;
            _agentSelect.SelectedIndexChanged += () =>
            {
                _selKey = AgentKeys[_agentSelect.SelectedIndex];
                _category.Inner.Text = DefCategory[_selKey];
                _endpoint.Text = "POST /api/agents/" + _selKey + "/run";
                UpdatePresets();
            };

            var catLabel = SmallLabel("CATÉGORIE", 318, 40);
            _category.Size = new Size(180, 36);
            _category.Location = new Point(318, 56);
            _category.Inner.Text = DefCategory[_selKey];

            var diffLabel = SmallLabel("DIFFICULTÉ", 540, 40);
            _difficulty.Size = new Size(132, 36);
            _difficulty.Location = new Point(540, 56);
            _difficulty.SetItems("easy", "medium", "hard");
            _difficulty.SelectedIndex = 1;

            _endpoint.Text = "POST /api/agents/veille/run";
            _endpoint.Font = new Font("Consolas", 8.5F);
            _endpoint.ForeColor = Palette.Teal;
            _endpoint.AutoSize = true;
            _endpoint.BackColor = Color.Transparent;
            _endpoint.Anchor = AnchorStyles.Top | AnchorStyles.Right;

            var missLabel = SmallLabel("MISSION", 18, 116);
            _mission.Size = new Size(780, 70);
            _mission.Location = new Point(18, 130);
            _mission.Anchor = AnchorStyles.Top | AnchorStyles.Left | AnchorStyles.Right;
            _mission.Inner.KeyDown += (s, e) => { if (e.Control && e.KeyCode == Keys.Enter) { e.SuppressKeyPress = true; RunMission(); } };

            _presets.Location = new Point(18, 212);
            _presets.Size = new Size(820, 32);
            _presets.Anchor = AnchorStyles.Top | AnchorStyles.Left | AnchorStyles.Right;
            _presets.FlowDirection = FlowDirection.LeftToRight;
            _presets.WrapContents = false;
            _presets.BackColor = Palette.Card;

            _runBtn.Size = new Size(150, 44);
            _runBtn.Anchor = AnchorStyles.Top | AnchorStyles.Right;
            _runBtn.Click += async (s, e) => await RunMission();

            consoleCard.Controls.Add(agentLabel); consoleCard.Controls.Add(_agentSelect);
            consoleCard.Controls.Add(catLabel); consoleCard.Controls.Add(_category);
            consoleCard.Controls.Add(diffLabel); consoleCard.Controls.Add(_difficulty);
            consoleCard.Controls.Add(_endpoint);
            consoleCard.Controls.Add(missLabel); consoleCard.Controls.Add(_mission);
            consoleCard.Controls.Add(_presets); consoleCard.Controls.Add(_runBtn);
            PositionConsoleExtras(consoleCard);
            mainCol.Controls.Add(consoleCard);

            body.Controls.Add(mainCol);
            Controls.Add(body);
        }

        private NButton MakeTitleButton(string glyph, bool close)
        {
            var b = new NButton { Style = NButton.Kind.Ghost, Glyph = glyph, Label = "", Size = new Size(46, 32) };
            if (close) b.Paint += (s, e) =>
            {
                var g = e.Graphics;
                Gfx.Prepare(g);
                if (b.Hovered)
                {
                    using (var p = Gfx.Rounded(new Rectangle(0, 0, b.Width - 1, b.Height - 1), 7))
                    using (var br = new SolidBrush(Color.FromArgb(70, 244, 114, 182)))
                        g.FillPath(br, p);
                }
            };
            return b;
        }

        private void LayoutTitleBar(Panel bar, NButton minBtn, NButton maxBtn, NButton closeBtn)
        {
            int w = ClientSize.Width;
            closeBtn.Location = new Point(w - 54, 14);
            maxBtn.Location = new Point(w - 104, 14);
            minBtn.Location = new Point(w - 154, 14);
            _statusPill.Location = new Point(w - 660, 15);
            _resetBtn.Location = new Point(w - 470, 13);
            _initBtn.Location = new Point(w - 332, 13);
            _testBtn.Location = new Point(w - 190, 13);
        }

        private void PositionConsoleExtras(CardPanel card)
        {
            int w = card.Width;
            _endpoint.Location = new Point(w - 320, 62);
            _runBtn.Location = new Point(w - 190, 194);
            _presets.Width = w - 380;
        }

        private void PositionResponseExtras(CardPanel card)
        {
            _jsonToggle.Location = new Point(16, card.Height - 42);
            _jsonHost.Location = new Point(16, card.Height - 106);
            _jsonHost.Width = card.Width - 32;
        }

        private static Label SmallLabel(string text, int x, int y)
        {
            return new Label
            {
                Text = text,
                Font = new Font("Segoe UI", 8F, FontStyle.Bold),
                ForeColor = Palette.Muted,
                AutoSize = true,
                Location = new Point(x, y),
                BackColor = Color.Transparent
            };
        }

        private void FitRtb(DarkScrollPanel host, RichTextBox rtb)
        {
            if (host == null || rtb == null || host.ClientSize.Width < 60) return;
            rtb.Width = host.ClientSize.Width - DarkScrollPanel.ThumbWidth - 6;
            int h = RtfMeasure.ContentHeight(rtb, rtb.Width);
            rtb.Height = Math.Max(host.ClientSize.Height - 2, h);
            host.UpdateThumb();
        }

        private void FitJson()
        {
            if (_jsonHost == null || _jsonHost.ClientSize.Width < 60) return;
            _jsonBox.Width = _jsonHost.ClientSize.Width - DarkScrollPanel.ThumbWidth - 6;
            int h = RtfMeasure.TextContentHeight(_jsonBox);
            _jsonBox.Height = Math.Max(_jsonHost.ClientSize.Height - 2, h);
            _jsonHost.UpdateThumb();
        }

        private void FitAll()
        {
            FitRtb(_responseHost, _response);
            FitRtb(_stateHost, _stateBox);
            FitRtb(_metricsHost, _metricsBox);
            FitJson();
        }

        private static void StyleMono(RichTextBox box)
        {
            box.BackColor = Palette.Bg;
            box.ForeColor = Palette.Text;
            box.BorderStyle = BorderStyle.None;
            box.ReadOnly = true;
            box.ScrollBars = RichTextBoxScrollBars.None;
            box.Font = new Font("Consolas", 9.25F);
            box.HideSelection = true;
        }

        // ---------- presets ----------

        private void UpdatePresets()
        {
            _presets.Controls.Clear();
            List<Tuple<string, string, string>> list;
            if (!Presets.TryGetValue(_selKey, out list)) list = new List<Tuple<string, string, string>>();
            foreach (var p in list)
            {
                var b = new NButton
                {
                    Style = NButton.Kind.Ghost,
                    Label = p.Item1,
                    Size = new Size(Gfx.TextWidth(p.Item1, new Font("Segoe UI", 9F)) + 30, 28),
                    Margin = new Padding(0, 0, 8, 0)
                };
                var preset = p;
                b.Click += (s, e) =>
                {
                    _mission.Inner.Text = preset.Item2;
                    _difficulty.SelectedIndex = preset.Item3 == "easy" ? 0 : preset.Item3 == "hard" ? 2 : 1;
                };
                _presets.Controls.Add(b);
            }
        }

        // ---------- rendu ----------

        private void SetStatus(string text, Color dot)
        {
            _statusPill.Label = text;
            _statusPill.Dot = dot;
            _statusPill.Invalidate();
        }

        private void RenderAll()
        {
            RenderFleet();
            RenderState();
            RenderMetrics();
            RenderEvents();
            RefreshManage();
        }

        private bool PassesFilter(AgentState a)
        {
            switch (_filterSel.SelectedIndex)
            {
                case 1: return !a.Archived && a.Status == "training";
                case 2: return !a.Archived && a.Status == "paused";
                case 3: return a.Archived;
                default: return true;
            }
        }

        private void RenderFleet()
        {
            _fleetPanel.ClearScrolled();
            _fleetRows.Clear();
            var defs = Sim.Order.Where(k => Sim.Agents.ContainsKey(k) && PassesFilter(Sim.Agents[k])).ToList();
            var extras = Sim.Agents.Keys.Where(k => !Sim.Order.Contains(k) && PassesFilter(Sim.Agents[k])).OrderBy(k => k).ToList();
            var keys = defs.Concat(extras).ToList();

            int total = Sim.Agents.Count;
            int actifs = Sim.Agents.Values.Count(a => !a.Archived);
            int enPause = Sim.Agents.Values.Count(a => !a.Archived && a.Status == "paused");
            _fleetCount.Text = actifs + " actif" + (actifs > 1 ? "s" : "") + " · " + enPause + " en pause · " + (total - actifs) + " archivé" + (total - actifs > 1 ? "s" : "");

            int y = 0;
            foreach (var k in keys)
            {
                var a = Sim.Agents[k];
                var def = Sim.AgentDefs.ContainsKey(k) ? Sim.AgentDefs[k] : new Sim.AgentDef { Name = a.Name, Role = a.Role, Type = "specialist", Tone = "zinc", Ini = a.Name.Substring(0, Math.Min(2, a.Name.Length)).ToUpperInvariant() };
                var row = new FleetRow
                {
                    Agent = a,
                    Accent = Palette.Tone(def.Tone),
                    Initials = def.Ini,
                    Placeholder = a.Placeholder,
                    Busy = _busy && k == _selKey,
                    Active = k == _fleetSel,
                    Location = new Point(0, y),
                    Size = new Size(_fleetPanel.ClientSize.Width - 20, 108)
                };
                row.Anchor = AnchorStyles.Top | AnchorStyles.Left | AnchorStyles.Right;
                row.Click += (s, e) =>
                {
                    _fleetSel = k;
                    if (Array.IndexOf(AgentKeys, k) >= 0)
                        _agentSelect.SelectedIndex = Array.IndexOf(AgentKeys, k);
                    foreach (var r in _fleetRows) { r.Active = r.Agent.Key == _fleetSel; r.Invalidate(); }
                    RefreshManage();
                };
                _fleetPanel.AddScrolled(row, y);
                _fleetRows.Add(row);
                y += 118;
            }
            if (keys.Count == 0)
            {
                var empty = new Label
                {
                    Text = _filterSel.SelectedIndex == 0
                        ? "Aucun agent enregistré.\n\nLancez « Init minimale » (scripts/init_minimal.py)."
                        : "Aucun agent dans ce filtre.",
                    Font = new Font("Segoe UI", 9F),
                    ForeColor = Palette.Muted,
                    TextAlign = ContentAlignment.MiddleCenter,
                    BackColor = Color.Transparent,
                    Size = new Size(290, 60),
                    Location = new Point(4, 40)
                };
                _fleetPanel.AddScrolled(empty, 40);
            }
            else if (_filterSel.SelectedIndex == 0)
            {
                var specialistKeys = new[] { "createur", "publishing", "engagement", "sales", "analytics" };
                var missing = specialistKeys.Where(k => !Sim.Agents.ContainsKey(k)).Select(k => Sim.AgentDefs[k].Name).ToList();
                if (missing.Count > 0)
                {
                    string label = missing.Count > 2
                        ? string.Join(", ", missing.Take(2)) + " et " + (missing.Count - 2) + " autres s'enregistreront automatiquement à leur première exécution (auto-register de BaseAgent)."
                        : string.Join(" et ", missing) + " s'enregistreront automatiquement à leur première exécution (auto-register de BaseAgent).";
                    var ghost = new Label
                    {
                        Text = label,
                        Font = new Font("Segoe UI", 8F),
                        ForeColor = Palette.Muted,
                        BackColor = Color.Transparent,
                        Size = new Size(340, 44),
                        Location = new Point(4, y + 4)
                    };
                    _fleetPanel.AddScrolled(ghost, y + 4);
                }
            }
        }

        // ---------- gestion de la flotte (pause / archive / ajout) ----------

        private void RefreshManage()
        {
            AgentState a = null;
            if (_fleetSel != null) Sim.Agents.TryGetValue(_fleetSel, out a);
            bool has = a != null;
            _pauseBtn.Enabled = has && !a.Archived;
            _pauseBtn.Label = has && !a.Archived && a.Status == "paused" ? "Reprendre" : "Pause";
            _archiveBtn.Enabled = has;
            _archiveBtn.Label = has && a.Archived ? "Restaurer" : "Archiver";
            _addBtn.Enabled = true;
            _pauseBtn.Invalidate();
            _archiveBtn.Invalidate();
        }

        private void TogglePause()
        {
            if (_fleetSel == null) return;
            AgentState a;
            if (!Sim.Agents.TryGetValue(_fleetSel, out a)) return;
            if (a.Archived) return;
            bool paused = a.Status == "paused";
            Sim.SetPaused(_fleetSel, !paused);
            RenderFleet();
            RefreshManage();
            SetStatus(paused ? "Agent repris — « " + a.Name + " » de nouveau actif." : "Agent en pause — « " + a.Name + " » ne reçoit plus de missions.", paused ? Palette.Green : Palette.Amber);
        }

        private void ToggleArchive()
        {
            if (_fleetSel == null) return;
            AgentState a;
            if (!Sim.Agents.TryGetValue(_fleetSel, out a)) return;
            bool arch = !a.Archived;
            Sim.SetArchived(_fleetSel, arch);
            RenderFleet();
            RefreshManage();
            SetStatus(arch ? "Agent archivé — « " + a.Name + " » (Restaurer pour le réactiver)." : "Agent restauré — « " + a.Name + " » de retour.", arch ? Palette.Zinc : Palette.Green);
        }

        private void ShowAddAgentDialog()
        {
            using (var dlg = new Form())
            {
                dlg.Text = "Nouvel agent";
                dlg.FormBorderStyle = FormBorderStyle.FixedDialog;
                dlg.StartPosition = FormStartPosition.CenterParent;
                dlg.ClientSize = new Size(380, 168);
                dlg.BackColor = Palette.Bg;
                dlg.ForeColor = Palette.Text;
                dlg.Font = Palette.UI;
                dlg.MaximizeBox = false;
                dlg.MinimizeBox = false;

                var lab = new Label
                {
                    Text = "Nom de l'agent (ex. growth_hacker, seo_analyst) :",
                    Location = new Point(18, 16),
                    AutoSize = true,
                    BackColor = Color.Transparent,
                    ForeColor = Palette.Muted
                };
                var tb = new TextBox
                {
                    Location = new Point(18, 44),
                    Width = 344,
                    BackColor = Palette.Card2,
                    ForeColor = Palette.Text,
                    BorderStyle = BorderStyle.FixedSingle,
                    Font = new Font("Consolas", 9.5F)
                };
                var hint = new Label
                {
                    Text = "L'agent sera enregistré avec un rôle générique (placeholder) —" + Environment.NewLine + "il rejoindra la flotte et pourra être mis en pause / archivé.",
                    Location = new Point(18, 78),
                    AutoSize = true,
                    BackColor = Color.Transparent,
                    ForeColor = Palette.Muted,
                    Font = new Font("Segoe UI", 7.75F)
                };
                var okBtn = new NButton { Style = NButton.Kind.Primary, Label = "Ajouter", Size = new Size(104, 30), Location = new Point(168, 122) };
                var cancelBtn = new NButton { Style = NButton.Kind.Ghost, Label = "Annuler", Size = new Size(88, 30), Location = new Point(278, 122) };

                Action doAdd = () =>
                {
                    string name = (tb.Text ?? "").Trim().ToLowerInvariant().Replace(" ", "_");
                    if (name.Length == 0) return;
                    string key = Sim.FindKey(name);
                    AgentState added;
                    if (key == null)
                    {
                        added = Sim.RegisterPlaceholder(name, 11000);
                        key = name;
                    }
                    else
                    {
                        added = Sim.EnsureAgent(key, false);
                    }
                    _fleetSel = key;
                    _filterSel.SelectedIndex = 0;
                    RenderFleet();
                    RefreshManage();
                    SetStatus("Agent « " + added.Name + " » ajouté à la flotte.", Palette.Green);
                    dlg.DialogResult = DialogResult.OK;
                };
                okBtn.Click += (s, e) => doAdd();
                cancelBtn.Click += (s, e) => dlg.DialogResult = DialogResult.Cancel;

                dlg.Controls.Add(lab); dlg.Controls.Add(tb); dlg.Controls.Add(hint);
                dlg.Controls.Add(okBtn); dlg.Controls.Add(cancelBtn);
                tb.KeyDown += (s, e) => { if (e.KeyCode == Keys.Enter) doAdd(); if (e.KeyCode == Keys.Escape) dlg.Close(); };
                dlg.ShowDialog(this);
            }
        }

        private void RenderState()
        {
            _stateBox.Clear();
            if (Sim.System.Profile == null)
            {
                _stateBox.SelectionColor = Palette.Muted;
                _stateBox.AppendText("Non initialisé — lancez « Init minimale » ou le test de bout en bout (system_state, id = 1).");
                FitRtb(_stateHost, _stateBox);
                return;
            }
            var p = Sim.System.Profile;
            var sb = new StringBuilder();
            sb.AppendLine("Secteur                 : " + p.Sector);
            sb.AppendLine("Type                    : " + p.Type);
            sb.AppendLine("Positionnement          : " + p.Positioning);
            sb.AppendLine("Réseaux                 : " + string.Join(", ", p.SocialNetworks));
            sb.AppendLine("Objectifs               : " + string.Join(", ", p.BusinessObjectives));
            sb.AppendLine("Brand voice             : « " + p.BrandVoice + " »");
            sb.AppendLine("CRM                     : " + p.CrmTools);
            sb.AppendLine("Entraînement démarré    : " + Sim.Rel(Sim.System.TrainingStartedAt));
            sb.AppendLine("Dernière mise à jour    : " + Sim.Rel(Sim.System.LastUpdatedAt));
            _stateBox.AppendText(sb.ToString());
            FitRtb(_stateHost, _stateBox);
        }

        private void RenderMetrics()
        {
            _metricsBox.Clear();
            if (Sim.Agents.Count == 0)
            {
                _metricsBox.SelectionColor = Palette.Muted;
                _metricsBox.AppendText("Aucun agent enregistré.");
                FitRtb(_metricsHost, _metricsBox);
                return;
            }
            var sb = new StringBuilder();
            foreach (var k in Sim.Agents.Keys.OrderBy(x => x))
            {
                var a = Sim.Agents[k];
                sb.AppendLine(a.Name + "  —  " + a.TasksGenerated + "/" + a.TasksTarget + " · avg " + a.Avg.ToString("0.00", CultureInfo.InvariantCulture) + " · " + a.Version);
                if (a.ByCategory.Count > 0)
                    sb.AppendLine("    par catégorie : " + string.Join(" | ", a.ByCategory.Select(c => c.Key + " " + c.Value.Count + " · " + c.Value.Avg.ToString("0.0", CultureInfo.InvariantCulture))));
                if (a.ByDifficulty.Count > 0)
                    sb.AppendLine("    par difficulté : " + string.Join(" | ", a.ByDifficulty.Select(c => c.Key + " " + c.Value.Count + " · " + c.Value.Avg.ToString("0.0", CultureInfo.InvariantCulture))));
                sb.AppendLine();
            }
            _metricsBox.AppendText(sb.ToString());
            FitRtb(_metricsHost, _metricsBox);
        }

        private void RenderEvents()
        {
            _eventsPanel.ClearScrolled();
            int y = 0;
            foreach (var ev in Sim.Events)
            {
                var item = new EventItem
                {
                    Ev = ev,
                    Location = new Point(0, y),
                    Size = new Size(_eventsPanel.ClientSize.Width - 16, 56)
                };
                item.Anchor = AnchorStyles.Top | AnchorStyles.Left | AnchorStyles.Right;
                _eventsPanel.AddScrolled(item, y);
                y += 58;
            }
            if (Sim.Events.Count == 0)
            {
                var empty = new Label
                {
                    Text = "Aucun événement — lancez une action pour alimenter le journal (events).",
                    Font = new Font("Segoe UI", 8.5F),
                    ForeColor = Palette.Muted,
                    BackColor = Color.Transparent,
                    Size = new Size(400, 40),
                    Location = new Point(12, 20)
                };
                _eventsPanel.AddScrolled(empty, 20);
            }
        }

        // ---------- réponses ----------

        private void ShowResponse(AgentResponse resp)
        {
            _response.Clear();
            if (resp == null)
            {
                AppendMd("Aucune exécution pour l'instant — lancez une mission ou le test de bout en bout.");
                _jsonBox.Text = "—";
                FitAll();
                return;
            }
            AppendMd(resp.ResponseText);
            string score = resp.Score.HasValue ? ", \"score\": " + resp.Score.Value.ToString("0.00", CultureInfo.InvariantCulture) : "";
            string text = resp.ResponseText;
            if (text.Length > 160) text = text.Substring(0, 160) + " …";
            var json = "{\n  \"agent\": \"" + resp.Agent + "\",\n  \"agent_name\": \"" + resp.AgentName + "\",\n  \"task_id\": " + resp.TaskId + ",\n  \"response_id\": " + resp.ResponseId + ",\n  \"status\": \"" + resp.Status + "\",\n  \"category\": \"" + resp.Category + "\",\n  \"difficulty\": \"" + resp.Difficulty + "\"" + score + ",\n  \"response_text\": \"" + text.Replace("\"", "\\\"").Replace("\n", "\\n") + "\"\n}";
            _jsonBox.Text = json;
            FitAll();
        }

        private void AppendMd(string text)
        {
            var lines = text.Split('\n');
            foreach (var raw in lines)
            {
                string line = raw.TrimEnd('\r');
                bool heading = line.StartsWith("## ");
                bool bullet = System.Text.RegularExpressions.Regex.IsMatch(line, "^[-•]\\s") || System.Text.RegularExpressions.Regex.IsMatch(line, "^\\d+\\.\\s");
                if (heading)
                {
                    _response.SelectionFont = new Font("Segoe UI", 11.5F, FontStyle.Bold);
                    _response.SelectionColor = Palette.Primary;
                    _response.AppendText(line.Substring(3) + "\n");
                }
                else if (bullet)
                {
                    _response.SelectionFont = new Font("Segoe UI", 10F);
                    _response.SelectionColor = Palette.Text;
                    _response.AppendText("  • " + line.Substring(line.IndexOf(' ') + 1) + "\n");
                }
                else if (line.Trim().Length == 0)
                {
                    _response.AppendText("\n");
                }
                else
                {
                    var parts = line.Split(new[] { "**" }, StringSplitOptions.None);
                    for (int i = 0; i < parts.Length; i++)
                    {
                        _response.SelectionFont = new Font("Segoe UI", 10F, i % 2 == 1 ? FontStyle.Bold : FontStyle.Regular);
                        _response.SelectionColor = Palette.Text;
                        _response.AppendText(parts[i]);
                    }
                    _response.AppendText("\n");
                }
            }
            _response.SelectionStart = 0;
            _response.SelectionLength = 0;
        }

        // ---------- actions ----------

        private async Task RunMission()
        {
            if (_busy) return;
            string mission = _mission.Inner.Text.Trim();
            if (mission.Length == 0) { _mission.Inner.Focus(); return; }
            _busy = true;
            _runBtn.Enabled = false;
            _runBtn.Invalidate();
            SetStatus("Exécution de « " + _selKey + " »…", Palette.Amber);
            RenderFleet();
            _pulse.Start();
            var resp = await Sim.RunAgentAsync(_selKey, mission, _category.Inner.Text.Trim(), _difficulty.SelectedText);
            ShowResponse(resp);
            RenderAll();
            _pulse.Stop();
            _runBtn.Enabled = true;
            _runBtn.Invalidate();
            SetStatus(resp.Score.HasValue
                ? "Réponse " + _selKey + " — score " + resp.Score.Value.ToString("0.00", CultureInfo.InvariantCulture) + "/10 · Task #" + resp.TaskId
                : "Réponse " + _selKey + " — Task #" + resp.TaskId, resp.Score.HasValue ? Palette.Green : Palette.Primary);
            _busy = false;
        }

        private async Task RunTestLive()
        {
            if (_busy) return;
            _busy = true;
            _testBtn.Enabled = false;
            _testBtn.Invalidate();
            SetStatus("Test de bout en bout…", Palette.Amber);
            _pulse.Start();
            Sim.EnsureAgent("main", true);
            Sim.EnsureAgent("veille", true);
            Sim.EnsureAgent("strategie", true);
            if (!Sim.System.TrainingStartedAt.HasValue) Sim.System.TrainingStartedAt = DateTime.UtcNow;
            Sim.SetBrandProfile();
            Sim.AddEvent("main_agent", "system", "brand_profile mis à jour : SaaS B2B — réseaux LinkedIn, X — objectifs notoriété, leads.");
            RenderAll();
            foreach (var m in Sim.TestMissions)
            {
                var resp = await Sim.RunAgentAsync(m.Key, m.Value.Item1, m.Value.Item2, m.Value.Item3);
                ShowResponse(resp);
                RenderAll();
                await Task.Delay(200);
            }
            var v = Sim.Agents["veille"];
            var st = Sim.Agents["strategie"];
            Sim.AddEvent("veille_insights", "milestone_reached", "Test bout en bout : " + v.TasksGenerated + " tâches de veille exécutées (objectif 11 000).");
            Sim.AddEvent("veille_insights", v.Avg >= 8 ? "performance_high" : "performance_low", "Évaluation du batch d'init : avg=" + v.Avg.ToString("0.00", CultureInfo.InvariantCulture) + "/10.");
            var summary = "== Test bout en bout — résumé ==\n- main_agent : brand_profile mis à jour (SaaS B2B).\n- veille_insights : " + v.TasksGenerated + "/11000 tâches, avg=" + v.Avg.ToString("0.00", CultureInfo.InvariantCulture) + "\n- strategie_marketing : " + st.TasksGenerated + "/11000 tâches, avg=" + st.Avg.ToString("0.00", CultureInfo.InvariantCulture) + "\n- Événements en base : " + Sim.Events.Count + "\nOK — les agents sont utilisables en direct (endpoints ou fonctions).";
            ShowResponse(new AgentResponse
            {
                Agent = "main",
                AgentName = "main_agent",
                TaskId = "—",
                ResponseId = "—",
                Status = "completed",
                Category = "test",
                Difficulty = "—",
                ResponseText = summary
            });
            RenderAll();
            _pulse.Stop();
            _testBtn.Enabled = true;
            _testBtn.Invalidate();
            SetStatus("Test terminé — veille " + v.Avg.ToString("0.00", CultureInfo.InvariantCulture) + " · stratège " + st.Avg.ToString("0.00", CultureInfo.InvariantCulture), Palette.Green);
            _busy = false;
        }
    }

    // ========================================================================
    // Point d'entrée
    // ========================================================================

    internal static class Program
    {
        [DllImport("user32.dll")]
        private static extern bool SetProcessDPIAware();

        [STAThread]
        private static void Main(string[] args)
        {
            try { SetProcessDPIAware(); } catch { }
            if (args.Length > 0 && args[0] == "--selftest")
            {
                string report = Sim.Selftest();
                string path = Path.Combine(Path.GetTempPath(), "nexus_agents_selftest.txt");
                File.WriteAllText(path, report, Encoding.UTF8);
                Environment.Exit(report.Contains("SELFTEST FAIL") ? 1 : 0);
            }
            try
            {
                Sim.Load();
                Application.EnableVisualStyles();
                Application.SetCompatibleTextRenderingDefault(false);
                Application.Run(new MainForm());
            }
            catch (Exception ex)
            {
                try
                {
                    File.WriteAllText(
                        Path.Combine(Path.GetTempPath(), "nexus_app_error.txt"),
                        ex.ToString(), Encoding.UTF8);
                }
                catch { }
                throw;
            }
        }
    }
}