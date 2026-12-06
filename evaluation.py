"""Métriques de GreenPick.

  python evaluation.py seuils          compare 3 jeux de seuils (gain carbone, compétence)
  python evaluation.py strategies      compare 4 stratégies (sur les étiquettes de l'équipe)
  python evaluation.py classificateur  précision du SLM (qwen3.5:4b vs qwen3.5:2b)
  python evaluation.py sobriete        tokens de sortie avec / sans prompt de sobriété
  python evaluation.py tout

Tous les impacts sont estimés. Résultats écrits dans resultats/.
"""
import sys
import json
import random
import pandas as pd
import config as C
from decision import evaluer, calculer_seuils

OUT = C.ROOT / "resultats"
COMPS = list(C.COMPETENCES)
# Approximation de l'impact d'un appel au SLM : aucun modèle de 2-4 B local n'est dans le jeu.
# On prend le plus proche par taille dans la base (Llama 3.2 3B, réponse Short = 300 tokens),
# ce qui surestime (le SLM produit environ 60 tokens). À présenter comme approximation.
PROXY_SLM = ("Llama 3.2 3B", 300)


def charger_questions():
    q = pd.read_csv(C.FICHIER_QUESTIONS_TEST)
    q["urgent"] = q["urgent"].astype(str).str.lower().isin(["true", "1", "oui"])
    return q


def formulaire_etiquete(ligne):
    f = {c: int(ligne[c]) for c in COMPS}
    f["length"], f["urgent"] = ligne["length"], bool(ligne["urgent"])
    return f


def impact_proxy_slm():
    imp = pd.read_csv(C.FICHIER_IMPACTS)
    r = imp[(imp["modele"] == PROXY_SLM[0]) & (imp["tokens"] == PROXY_SLM[1])].iloc[0]
    return {"carbone_g": r["carbone_g"], "energie_wh": r["energie_wh"], "eau_ml": r["eau_ml"]}


def strategies():
    q = charger_questions()
    rng = random.Random(42)
    slm = impact_proxy_slm()
    lignes = []
    for _, l in q.iterrows():
        d = evaluer(formulaire_etiquete(l))
        t = d["table"]
        ref = t.loc[d["reference"]]
        cand = d["candidats"] or [d["choix"]]
        choix_strat = {
            "toujours le meilleur": d["reference"],
            "aléatoire parmi candidats": rng.choice(cand),
            "plus sobre sans contrainte": t["impact"].idxmin(),
            "GreenPick": d["choix"],
        }
        for s, m in choix_strat.items():
            r = t.loc[m]
            ligne = {"question": l["question"][:60], "strategie": s, "modele": m,
                     "suffisant": bool(r["passe_seuils"]),
                     "competence_conservee_%": 100 * r["score_moyen"] / ref["score_moyen"]}
            for k in ["carbone_g", "energie_wh", "eau_ml"]:
                ligne[k] = r[k]
                ligne[f"gain_{k}_%"] = 100 * (1 - r[k] / ref[k])
                # Gain net : référence - (modèle + SLM). Résumé non compté ici (questions isolées).
                extra = slm[k] if s == "GreenPick" else 0
                ligne[f"gain_net_{k}_%"] = 100 * (1 - (r[k] + extra) / ref[k])
            lignes.append(ligne)
    res = pd.DataFrame(lignes)
    OUT.mkdir(exist_ok=True)
    res.to_csv(OUT / "strategies_detail.csv", index=False)
    resume = res.groupby("strategie", sort=False).agg(
        modeles_suffisants_pct=("suffisant", lambda s: 100 * s.mean()),
        competence_conservee_pct=("competence_conservee_%", "mean"),
        carbone_g=("carbone_g", "mean"), energie_wh=("energie_wh", "mean"), eau_ml=("eau_ml", "mean"),
        gain_carbone_pct=("gain_carbone_g_%", "mean"), gain_energie_pct=("gain_energie_wh_%", "mean"),
        gain_eau_pct=("gain_eau_ml_%", "mean"), gain_net_carbone_pct=("gain_net_carbone_g_%", "mean"),
    ).round(2)
    resume.to_csv(OUT / "strategies.csv")
    print(f"\n=== Comparaison des stratégies ({len(q)} questions, impacts estimés, moyenne par question) ===")
    print(resume.T.to_string())
    print(f"Gain net GreenPick : SLM approché par {PROXY_SLM[0]} à {PROXY_SLM[1]} tokens (surestimation).")
    return resume


JEUX_SEUILS = {
    "fixes 0,60 / 0,75 / 0,90": ("fixes", {1: 0.60, 2: 0.75, 3: 0.90}),
    "quantiles 25 / 50 / 80 (retenu)": ("quantiles", {1: 0.25, 2: 0.50, 3: 0.80}),
    "quantiles 50 / 70 / 90 (strict)": ("quantiles", {1: 0.50, 2: 0.70, 3: 0.90}),
}


