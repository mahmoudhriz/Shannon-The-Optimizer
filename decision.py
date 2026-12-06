"""Choix du modèle : le code compare les besoins aux scores et prend le plus sobre.

Toutes les valeurs d'impact sont estimées (jeu officiel, moyenne des instantanés).
"""
import pandas as pd
import config as C

_CACHE = {}


def charger():
    if not _CACHE:
        profils = pd.read_csv(C.FICHIER_PROFILS)
        _CACHE["scores"] = profils.pivot(index="modele", columns="competence", values="score_norm")
        _CACHE["sources"] = profils.pivot(index="modele", columns="competence", values="source")
        _CACHE["impacts"] = pd.read_csv(C.FICHIER_IMPACTS)
    return _CACHE["scores"], _CACHE["sources"], _CACHE["impacts"]


def besoins(formulaire):
    """Compétences demandées {competence: note}. Vide = question triviale."""
    return {c: int(formulaire.get(c, 0)) for c in C.COMPETENCES if int(formulaire.get(c, 0)) > 0}


def calculer_seuils(mode=None, valeurs=None):
    """Seuils {competence: {note: score_norm minimal}}.
    quantiles : valeurs = {note: quantile}, calculé par compétence sur tous les modèles notés.
    fixes     : valeurs = {note: score_norm}, identique pour toutes les compétences."""
    scores, _, _ = charger()
    mode = mode or C.SEUILS_MODE
    if mode == "quantiles":
        valeurs = valeurs or C.SEUILS_QUANTILES
        return {c: {n: float(scores[c].dropna().quantile(q)) for n, q in valeurs.items()}
                for c in C.COMPETENCES}
    valeurs = valeurs or C.SEUILS
    return {c: dict(valeurs) for c in C.COMPETENCES}


def table_impacts(tokens):
    """Impacts valides à cette longueur + impact normalisé (maximums sur tous les modèles)."""
    _, _, impacts = charger()
    t = impacts[impacts["tokens"] == tokens].copy()
    cols = ["carbone_g", "energie_wh", "eau_ml"]
    valide = t[cols].notna().all(axis=1) & (t[cols] > 0).all(axis=1)
    t = t[valide]
    t["impact"] = sum(t[c] / t[c].max() for c in cols) / 3
    return t.set_index("modele")


