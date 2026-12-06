"""Envoie la conversation au modèle choisi (OpenRouter), sinon repli explicite.

Ordre : modèle choisi -> candidat accessible le plus sobre -> modèle local Ollama.
Le modèle qui a réellement répondu est toujours renvoyé.
"""
import os
import time
import pandas as pd
import requests
from dotenv import load_dotenv
import config as C
from prompts import prompt_sobriete, max_tokens

load_dotenv(C.ROOT / ".env")
OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
IDS = pd.read_csv(C.DATA / "openrouter_ids.csv").set_index("modele").fillna("")
# Modèles qui raisonnent : il faut de la marge pour les tokens de raisonnement
RAISONNEURS = ("GPT-5", "o1", "o3", "o4", "R1", "Reasoning", "Thinking", "V3.2", "Gemini 2.5")


def accessible(modele):
    return bool(os.getenv("OPENROUTER_API_KEY")) and modele in IDS.index


def _openrouter(modele, messages, length):
    ligne = IDS.loc[modele]
    corps = {"model": ligne["openrouter_id"], "messages": messages,
             "max_tokens": max_tokens(length, any(r in modele for r in RAISONNEURS))}
    if ligne["effort"]:
        corps["reasoning"] = {"effort": ligne["effort"]}
    r = requests.post(OPENROUTER_URL, json=corps, timeout=180,
                      headers={"Authorization": f"Bearer {os.getenv('OPENROUTER_API_KEY')}"})
    r.raise_for_status()
    d = r.json()
    if "choices" not in d:
        raise RuntimeError(d.get("error", d))
    return d["choices"][0]["message"]["content"] or "", d.get("usage", {})


def _ollama(messages, length, modele=None):
    modele = modele or C.MODELE_LOCAL_REPONSE
    r = requests.post(f"{C.OLLAMA_URL}/api/chat", timeout=300, json={
        "model": modele, "messages": messages, "stream": False, "think": False,
        "options": {"num_predict": max_tokens(length)}})
    r.raise_for_status()
    d = r.json()
    return d["message"]["content"], {"prompt_tokens": d.get("prompt_eval_count"),
                                     "completion_tokens": d.get("eval_count")}


def repondre(historique, decision, length, sobriete=True, demo=None):
    """historique : liste de messages {role, content}. Retourne un dict.
    demo (par défaut config.DEMO_MODE) : aucun appel API, le modèle local répond."""
    demo = C.DEMO_MODE if demo is None else demo
    messages = ([{"role": "system", "content": prompt_sobriete(length)}] if sobriete else []) + historique
    if demo:
        debut = time.time()
        texte, usage = _ollama(messages, length, C.MODELE_LOCAL_REPONSE)
        return {"texte": texte, "repondu_par": f"{C.MODELE_LOCAL_REPONSE} (local, Ollama)",
                "usage": usage, "local": True, "demo": True,
                "duree_s": round(time.time() - debut, 1), "erreurs": []}
    essais = [decision["choix"]] + [m for m in decision["table"].index
                                    if m in decision["candidats"] and m != decision["choix"]]
    erreurs = []
    debut = time.time()
    for modele in essais:
        if not accessible(modele):
            continue
        try:
            texte, usage = _openrouter(modele, messages, length)
            return {"texte": texte, "repondu_par": modele, "usage": usage, "local": False, "demo": False,
                    "duree_s": round(time.time() - debut, 1), "erreurs": erreurs}
        except Exception as e:  # on note l'erreur et on passe au suivant
            erreurs.append(f"{modele} : {e}")
    texte, usage = _ollama(messages, length, C.MODELE_LOCAL_REPONSE)
    return {"texte": texte, "repondu_par": f"{C.MODELE_LOCAL_REPONSE} (local, Ollama)", "usage": usage,
            "local": True, "demo": False, "duree_s": round(time.time() - debut, 1), "erreurs": erreurs}