def comparer_seuils():
    """Gain carbone et compétence conservée de GreenPick pour 3 jeux de seuils."""
    q = charger_questions()
    lignes = []
    for nom, (mode, valeurs) in JEUX_SEUILS.items():
        seuils = calculer_seuils(mode, valeurs)
        for _, l in q.iterrows():
            d = evaluer(formulaire_etiquete(l), seuils=seuils)
            lignes.append({"jeu": nom, "question": l["question"][:60], "modele": d["choix"],
                           "gain_carbone_%": d["gains"]["carbone_g"],
                           "competence_conservee_%": d["gains"]["competence_conservee"],
                           "nb_candidats": len(d["candidats"]),
                           "repli": any("seuils" in a for a in d["alertes"])})
    res = pd.DataFrame(lignes)
    OUT.mkdir(exist_ok=True)
    res.to_csv(OUT / "seuils_detail.csv", index=False)
    bilan = res.groupby("jeu", sort=False).agg(
        gain_carbone_pct=("gain_carbone_%", "mean"),
        competence_conservee_pct=("competence_conservee_%", "mean"),
        candidats_moyens=("nb_candidats", "mean"),
        questions_sans_candidat=("repli", "sum"),
        modeles_differents=("modele", "nunique")).round(1)
    bilan.to_csv(OUT / "seuils.csv")
    print(f"\n=== 3 jeux de seuils ({len(q)} questions étiquetées, impacts estimés) ===")
    print(bilan.to_string())
    print("Compétence conservée : moyenne des questions où le modèle choisi a un score "
          "(une question triviale peut choisir un modèle sans score « general »).")
    return bilan


def classificateur(modeles=None):
    from analyseur import analyser
    q = charger_questions()
    modeles = modeles or [C.SLM_MODELE, C.SLM_MODELE_COMPARAISON]
    bilan = []
    for mod in modeles:
        lignes = []
        for _, l in q.iterrows():
            f, info = analyser(l["question"], modele=mod)
            vrai = formulaire_etiquete(l)
            comps_v = {c for c in COMPS if vrai[c] > 0}
            comps_p = {c for c in COMPS if f[c] > 0}
            lignes.append({
                "question": l["question"], "attendu": json.dumps(vrai), "predit": json.dumps(f),
                "competences_correctes": comps_v == comps_p,
                "sous_estime": any(f[c] < vrai[c] for c in comps_v),
                "length_correcte": f["length"] == vrai["length"],
                "urgent_correct": f["urgent"] == vrai["urgent"],
                "json_valide": info["json_valide"], "duree_s": info["duree_s"]})
            print(".", end="", flush=True)
        d = pd.DataFrame(lignes)
        OUT.mkdir(exist_ok=True)
        d.to_csv(OUT / f"classificateur_{mod.replace(':', '_')}.csv", index=False)
        bilan.append({"modele": mod,
                      "competences_correctes_% (cible >= 85)": 100 * d["competences_correctes"].mean(),
                      "notes_sous_estimees_% (cible <= 10)": 100 * d["sous_estime"].mean(),
                      "length_correcte_%": 100 * d["length_correcte"].mean(),
                      "urgent_correct_%": 100 * d["urgent_correct"].mean(),
                      "json_valides_%": 100 * d["json_valide"].mean(),
                      "temps_moyen_s (cible <= 3)": d["duree_s"].mean(),
                      "temps_max_s": d["duree_s"].max()})
    b = pd.DataFrame(bilan).set_index("modele").round(2)
    b.to_csv(OUT / "classificateur.csv")
    print("\n=== Classificateur ===")
    print(b.T.to_string())
    return b


def sobriete(n=10):
    """Tokens de sortie avec et sans prompt de sobriété. La qualité est à juger à la main
    dans resultats/sobriete.csv (colonnes reponse_avec / reponse_sans)."""
    from reponse import repondre
    q = charger_questions().head(n)
    lignes = []
    for _, l in q.iterrows():
        f = formulaire_etiquete(l)
        d = evaluer(f)
        hist = [{"role": "user", "content": l["question"]}]
        avec = repondre(hist, d, f["length"], sobriete=True)
        sans = repondre(hist, d, f["length"], sobriete=False)
        lignes.append({"question": l["question"], "modele": avec["repondu_par"],
                       "tokens_avec": avec["usage"].get("completion_tokens"),
                       "tokens_sans": sans["usage"].get("completion_tokens"),
                       "reponse_avec": avec["texte"], "reponse_sans": sans["texte"],
                       "qualite_avec_ok": "", "qualite_sans_ok": ""})
        print(".", end="", flush=True)
    d = pd.DataFrame(lignes)
    OUT.mkdir(exist_ok=True)
    d.to_csv(OUT / "sobriete.csv", index=False)
    ta, ts = d["tokens_avec"].sum(), d["tokens_sans"].sum()
    print(f"\n=== Sobriété ({len(d)} questions) ===\nTokens de sortie : avec {ta}, sans {ts}, "
          f"réduction {100 * (1 - ta / ts):.1f} %  (qualité : à évaluer dans resultats/sobriete.csv)")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "strategies"
    if cmd in ("seuils", "tout"):
        comparer_seuils()
    if cmd in ("strategies", "tout"):
        strategies()
    if cmd in ("classificateur", "tout"):
        classificateur()
    if cmd in ("sobriete", "tout"):
        sobriete()
