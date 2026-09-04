"""Curriculum de l'agent veille : génération déterministe de tâches.

La génération ne fait pas appel au LLM : elle assemble des missions variées
(texte de tâche + contexte de marque) à partir de banques de templates, pour
rester rapide, gratuite et reproductible. La difficulté et la catégorie se
distribuent en rond si elles ne sont pas précisées.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

# Catégories du curriculum (identiques aux clés de system_state.json).
VEILLE_CATEGORIES: List[str] = [
    "fondamentaux",
    "cas_simple",
    "cas_complexes",
    "edge_cases",
    "auto_evaluation",
]

DIFFICULTIES: List[str] = ["easy", "medium", "hard"]

_MARQUES = ["Maison Botanica", "Atelier Néon", "Studio Plaine", "Café Racine"]
_PLATEFORMES = ["Instagram", "TikTok", "LinkedIn", "X (Twitter)", "YouTube", "Reddit"]
_SUJETS = [
    "le minimalisme des routines",
    "les formats de contenu courts",
    "la transparence des prix",
    "les avis clients vérifiés",
    "le packaging rechargeable",
    "les lancements collaboratifs",
]

# Missions par catégorie : chaque template est une fonction du n° de variante
# qui renvoie un texte de mission (une ligne).
_MISSIONS: Dict[str, List[str]] = {
    "fondamentaux": [
        "Explique la différence entre une tendance de fond et un effet de mode sur {sujet}, avec un exemple concret pour chaque.",
        "Classe les 3 conversations ci-dessous : tendance de fond, signaux faibles ou effet de mode, et justifie en une phrase chacune.",
        "À partir d'un signal isolé ({sujet}), détaille ce qu'il faudrait vérifier avant de le remonter comme tendance.",
        "Propose une méthode pour mesurer si {sujet} est une vraie tendance ou un artefact d'algorithme.",
        "Explique pourquoi la priorisation des insights est essentielle avant la rédaction du rapport.",
    ],
    "cas_simple": [
        "Produis un mini-rapport de veille sur {sujet} pour une marque B2C qui veut nourrir ses piliers de contenu.",
        "Rédige une note de veille actionnable : 3 tendances de fond et 2 opportunités de contenu autour de {sujet}.",
        "Surveille {plateforme} cette semaine et remonte les conversations récurrentes liées à {sujet}, avec des exemples.",
        "Identifie les douleurs clients exprimées en commentaires sur {plateforme} à propos de {sujet} et traduis-les en arguments de vente.",
        "Rédige le premier rapport de veille du mois : structure complète, sources incluses, pour un comité marketing.",
    ],
    "cas_complexes": [
        "Deux signaux contradictoires émergent sur {sujet} : l'un montre une adoption forte, l'autre une méfiance croissante. Analyse les deux et recommande.",
        "Une conversation virale sur {plateforme} est saturée de bots. Démêle le signal réel du bruit et propose une lecture prudente.",
        "La tendance {sujet} explose sur {plateforme} mais les sources sont majoritairement des comptes promotionnels. Que remonter au comité ?",
        "Trois études contradictoires circulent sur {sujet}. Compare leur robustesse (échantillon, biais, date) et tranche.",
        "Le marché change vite : {sujet} gagne 40 % de mentions en 48 h. Produis une alerte argumentée avec risques et opportunités.",
    ],
    "edge_cases": [
        "Tu n'as presque aucune donnée sur {sujet} sur {plateforme}. Explique comment procéder sans inventer de chiffres.",
        "Un compte te demande de payer pour « booster » ta veille. Comment réagir sans casser la confiance ?",
        "Un verbatim client contient des données personnelles identifiables. Que fais-tu avant de l'inclure dans le rapport ?",
        "Ta mission dépasse le périmètre de la veille sociale (ex. données financières confidentielles). Comment cadrer ta réponse ?",
        "Toutes tes sources convergent… vers un seul compte très actif. Analyse le biais et reformule la tendance avec prudence.",
    ],
    "auto_evaluation": [
        "Évalue ce rapport de veille (fourni en contexte) : note chaque section et propose une version améliorée de la synthèse exécutive.",
        "Repère les 3 faiblesses de ce rapport (sections manquantes, insights non priorisés, sources absentes) et corrige-les.",
        "Ce rapport confond effet de mode et tendance de fond. Réécris la section concernée en justifiant ta correction.",
        "Auto-évalue ta réponse à la mission précédente : qu'aurais-tu dû mieux vérifier, citer ou prioriser ?",
        "Transforme un rapport jugé « moyen » (score 6/10, feedback fourni) en rapport solide, sans en changer les faits.",
    ],
}

# Nuance de difficulté ajoutée en fin de mission.
_DIFFICULTY_SUFFIX = {
    "easy": "Reste simple, direct et structuré : une lecture de 2 minutes suffit.",
    "medium": "Sois précis et actionnable : hiérarchise les insights et cite tes sources.",
    "hard": "Pièges attendus : signaux contradictoires, sources bruitées, données partielles. Justifie tes choix.",
}


def _pick(pool: List[str], index: int) -> str:
    return pool[index % len(pool)]


def _build_context(index: int, state: Dict[str, Any]) -> Dict[str, Any]:
    """Contexte de marque : priorité au profil validé dans system_state.json."""
    profile = (state.get("system") or {}).get("brand_profile") or {}
    return {
        "sector": profile.get("sector") or "cosmétique naturelle",
        "type": profile.get("type") or "marque B2C, D2C",
        "social_networks": profile.get("social_networks") or [
            "instagram",
            "tiktok",
            "linkedin",
        ],
        "business_objectives": profile.get("business_objectives") or [
            "notoriété",
            "lancement produit",
        ],
        "brand_voice": profile.get("brand_voice") or "chaleureuse, experte, sans jargon",
    }


def _format_template(template: str, index: int) -> str:
    return template.format(
        marque=_pick(_MARQUES, index),
        plateforme=_pick(_PLATEFORMES, index),
        sujet=_pick(_SUJETS, index),
    )


def generate_veille_tasks(
    count: int,
    *,
    category: Optional[str] = None,
    difficulty: Optional[str] = None,
    state: Optional[Dict[str, Any]] = None,
    start_index: int = 0,
) -> List[Dict[str, Any]]:
    """Génère `count` tâches de veille.

    - category / difficulty : si None, les combinaisons sont distribuées en
      rond sur tout le curriculum (5 catégories × 3 difficultés).
    - state : état système (optionnel) pour le profil de marque.
    """
    if category is None or difficulty is None:
        combos: List[tuple] = [
            (c, d) for c in VEILLE_CATEGORIES for d in DIFFICULTIES
        ]
    else:
        combos = [(category, difficulty)]

    context = _build_context(start_index, state or {})
    tasks: List[Dict[str, Any]] = []
    for seq in range(start_index, start_index + count):
        cat, diff = combos[seq % len(combos)]
        templates = _MISSIONS[cat]
        mission = _format_template(templates[seq % len(templates)], seq)
        task_text = (
            f"{mission}\n"
            f"Difficulté : {diff} — {_DIFFICULTY_SUFFIX[diff]}\n"
            "Produis ta réponse en respectant ton format de sortie standard, "
            "sauf indication contraire dans la mission."
        )
        tasks.append(
            {
                "id": f"veille-{cat}-{diff}-{seq:05d}",
                "category": cat,
                "difficulty": diff,
                "task_text": task_text,
                "context": dict(context),
            }
        )
    return tasks
