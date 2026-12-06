"""Démo : classificateur (SLM) + décision sur quelques questions. python demo_questions.py"""
from analyseur import analyser
from decision import evaluer
from reponse import IDS

QUESTIONS = ["Salut", "Résume ce texte en 3 lignes", "Écris une fonction qui trie une liste",
             "Démontre ce théorème d'analyse", "Débogue cette API complexe"]

if __name__ == "__main__":
    analyser("échauffement")  # charge le modèle en mémoire
    for q in QUESTIONS:
        f, info = analyser(q)
        d = evaluer(f)
        notes = {k: v for k, v in f.items() if k in d["seuils"]} or "aucune (triviale)"
        g = d["gains"]
        print(f"\n« {q} »  [{info['modele']}, {info['duree_s']} s]")
        print(f"  besoins : {notes} · {f['length']} · urgent={f['urgent']} · seuils {d['seuils']}")
        print(f"  -> {d['choix']}  ({len(d['candidats'])} candidats, OpenRouter : "
              f"{'oui' if d["choix"] in IDS.index else 'non'})")
        print(f"  vs {d['reference']} : carbone -{g['carbone_g']} % (estimé), "
              f"compétence conservée {g['competence_conservee']} %")
        for a in d["alertes"]:
            print("  !", a)
