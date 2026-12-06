# 🌱 GreenPick

**Le bon modèle, pas le plus gros.** GreenPick choisit automatiquement, pour chaque question,
le LLM **suffisant** dont l'impact environnemental **estimé** est le plus faible.
Projet du hackathon MindShift 3.0 (GDSC), thème Data Science et IA durable.

## Comment ça marche
1. L'utilisateur écrit sa question. Il n'y a aucun réglage.
2. Si la conversation est longue (plus de 2000 tokens), un petit LLM local résume l'ancien historique (`resume.py`).
3. Un SLM local (`qwen3.5:4b` via Ollama) remplit un formulaire JSON : les compétences nécessaires (0 à 3), la longueur de réponse et l'urgence (`analyseur.py`).
4. Le **code** élimine les modèles dont les scores normalisés n'atteignent pas les seuils (`decision.py`).
5. Le **code** choisit, parmi les candidats, celui qui a l'impact estimé minimal à la bonne longueur de sortie.
6. Un prompt caché de sobriété est ajouté (`prompts.py`), puis le modèle choisi répond via OpenRouter (`reponse.py`).

Les petits modèles comprennent et résument. Le code compare et décide.

## Installation
```powershell
pip install -r requirements.txt
ollama pull qwen3.5:4b
ollama pull qwen3.5:2b
copy .env.example .env      # puis renseigner OPENROUTER_API_KEY
python build_profiles.py    # requiert data_propre.csv (voir Données)
streamlit run app.py
```
Sans clé OpenRouter, la réponse est donnée par le modèle local, et l'interface le signale.

## Données
| fichier | rôle |
|---|---|
| `liste_modeles_impact_par_tokens.csv` | base de l'équipe : 82 modèles × 4 longueurs (300, 1000, 1500, 2000 tokens), colonne `Impact` combinée |
| `master_environmental_dataset.csv` | jeu officiel MindShift (59 926 lignes, 82 modèles, instantanés de 2026). Non versionné (75 Mo) |
| `data_propre.csv` | jeu officiel nettoyé par `correlation_v2.py`. Non versionné |
| `data/correspondance.csv` | liaison des deux bases : 82/82 modèles par nom identique, **à valider par l'équipe** |
| `data/profils.csv` | un score par modèle et par compétence, normalisé (score / meilleur score), avec sa source |
| `data/impacts.csv` | carbone (gCO2e), énergie (Wh), eau (mL, site et source), délai du premier token, par modèle et par longueur |
| `data/non_couverts.csv` | couples modèle × compétence sans score |
| `data/openrouter_ids.csv` | identifiants OpenRouter, vérifiés sur la liste publique de l'API le 2026-12-06 |
| `data/questions_test.csv` | 40 questions de test étiquetées (**brouillon à valider par l'équipe**) |

**Impacts (estimés).** Pour chaque modèle et chaque longueur, on fait la moyenne des colonnes `Mean Combined Carbon/Energy/Water (Site & Source)` sur tous les instantanés. Cette moyenne correspond à la colonne `Impact` de la base de l'équipe (corrélation de 0,988 avec le carbone). Option `AGREGATION_IMPACT = "last"` dans `config.py`. 30 lignes n'ont pas d'impact (la plupart à 2000 tokens) : les modèles concernés sont exclus à cette longueur.

**Performances.** Les scores viennent uniquement du jeu officiel : dernier instantané où le benchmark est renseigné. Aucun score n'est inventé.

| compétence | benchmark |
|---|---|
| code | LiveCodeBench |
| science | GPQA Diamond |
| maths | AIME 2025 |
| instructions | IFBench |
| long_document | AA-LCR |
| general | Artificial Analysis Intelligence Index |

Couverture : 387 scores pour 78 modèles. Sans aucun score : GPT-4, Grok 3, Grok 3 mini Reasoning (low), Grok 3 mini Reasoning (low) Fast. Liste complète dans `data/non_couverts.csv`.
Pour compléter un score, ajouter une ligne dans `data/scores_publics.csv` (`modele,competence,score,url,date`, ou `source=mesure interne`), puis relancer `build_profiles.py`.

## Décision
- Seuils sur le score normalisé : note 1 → 0,60 ; note 2 → 0,75 ; note 3 → 0,90.
- Délai du premier token : 5 s maximum si la question est urgente, 30 s sinon.
- Impact = (carbone/carbone_max + énergie/énergie_max + eau/eau_max) / 3, avec les maximums pris sur tous les modèles à la même longueur.
- Aucun candidat : on relâche le délai, puis on prend le modèle le plus compétent, et on le signale.

## Prompt caché de sobriété
Il est ajouté en message système et n'est pas affiché :
```
Réponds directement et de façon concise, dans la langue de l'utilisateur.
Pas d'introduction, de répétition de la question ni de conclusion inutile.
Développe seulement si c'est nécessaire pour que la réponse soit juste et complète.
Vise au maximum {n_tokens} tokens.
```
`max_tokens` = n_tokens × 1,5, plus 2000 tokens pour les modèles qui raisonnent. Mesure : `python evaluation.py sobriete`.

## Résultats (impacts estimés)
`python evaluation.py strategies` : 40 questions de test, formulaires étiquetés, moyenne par question.

| stratégie | modèle suffisant | compétence conservée | carbone (g) | gain carbone |
|---|---|---|---|---|
| toujours le meilleur | 97,5 % | 100 % | 5,63 | 0 % |
| aléatoire parmi candidats | 97,5 % | 81,6 % | 1,67 | −56,0 % |
| plus sobre sans contrainte | 5 % | 34,5 % | 0,04 | −98,9 % |
| **GreenPick** | **97,5 %** | 79,1 % | **0,77** | **−77,8 %** |

Gain net GreenPick (SLM inclus) : −75,9 % de carbone. *Approximation :* aucun SLM local de 2 à 4 B n'est dans le jeu, donc l'appel au SLM est estimé par Llama 3.2 3B à 300 tokens, ce qui le surestime.
Le résumé réduit les tokens **d'entrée**. Le jeu de données modélise les longueurs de **sortie**, donc nous rapportons les tokens économisés sans en déduire un gain environnemental.

Classificateur et sobriété : voir `resultats/` après `python evaluation.py classificateur` et `python evaluation.py sobriete`.

## Limites
- Les impacts sont des estimations du jeu officiel. Ils ne mesurent pas notre usage réel.
- Via OpenRouter, l'hébergeur peut différer de celui du jeu (par exemple Llama sur AWS dans le jeu). Ce point est noté dans `data/openrouter_ids.csv`.
- Plusieurs modèles du jeu ne sont plus proposés par OpenRouter (Gemini 2.5, Claude 3.x, Grok 3...). Dans ce cas, GreenPick répond avec le candidat accessible le plus sobre et l'affiche.
- Les seuils sont à calibrer sur davantage de questions.

## Déclaration des données externes
- Jeu officiel MindShift 3.0 : `master_environmental_dataset.csv`.
- Liste publique des modèles OpenRouter (`https://openrouter.ai/api/v1/models`, consultée le 2026-12-06) : identifiants seulement, aucun score.
- Aucune autre source de score n'est utilisée pour l'instant. Toute source ajoutée sera listée ici avec son URL et sa date.

## Licence
MIT, voir `LICENSE`.
