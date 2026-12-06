"""Classificateur : un SLM local (Ollama) extrait les besoins de la question.

Il ne répond pas à la question et ne choisit pas le modèle : il remplit un
formulaire JSON. Le code (decision.py) fait le reste.
"""
import json
import time
import requests
import config as C

COMPETENCES = list(C.COMPETENCES)

SCHEMA = {
    "type": "object",
    "properties": {
        **{c: {"type": "integer", "enum": [0, 1, 2, 3]} for c in COMPETENCES},
        "length": {"type": "string", "enum": list(C.LONGUEURS)},
        "urgent": {"type": "boolean"},
    },
    "required": COMPETENCES + ["length", "urgent"],
}

PROMPT_SYSTEME = """Tu analyses une demande d'utilisateur. Tu ne réponds PAS à la demande.
Tu remplis seulement un formulaire JSON qui décrit les compétences nécessaires pour y répondre.

Compétences (note 0 à 3) :
- code : écrire, corriger ou expliquer du code informatique
- science : physique, chimie, biologie, médecine, raisonnement scientifique
- maths : calcul, problème mathématique, démonstration
- instructions : respect strict de contraintes de format (nombre de mots, style, liste imposée...)
- long_document : analyser ou résumer un texte très long fourni par l'utilisateur
- general : culture générale, conversation, rédaction, conseil, tout le reste

Notes : 0 = pas nécessaire, 1 = basique, 2 = intermédiaire, 3 = expert.
Donne le niveau MINIMAL suffisant. Au maximum 2 compétences supérieures à 0.
Demande triviale (salutation, remerciement, petite conversation) : TOUTES les notes à 0.
Sinon, si aucune compétence précise n'est nécessaire, mets seulement general entre 1 et 3.

length = longueur de réponse utile : Short (~300 tokens, réponse brève),
Medium (~1000), Long (~1500), Extra Long (~2000, document détaillé).
urgent = true seulement si l'utilisateur dit qu'il est pressé ou que c'est urgent."""

EXEMPLES = [
    ("Bonjour, ça va ?",
     {"code": 0, "science": 0, "maths": 0, "instructions": 0, "long_document": 0,
      "general": 0, "length": "Short", "urgent": False}),
    ("Quelle est la capitale du Canada ?",
     {"code": 0, "science": 0, "maths": 0, "instructions": 0, "long_document": 0,
      "general": 1, "length": "Short", "urgent": False}),
    ("Écris une fonction Python qui trie une liste de dictionnaires par date, avec des tests.",
     {"code": 2, "science": 0, "maths": 0, "instructions": 0, "long_document": 0,
      "general": 0, "length": "Medium", "urgent": False}),
    ("Vite ! Combien font 15 % de 240 ?",
     {"code": 0, "science": 0, "maths": 1, "instructions": 0, "long_document": 0,
      "general": 0, "length": "Short", "urgent": True}),
    ("Démontre que la somme des inverses des nombres premiers diverge.",
     {"code": 0, "science": 0, "maths": 3, "instructions": 0, "long_document": 0,
      "general": 0, "length": "Long", "urgent": False}),
]


def _messages(question):
    msgs = [{"role": "system", "content": PROMPT_SYSTEME}]
    for q, r in EXEMPLES:
        msgs.append({"role": "user", "content": q})
        msgs.append({"role": "assistant", "content": json.dumps(r)})
    msgs.append({"role": "user", "content": question})
    return msgs


def _appel(question, modele):
    r = requests.post(f"{C.OLLAMA_URL}/api/chat", timeout=C.SLM_TIMEOUT, json={
        "model": modele, "messages": _messages(question), "stream": False,
        "format": SCHEMA, "think": False, "keep_alive": "30m", "options": {"temperature": 0},
    })
    r.raise_for_status()
    return r.json()["message"]["content"]


def valider(texte):
    """Vérifie et corrige le JSON. Lève ValueError s'il est inutilisable."""
    d = json.loads(texte)
    f = {}
    for c in COMPETENCES:
        v = d[c]
        if not isinstance(v, int) or isinstance(v, bool) or v not in (0, 1, 2, 3):
            raise ValueError(f"note invalide pour {c} : {v}")
        f[c] = v
    if d["length"] not in C.LONGUEURS:
        raise ValueError(f"length invalide : {d['length']}")
    if not isinstance(d["urgent"], bool):
        raise ValueError("urgent doit être un booléen")
    f["length"], f["urgent"] = d["length"], d["urgent"]
    # Au maximum 2 compétences > 0 : on garde les 2 notes les plus hautes
    actives = sorted((c for c in COMPETENCES if f[c] > 0), key=lambda c: -f[c])
    for c in actives[C.MAX_COMPETENCES:]:
        f[c] = 0
    return f   # toutes les notes à 0 = question triviale (tout modèle admissible)


def analyser(question, modele=None):
    """Retourne (formulaire, infos). infos : modèle, durée, essais, json_valide, erreur."""
    modele = modele or C.SLM_MODELE
    debut = time.time()
    erreur = None
    for essai in (1, 2):
        try:
            f = valider(_appel(question, modele))
            return f, {"modele": modele, "duree_s": round(time.time() - debut, 2),
                       "essais": essai, "json_valide": True, "erreur": erreur}
        except (ValueError, KeyError, json.JSONDecodeError, requests.RequestException) as e:
            erreur = str(e)
    return dict(C.FORMULAIRE_DEFAUT), {"modele": modele, "duree_s": round(time.time() - debut, 2),
                                       "essais": 2, "json_valide": False, "erreur": erreur}


if __name__ == "__main__":
    import sys
    q = " ".join(sys.argv[1:]) or "Explique-moi la photosynthèse en détail, c'est urgent."
    print(analyser(q))
