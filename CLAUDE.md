# GreenPick : hackathon MindShift 3.0 (Data Science et IA durable, 24 h)

## La solution
1. L'utilisateur écrit une question (aucun réglage).
2. Si la conversation est longue, un petit LLM la résume.
3. Un SLM classificateur extrait les performances nécessaires pour répondre.
4. Le code élimine les modèles insuffisants en comparant ces besoins à leurs scores.
5. Le code choisit le modèle optimal : le plus faible impact environnemental.
6. Un prompt caché de sobriété est ajouté, puis le modèle choisi répond.

Les petits modèles comprennent et résument. **Le code compare et décide.**

## Règles de travail
- Réponds en français. Code simple et lisible.
- Priorité : un prototype qui marche de bout en bout, puis les améliorations.
- Une étape à la fois, testée, puis commit.
- **N'invente jamais de score de performance, d'impact ou de résultat.**
- Écrire « estimé » pour tout impact environnemental.
- Aucune valeur manquante remplie en silence.
- Constantes dans `config.py`. Clés API dans `.env`, listé dans `.gitignore`.

## Données
- `data/llm_impact.csv` : base de l'équipe (LLM disponibles et impact). **Commence par l'ouvrir et décrire ses colonnes** ; adapte le nom du fichier si besoin.
- `data/master_environmental_dataset.csv` : jeu officiel, à exploiter obligatoirement.
- `data_propre.csv` : version nettoyée, produite par `correlation_v2.py`.
- L'impact est par requête pour 4 longueurs de sortie : 300, 1000, 1500, 2000 tokens. Ce n'est pas un coût par token constant : choisir la ligne de la bonne longueur.

## Profils de performance : `build_profiles.py` -> `data/profils.csv`
La base de l'équipe n'a pas les performances. **Ne pas les créer de mémoire.** Les construire ainsi :
1. Prendre les benchmarks de `data_propre.csv`, dernier instantané par modèle.
2. Relier les modèles des deux bases par nom ou `API ID`. Écrire la table de correspondance dans `data/correspondance.csv` et la faire valider par l'équipe. Ne pas confondre deux variantes (mini, nano, niveau de raisonnement).
3. Score normalisé = score / meilleur score du benchmark.
4. Score manquant, dans cet ordre : source publique avec URL et date (déclarée dans le README) ; sinon mesure par notre propre mini test, marquée « mesure interne » ; sinon laisser vide, le modèle n'est pas retenu pour cette compétence.
5. Colonne `source` pour chaque score. Lister les modèles et compétences non couverts.

| compétence | benchmark |
|---|---|
| code | LiveCodeBench (Coding) |
| science | GPQA Diamond (Scientific Reasoning) |
| maths | AIME 2025 (Competition Math) |
| instructions | IFBench (Instruction Following) |
| long_document | AA-LCR (Long Context Reasoning) |
| general | Artificial Analysis Intelligence Index |

## Classificateur : `analyseur.py`
Sortie JSON uniquement :
```json
{"code": 0, "science": 0, "maths": 0, "instructions": 0,
 "long_document": 0, "general": 0, "length": "Medium", "urgent": false}
```
- 0 pas nécessaire, 1 basique, 2 intermédiaire, 3 expert. Niveau minimal suffisant.
- Au maximum 2 compétences > 0. Sinon rien de précis : `general` de 1 à 3.
- length : Short 300, Medium 1000, Long 1500, Extra Long 2000 tokens de réponse.
- SLM : `qwen3.5:4b` via Ollama (comparer avec `qwen3.5:2b`), température 0, sans mode réflexion, schéma JSON imposé par `format`.
- JSON invalide : un nouvel essai, puis general=2, Medium, urgent=false.
- Le SLM ne répond pas à la question et ne choisit pas le modèle.

## Décision : `decision.py`
1. Seuils sur le score normalisé : note 1 = 0,60 ; 2 = 0,75 ; 3 = 0,90 (à tester).
2. Garder les modèles qui passent **tous** les seuils demandés.
3. Délai (`First AnswerToken (s)`) : 5 s si urgent, sinon 30 s.
4. Impact = (carbone/carbone_max + énergie/énergie_max + eau/eau_max) / 3.
   Maximums calculés sur tous les modèles de la base, pour la même longueur.
5. Choisir l'impact minimal.
6. Aucun candidat : relâcher le délai, puis prendre le plus compétent, et le signaler.
7. Valeur d'impact absente ou <= 0 : exclure le modèle.

## Prompt caché de sobriété : `prompts.py`
Ajouté en message système, non affiché dans la conversation :
```
Réponds directement et de façon concise, dans la langue de l'utilisateur.
Pas d'introduction, de répétition de la question ni de conclusion inutile.
Développe seulement si c'est nécessaire pour que la réponse soit juste et complète.
Vise au maximum {n_tokens} tokens.
```
- `n_tokens` selon `length`. Fixer aussi `max_tokens` avec une marge, pour éviter de couper la réponse (tenir compte des tokens de raisonnement).
- Mesurer les tokens et la qualité avec et sans ce prompt sur les questions de test.
- Mentionner ce prompt dans le README.

## Résumé des longues conversations : `resume.py`
- Automatique si l'historique dépasse 2000 tokens (constante ajustable) ; activable ou non dans `config.py`.
- Un petit LLM résume l'ancien historique. Conserver tels quels la question actuelle, les derniers échanges, le code, les chiffres et les consignes de l'utilisateur.
- En cas d'échec, envoyer l'historique original.
- Mesurer les tokens d'entrée avant et après, et le coût du résumé.
- Le dataset modélise les longueurs de **sortie** : ne pas en déduire un gain environnemental du résumé. Rapporter les tokens économisés, ou une estimation clairement étiquetée.

## Métriques : `evaluation.py`
- Référence : modèle au meilleur score normalisé moyen sur les compétences demandées, même longueur.
- Gain carbone, énergie, eau (%) ; compétence conservée (%).
- Gain net = référence - (modèle choisi + SLM + résumé) ; indiquer les approximations.
- Classificateur sur `data/questions_test.csv` (30 à 50 questions étiquetées par l'équipe) : compétences correctes (cible >= 85 %), notes sous-estimées (<= 10 %), JSON valides, temps (<= 3 s).
- Comparer : toujours le meilleur, aléatoire parmi les candidats, plus sobre sans contrainte, GreenPick.

## Interface : `app.py` (Streamlit)
- Conversation, modèle choisi et gain estimé.
- Panneau replié « Pourquoi ce modèle ? » : formulaire, candidats, scores et sources, impacts.
- Indiquer quand un résumé a été utilisé.
- Si le modèle choisi n'est pas accessible par API : le dire et indiquer quel modèle a répondu.

## Livrables obligatoires
Prototype qui fonctionne, dépôt GitHub, README, `requirements.txt`, `LICENSE` (MIT), démo enregistrée, présentation, déclaration des données externes.

## Ordre
1. Inspecter les deux bases. 2. `build_profiles.py`. 3. `decision.py`. 4. `analyseur.py`.
5. `app.py` + prompt de sobriété. 6. `resume.py`. 7. `evaluation.py`. 8. Livrables.
