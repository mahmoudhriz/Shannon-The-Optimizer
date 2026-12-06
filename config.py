"""Constantes de GreenPick. Les clés API sont dans .env (jamais ici)."""
from pathlib import Path

ROOT = Path(__file__).parent
DATA = ROOT / "data"

# --- Fichiers sources ---
FICHIER_EQUIPE = ROOT / "liste_modeles_impact_par_tokens.csv"   # base de l'équipe
FICHIER_OFFICIEL = ROOT / "master_environmental_dataset.csv"    # jeu officiel brut
FICHIER_PROPRE = ROOT / "data_propre.csv"                       # produit par correlation_v2.py

# --- Fichiers produits par build_profiles.py ---
FICHIER_CORRESPONDANCE = DATA / "correspondance.csv"
FICHIER_PROFILS = DATA / "profils.csv"
FICHIER_IMPACTS = DATA / "impacts.csv"
FICHIER_NON_COUVERTS = DATA / "non_couverts.csv"
FICHIER_SOURCES_PUBLIQUES = DATA / "scores_publics.csv"  # scores complétés à la main (URL + date)
FICHIER_QUESTIONS_TEST = DATA / "questions_test.csv"

# --- Compétences -> benchmark ---
COMPETENCES = {
    "code": "LiveCodeBench (Coding)",
    "science": "GPQA Diamond (Scientific Reasoning)",
    "maths": "AIME 2025 (Competition Math)",
    "instructions": "IFBench (Instruction Following)",
    "long_document": "AA-LCR (Long Context Reasoning)",
    "general": "Artificial Analysis Intelligence Index",
}

# --- Colonnes d'impact du jeu officiel (par requête) ---
COL_CARBONE = "Mean Combined Carbon (gCO2e)"
COL_ENERGIE = "Mean Combined Energy (Wh)"
COL_EAU = "Mean Combined Water (Site & Source, mL)"
COL_DELAI = "First AnswerToken (s)"
# Agrégation des instantanés pour l'impact : "mean" (comme la base de l'équipe) ou "last"
AGREGATION_IMPACT = "mean"

# --- Longueurs de réponse (tokens) ---
LONGUEURS = {"Short": 300, "Medium": 1000, "Long": 1500, "Extra Long": 2000}

# --- Décision ---
# Seuils : "quantiles" (par compétence, calculés sur les scores normalisés de tous les modèles)
# ou "fixes" (même score normalisé pour toutes les compétences).
SEUILS_MODE = "quantiles"
SEUILS_QUANTILES = {1: 0.25, 2: 0.50, 3: 0.80}   # note 1 >= 25e centile, etc.
SEUILS = {1: 0.60, 2: 0.75, 3: 0.90}              # seuils fixes (ancienne règle)
DELAI_URGENT = 5.0     # secondes
DELAI_NORMAL = 30.0    # secondes

# --- Classificateur (SLM via Ollama) ---
OLLAMA_URL = "http://localhost:11434"
SLM_MODELE = "qwen3.5:4b"
SLM_MODELE_COMPARAISON = "qwen3.5:2b"
SLM_TIMEOUT = 60
MAX_COMPETENCES = 2
FORMULAIRE_DEFAUT = {"code": 0, "science": 0, "maths": 0, "instructions": 0,
                     "long_document": 0, "general": 2, "length": "Medium", "urgent": False}

# --- Résumé des longues conversations ---
RESUME_ACTIF = True
RESUME_SEUIL_TOKENS = 2000
RESUME_MODELE = "qwen3.5:2b"
RESUME_GARDER_ECHANGES = 2   # derniers échanges (question + réponse) conservés tels quels

# --- Réponse ---
# Mode démo : le modèle choisi n'est PAS appelé (aucun appel payant) ; le modèle local
# Ollama génère la réponse et l'interface l'indique. False + OPENROUTER_API_KEY dans .env
# -> le modèle choisi est appelé via OpenRouter.
DEMO_MODE = True
MODELE_LOCAL_REPONSE = "qwen3.5:4b"
MARGE_MAX_TOKENS = 1.5        # max_tokens = n_tokens * marge
TOKENS_RAISONNEMENT = 2000    # ajoutés pour les modèles qui raisonnent
