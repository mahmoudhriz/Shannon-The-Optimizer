"""Prompt caché de sobriété, ajouté en message système (non affiché)."""
import config as C

PROMPT_SOBRIETE = """Réponds directement et de façon concise, dans la langue de l'utilisateur.
Pas d'introduction, de répétition de la question ni de conclusion inutile.
Développe seulement si c'est nécessaire pour que la réponse soit juste et complète.
Vise au maximum {n_tokens} tokens."""


def prompt_sobriete(length):
    return PROMPT_SOBRIETE.format(n_tokens=C.LONGUEURS.get(length, C.LONGUEURS["Medium"]))


def max_tokens(length, raisonne=False):
    """Plafond avec marge pour ne pas couper la réponse (+ tokens de raisonnement)."""
    n = int(C.LONGUEURS.get(length, C.LONGUEURS["Medium"]) * C.MARGE_MAX_TOKENS)
    return n + (C.TOKENS_RAISONNEMENT if raisonne else 0)