def evaluer(formulaire, seuils=None):
    """Retourne un dict : choix, candidats (DataFrame), référence, gains, alertes.
    seuils : résultat de calculer_seuils() (par défaut, la règle de config.py)."""
    scores, sources, impacts = charger()
    seuils = seuils or calculer_seuils()
    tous = sorted(impacts["modele"].unique())
    length = formulaire.get("length", "Medium")
    tokens = C.LONGUEURS.get(length, C.LONGUEURS["Medium"])
    demande = besoins(formulaire)
    triviale = not demande
    delai_max = C.DELAI_URGENT if formulaire.get("urgent") else C.DELAI_NORMAL
    alertes = []

    imp = table_impacts(tokens)
    # Question triviale : tout modèle est admissible. La compétence « general » sert
    # seulement à désigner la référence et à mesurer la compétence conservée.
    comps = list(demande) or ["general"]
    tab = imp.join(scores.reindex(columns=comps), how="left")
    tab["passe_seuils"] = True
    raisons = {m: [("impact", f"impact absent à {tokens} tokens")] for m in tous if m not in tab.index}
    if not triviale:
        for m, r in tab.iterrows():
            for c, note in demande.items():
                if pd.isna(r[c]):
                    raisons.setdefault(m, []).append(("compétence", f"score {c} absent"))
                elif r[c] < seuils[c][note]:
                    raisons.setdefault(m, []).append(
                        ("compétence", f"{c} {r[c]:.2f} < seuil {seuils[c][note]:.2f}"))
        # Modèle sans score pour une compétence demandée : non retenu
        tab = tab.dropna(subset=comps)
        for c, note in demande.items():
            tab["passe_seuils"] &= tab[c] >= seuils[c][note]
    tab["score_moyen"] = tab[comps].mean(axis=1)
    tab["passe_delai"] = tab["delai_s"] <= delai_max

    candidats = tab[tab["passe_seuils"] & tab["passe_delai"]]
    if candidats.empty and tab["passe_seuils"].any():
        candidats = tab[tab["passe_seuils"]]
        alertes.append(f"Aucun modèle sous {delai_max:.0f} s : délai relâché.")
    if candidats.empty:
        choix = tab["score_moyen"].idxmax()
        alertes.append("Aucun modèle n'atteint les seuils : le plus compétent est choisi.")
    else:
        choix = candidats["impact"].idxmin()

    reference = tab["score_moyen"].idxmax()
    gains = calculer_gains(tab, choix, reference)

    # Modèles éliminés et raison (compétence d'abord, puis délai)
    for m, r in tab.iterrows():
        if not r["passe_delai"] and m not in raisons:
            raisons[m] = [("délai", f"premier token {r['delai_s']:.1f} s > {delai_max:.0f} s")]
    retenus = set(candidats.index) | {choix}
    elimines = pd.DataFrame(
        [{"modele": m, "type": rs[0][0], "raison": " ; ".join(t for _, t in rs)}
         for m, rs in raisons.items() if m not in retenus],
        columns=["modele", "type", "raison"]).sort_values(["type", "modele"])

    colonnes = comps + ["score_moyen", "impact", "carbone_g", "energie_wh", "eau_ml",
                        "delai_s", "passe_seuils", "passe_delai"]
    tab = tab[colonnes].sort_values(["passe_seuils", "impact"], ascending=[False, True])
    src = sources.reindex(index=[choix], columns=comps).iloc[0].to_dict()
    seuils_utilises = {c: round(seuils[c][n], 3) for c, n in demande.items()}
    return {"choix": choix, "tokens": tokens, "besoins": demande, "triviale": triviale,
            "seuils": seuils_utilises, "delai_max": delai_max, "n_total": len(tous),
            "elimines": elimines,
            "candidats": candidats.index.tolist(), "table": tab, "reference": reference,
            "gains": gains, "sources_choix": src, "alertes": alertes}


def calculer_gains(tab, choix, reference):
    """Gains estimés (%) du modèle choisi par rapport à la référence (le plus compétent)."""
    r, c = tab.loc[reference], tab.loc[choix]
    g = {k: round(100 * (1 - c[k] / r[k]), 1) for k in ["carbone_g", "energie_wh", "eau_ml"]}
    # Score absent (possible pour une question triviale) : compétence conservée inconnue
    g["competence_conservee"] = (None if pd.isna(c["score_moyen"])
                                 else round(100 * c["score_moyen"] / r["score_moyen"], 1))
    g["choix"] = {k: float(c[k]) for k in ["carbone_g", "energie_wh", "eau_ml"]}
    g["reference"] = {k: float(r[k]) for k in ["carbone_g", "energie_wh", "eau_ml"]}
    return g


if __name__ == "__main__":
    exemples = [
        {"length": "Short", "urgent": False},
        {"code": 2, "length": "Medium", "urgent": False},
        {"maths": 3, "length": "Long", "urgent": False},
        {"general": 1, "length": "Short", "urgent": True},
        {"science": 3, "long_document": 3, "length": "Extra Long", "urgent": True},
    ]
    for f in exemples:
        d = evaluer(f)
        print(f"\n{f}\n  -> {d['choix']}  (référence : {d['reference']}, "
              f"{len(d['candidats'])} candidats)")
        print(f"  gains estimés : carbone {d['gains']['carbone_g']} %, énergie "
              f"{d['gains']['energie_wh']} %, eau {d['gains']['eau_ml']} %, "
              f"compétence conservée {d['gains']['competence_conservee']} %")
        for a in d["alertes"]:
            print("  !", a)
