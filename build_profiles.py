"""Construit les profils de performance et les impacts des modèles.

Entrées : base de l'équipe + data_propre.csv (jeu officiel nettoyé).
Sorties (dossier data/) :
  correspondance.csv  modèle équipe -> modèle du jeu officiel (à valider par l'équipe)
  profils.csv         un score par modèle et par compétence, normalisé, avec sa source
  impacts.csv         carbone, énergie, eau, délai par modèle et par longueur (estimés)
  non_couverts.csv    modèles et compétences sans score

Aucun score n'est inventé : un score absent reste vide (sauf s'il est fourni
dans data/scores_publics.csv avec URL et date, ou marqué « mesure interne »).
Usage : python build_profiles.py
"""
import re
import pandas as pd
import config as C


def normaliser_nom(nom):
    return re.sub(r"[^a-z0-9.]+", " ", str(nom).lower()).strip()


def charger_officiel():
    cols = ["SnapshotDate", "Model", "API ID", "Query Length",
            C.COL_CARBONE, C.COL_ENERGIE, C.COL_EAU, C.COL_DELAI] + list(C.COMPETENCES.values())
    df = pd.read_csv(C.FICHIER_PROPRE, usecols=cols, low_memory=False)
    df["date"] = pd.to_datetime(df["SnapshotDate"], format="%m/%d/%Y")
    return df


def construire_correspondance(equipe, officiel):
    noms_off = officiel["Model"].unique()
    par_norm = {normaliser_nom(n): n for n in noms_off}
    api = officiel.drop_duplicates("Model").set_index("Model")["API ID"]
    lignes = []
    for nom in sorted(equipe["Model"].unique()):
        if nom in noms_off:
            cible, methode = nom, "nom identique"
        elif normaliser_nom(nom) in par_norm:
            cible, methode = par_norm[normaliser_nom(nom)], "nom normalisé"
        else:
            cible, methode = None, "AUCUNE"
        lignes.append({"modele_equipe": nom, "modele_officiel": cible,
                       "api_id": api.get(cible), "methode": methode, "valide_par_equipe": ""})
    return pd.DataFrame(lignes)


def scores_benchmarks(officiel):
    """Dernier instantané par modèle et par benchmark (dernière date où le score existe)."""
    lignes = []
    for comp, bench in C.COMPETENCES.items():
        sous = officiel.dropna(subset=[bench])
        for modele, g in sous.groupby("Model"):
            dern = g[g["date"] == g["date"].max()]
            valeurs = dern[bench].unique()
            score = float(dern[bench].median())
            source = f"jeu officiel, instantané du {dern['date'].iloc[0]:%Y-%m-%d}"
            if len(valeurs) > 1:
                source += f" (médiane de {len(valeurs)} valeurs différentes ce jour-là)"
            lignes.append({"modele": modele, "competence": comp, "benchmark": bench,
                           "score": score, "source": source})
    return pd.DataFrame(lignes)


def ajouter_scores_publics(profils):
    """Scores fournis par l'équipe : colonnes modele, competence, score, url, date (ou source)."""
    if not C.FICHIER_SOURCES_PUBLIQUES.exists():
        return profils
    pub = pd.read_csv(C.FICHIER_SOURCES_PUBLIQUES).dropna(subset=["score"])
    deja = set(zip(profils["modele"], profils["competence"]))
    ajout = []
    for _, r in pub.iterrows():
        if (r["modele"], r["competence"]) in deja:
            continue  # le jeu officiel reste prioritaire
        if pd.notna(r.get("url")) and pd.notna(r.get("date")):
            source = f"source publique : {r['url']} ({r['date']})"
        elif str(r.get("source", "")).strip() == "mesure interne":
            source = "mesure interne"
        else:
            print(f"  ignoré (ni URL+date ni mesure interne) : {r['modele']} / {r['competence']}")
            continue
        ajout.append({"modele": r["modele"], "competence": r["competence"],
                      "benchmark": C.COMPETENCES[r["competence"]], "score": float(r["score"]),
                      "source": source})
    return pd.concat([profils, pd.DataFrame(ajout)], ignore_index=True)


