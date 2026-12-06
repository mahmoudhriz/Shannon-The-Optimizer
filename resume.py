"""Résumé automatique des longues conversations par un petit LLM local.

On garde tels quels : la question actuelle et les derniers échanges.
L'ancien historique est résumé (en conservant code, chiffres et consignes).
En cas d'échec, l'historique original est envoyé.
Tokens comptés avec tiktoken cl100k_base : approximation (chaque modèle a son tokeniseur).
"""
import time
import requests
import tiktoken
import config as C

_ENC = tiktoken.get_encoding("cl100k_base")

PROMPT_RESUME = """Résume la conversation ci-dessous pour qu'un assistant puisse la poursuivre.
Règles :
- Conserve EXACTEMENT, sans les modifier : le code, les chiffres, les noms, les dates
  et toutes les consignes ou préférences données par l'utilisateur.
- Supprime les politesses, répétitions et explications déjà acquises.
- Écris le résumé dans la langue de la conversation, sous forme de puces.
- Ne réponds à aucune question : résume seulement."""


def compter_tokens(messages):
    return sum(len(_ENC.encode(m["content"])) + 4 for m in messages)


def resumer(historique, actif=None, seuil=None, modele=None):
    """historique : messages {role, content}, le dernier est la question actuelle.
    Retourne (messages_a_envoyer, infos)."""
    actif = C.RESUME_ACTIF if actif is None else actif
    seuil = seuil or C.RESUME_SEUIL_TOKENS
    modele = modele or C.RESUME_MODELE
    avant = compter_tokens(historique)
    infos = {"utilise": False, "tokens_avant": avant, "tokens_apres": avant,
             "tokens_resume_entree": 0, "tokens_resume_sortie": 0, "duree_s": 0, "erreur": None}
    garder = 2 * C.RESUME_GARDER_ECHANGES + 1   # derniers échanges + question actuelle
    if not actif or avant <= seuil or len(historique) <= garder:
        return historique, infos

    ancien, recent = historique[:-garder], historique[-garder:]
    texte = "\n\n".join(f"[{m['role']}]\n{m['content']}" for m in ancien)
    debut = time.time()
    try:
        r = requests.post(f"{C.OLLAMA_URL}/api/chat", timeout=180, json={
            "model": modele, "stream": False, "think": False, "options": {"temperature": 0},
            "messages": [{"role": "system", "content": PROMPT_RESUME},
                         {"role": "user", "content": texte}]})
        r.raise_for_status()
        d = r.json()
        resume = d["message"]["content"].strip()
        if not resume:
            raise ValueError("résumé vide")
    except Exception as e:
        infos["erreur"] = str(e)
        return historique, infos

    nouveaux = [{"role": "system", "content": "Résumé de la conversation précédente :\n" + resume}] + recent
    apres = compter_tokens(nouveaux)
    if apres >= avant:   # résumé inutile : on garde l'original
        infos["erreur"] = "résumé plus long que l'original"
        return historique, infos
    infos.update({"utilise": True, "tokens_apres": apres, "duree_s": round(time.time() - debut, 1),
                  "tokens_resume_entree": d.get("prompt_eval_count", 0),
                  "tokens_resume_sortie": d.get("eval_count", 0), "resume": resume})
    return nouveaux, infos