def construire_impacts(officiel, equipe):
    cols = [C.COL_CARBONE, C.COL_ENERGIE, C.COL_EAU, C.COL_DELAI]
    g = officiel.groupby(["Model", "Query Length"])
    if C.AGREGATION_IMPACT == "last":
        imp = officiel.sort_values("date").groupby(["Model", "Query Length"])[cols].last()
    else:
        imp = g[cols].mean()
    imp["n_instantanes"] = g.size()
    imp = imp.reset_index().rename(columns={
        "Model": "modele", "Query Length": "tokens", C.COL_CARBONE: "carbone_g",
        C.COL_ENERGIE: "energie_wh", C.COL_EAU: "eau_ml", C.COL_DELAI: "delai_s"})
    eq = equipe.rename(columns={"Model": "modele", "Query Length": "tokens", "Impact": "impact_equipe"})
    return eq.merge(imp, on=["modele", "tokens"], how="left")


def main():
    C.DATA.mkdir(exist_ok=True)
    equipe = pd.read_csv(C.FICHIER_EQUIPE)
    officiel = charger_officiel()
    print(f"Base équipe : {equipe['Model'].nunique()} modèles, {len(equipe)} lignes")
    print(f"Jeu officiel : {officiel['Model'].nunique()} modèles, {len(officiel)} lignes")

    corr = construire_correspondance(equipe, officiel)
    corr.to_csv(C.FICHIER_CORRESPONDANCE, index=False)
    print(f"Correspondance : {corr['methode'].value_counts().to_dict()}")

    # Profils sur les modèles de la base équipe, via la correspondance
    scores = ajouter_scores_publics(scores_benchmarks(officiel))
    lien = corr.dropna(subset=["modele_officiel"])
    profils = lien.merge(scores, left_on="modele_officiel", right_on="modele")
    profils = profils.drop(columns=["modele"]).rename(columns={"modele_equipe": "modele"})
    meilleur = profils.groupby("competence")["score"].transform("max")
    profils["score_norm"] = (profils["score"] / meilleur).round(4)
    profils = profils[["modele", "competence", "benchmark", "score", "score_norm", "source"]]
    profils.sort_values(["modele", "competence"]).to_csv(C.FICHIER_PROFILS, index=False)

    impacts = construire_impacts(officiel, equipe)
    impacts.to_csv(C.FICHIER_IMPACTS, index=False)

    # Non couverts
    tous = pd.MultiIndex.from_product([sorted(equipe["Model"].unique()), list(C.COMPETENCES)],
                                      names=["modele", "competence"]).to_frame(index=False)
    nc = tous.merge(profils[["modele", "competence"]], how="left", indicator=True)
    nc = nc[nc["_merge"] == "left_only"].drop(columns="_merge")
    nc.to_csv(C.FICHIER_NON_COUVERTS, index=False)

    print(f"\nProfils : {len(profils)} scores pour {profils['modele'].nunique()} modèles")
    print("Scores manquants par compétence :")
    print(nc["competence"].value_counts().reindex(list(C.COMPETENCES), fill_value=0).to_string())
    sans_rien = sorted(set(equipe["Model"]) - set(profils["modele"]))
    print(f"Modèles sans aucun score ({len(sans_rien)}) : {sans_rien}")
    manque = impacts[impacts[["carbone_g", "energie_wh", "eau_ml"]].isna().any(axis=1)]
    print(f"Lignes d'impact manquantes : {len(manque)} (exclues de la décision)")
    ecart = impacts.dropna(subset=["impact_equipe", "carbone_g"])
    print(f"Corrélation impact équipe / carbone officiel : "
          f"{ecart['impact_equipe'].corr(ecart['carbone_g']):.3f}")


if __name__ == "__main__":
    main()
