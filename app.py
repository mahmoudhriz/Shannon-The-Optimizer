"""GreenPick : interface Streamlit.  Lancer : streamlit run app.py"""
import altair as alt
import pandas as pd
import streamlit as st
import config as C
from analyseur import analyser
from decision import evaluer
from resume import resumer
from reponse import repondre, IDS

COULEUR_CHOIX, COULEUR_REF = "#257de0", "#f47230"   # palette catégorielle validée (slots 1 et 2)
MESURES = [("carbone_g", "Carbone", "gCO2e"), ("energie_wh", "Énergie", "Wh"), ("eau_ml", "Eau", "mL")]

st.set_page_config(page_title="GreenPick", page_icon="🌱", layout="centered")
st.title("🌱 GreenPick")
st.caption("Posez votre question : GreenPick choisit le modèle suffisant le plus sobre. "
           "Tous les impacts sont **estimés** (jeu officiel MindShift).")
if C.DEMO_MODE:
    st.info(f"**Mode démo** : le modèle choisi n'est pas appelé (aucun appel payant). "
            f"La réponse est générée localement par **{C.MODELE_LOCAL_REPONSE}** (Ollama).")

if "messages" not in st.session_state:
    st.session_state.messages = []   # {role, content, meta}
    st.session_state.cumul = {"carbone_g": 0.0, "energie_wh": 0.0, "eau_ml": 0.0}

with st.sidebar:
    st.subheader("Économies cumulées (estimées)")
    cu = st.session_state.cumul
    st.metric("Carbone évité", f"{cu['carbone_g']:.2f} gCO2e")
    st.metric("Énergie évitée", f"{cu['energie_wh']:.2f} Wh")
    st.metric("Eau évitée", f"{cu['eau_ml']:.1f} mL")
    st.caption("Par rapport au modèle le plus compétent, à chaque question.")
    if st.button("Nouvelle conversation"):
        st.session_state.clear()
        st.rerun()


def texte_besoins(d, f):
    if d["triviale"]:
        return "aucune (question triviale)"
    return " · ".join(f"{c} {n}" for c, n in d["besoins"].items())


def bandeau(meta):
    """Résumé du choix, affiché au-dessus de chaque réponse."""
    d, f = meta["decision"], meta["formulaire"]
    g = d["gains"]
    with st.container(border=True):
        st.markdown(f"#### 🌱 Modèle choisi : {d['choix']}")
        c1, c2, c3 = st.columns([1, 1.6, 1])
        c1.metric("Candidats", f"{len(d['candidats'])} / {d['n_total']}")
        with c2:   # texte libre : st.metric tronquerait « science 3 · maths 2 »
            st.caption("Compétences détectées")
            st.markdown(f"**{texte_besoins(d, f)}**")
        with c3:
            st.caption("Longueur visée")
            st.markdown(f"**{d['tokens']} tokens**" + (" · ⏱️ urgent" if f["urgent"] else ""))
        cols = st.columns(3)
        for col, (k, nom, unite) in zip(cols, MESURES):
            col.metric(f"{nom} estimé ({unite})", f"{g['choix'][k]:.3g}",
                       delta=f"{-g[k]:+.1f} % vs plus compétent", delta_color="inverse")
        cc = g["competence_conservee"]
        st.caption(f"Comparé au modèle le plus compétent : **{d['reference']}** · compétence conservée : "
                   f"**{cc if cc is not None else 'n/d'} %** · gain carbone estimé **{g['carbone_g']} %**")


def graphique(d, cle):
    """Impact du modèle choisi contre le modèle le plus compétent, en % du second (base 100)."""
    g = d["gains"]
    lignes = []
    for k, nom, unite in MESURES:
        for role, modele, couleur in [("Plus compétent", d["reference"], COULEUR_REF),
                                      ("Choisi", d["choix"], COULEUR_CHOIX)]:
            v = g["reference" if role == "Plus compétent" else "choix"][k]
            pct = 100 * v / g["reference"][k]
            lignes.append({"mesure": nom, "role": role, "modele": modele, "pct": pct,
                           "valeur": f"{v:.3g} {unite}",
                           "etiquette": f"{v:.3g} {unite}" + ("" if role == "Plus compétent"
                                                              else f" ({pct:.0f} %)")})
    df = pd.DataFrame(lignes)
    base = alt.Chart(df).encode(
        y=alt.Y("mesure:N", title=None, sort=[m[1] for m in MESURES]),
        yOffset=alt.YOffset("role:N", sort=["Plus compétent", "Choisi"]),
        x=alt.X("pct:Q", title="% de l'impact du modèle le plus compétent (estimé)",
                scale=alt.Scale(domain=[0, 135]),
                axis=alt.Axis(grid=True, values=[0, 25, 50, 75, 100])),
    )
    barres = base.mark_bar(cornerRadiusEnd=4, size=16).encode(
        color=alt.Color("role:N", title=None, sort=["Plus compétent", "Choisi"],
                        scale=alt.Scale(domain=["Plus compétent", "Choisi"],
                                        range=[COULEUR_REF, COULEUR_CHOIX]),
                        legend=alt.Legend(orient="top")),
        tooltip=[alt.Tooltip("modele:N", title="Modèle"), alt.Tooltip("mesure:N", title="Mesure"),
                 alt.Tooltip("valeur:N", title="Valeur estimée"),
                 alt.Tooltip("pct:Q", title="% du plus compétent", format=".1f")])
    etiquettes = base.mark_text(align="left", dx=5, fontSize=12, color="#8a8a8a").encode(
        text="etiquette:N")
    st.altair_chart((barres + etiquettes).properties(height=300, title="Impact estimé : modèle choisi contre le plus compétent"), width="stretch", key=cle)


def pourquoi(meta, cle):
    d, f, a = meta["decision"], meta["formulaire"], meta["analyse"]
    with st.expander("Pourquoi ce modèle ?"):
        st.markdown(f"**1. Formulaire rempli par le SLM** ({a['modele']}, {a['duree_s']} s, "
                    f"JSON {'valide' if a['json_valide'] else 'invalide → valeurs par défaut'})")
        st.json(f)
        seuils = (", ".join(f"{c} ≥ {v:.2f}" for c, v in d["seuils"].items())
                  or "question triviale : toute compétence acceptée")
        if d["seuils"]:
            seuils += " (score normalisé, quantiles)"
        st.markdown(f"**2. Règles** : {seuils} · premier token "
                    f"≤ {d['delai_max']:.0f} s · impacts à {d['tokens']} tokens")

        st.markdown(f"**3. Les 5 meilleurs candidats** (sur {len(d['candidats'])}, impact croissant)")
        t = d["table"].loc[[m for m in d["table"].index if m in d["candidats"] or m == d["choix"]]]
        t = t.sort_values("impact").head(5)
        comps = [c for c in t.columns if c in C.COMPETENCES]
        top = pd.DataFrame({
            "modèle": t.index,
            **{f"score {c}": t[c].round(2).values for c in comps},
            "impact (0-1)": t["impact"].round(3).values,
            "carbone gCO2e": t["carbone_g"].round(3).values,
            "énergie Wh": t["energie_wh"].round(3).values,
            "eau mL": t["eau_ml"].round(2).values,
            "délai s": t["delai_s"].round(1).values,
            "OpenRouter": ["oui" if m in IDS.index else "non" for m in t.index],
        })
        top.insert(0, "", ["✅ choisi" if m == d["choix"] else "" for m in t.index])
        st.dataframe(top, hide_index=True, width="stretch")

        e = d["elimines"]
        compte = e["type"].value_counts().to_dict()
        st.markdown(f"**4. Modèles éliminés : {len(e)}** · " +
                    " · ".join(f"{n} ({k})" for k, n in compte.items()))
        st.dataframe(e.rename(columns={"modele": "modèle", "type": "cause"}),
                     hide_index=True, width="stretch", height=240)

        st.markdown("**Sources des scores du modèle choisi**")
        st.json(d["sources_choix"])
        st.caption("Impact = moyenne de carbone, énergie et eau, chacun divisé par le maximum de la base "
                   "à cette longueur. Toutes les valeurs sont estimées.")


def afficher(meta, cle):
    d, rep = meta["decision"], meta["reponse"]
    bandeau(meta)
    graphique(d, cle)
    if rep.get("demo"):
        st.info(f"Mode démo : **{d['choix']}** n'a pas été appelé. "
                f"Réponse générée localement par **{rep['repondu_par']}**.")
    elif rep["repondu_par"] != d["choix"]:
        st.warning(f"Le modèle choisi ({d['choix']}) n'est pas accessible par API. "
                   f"Réponse fournie par : **{rep['repondu_par']}**.")
    if meta["resume"]["utilise"]:
        r = meta["resume"]
        st.info(f"Conversation résumée : {r['tokens_avant']} → {r['tokens_apres']} tokens d'entrée "
                f"(approximation tiktoken).")
    for al in d["alertes"]:
        st.warning(al)
    st.markdown(meta["texte"])
    pourquoi(meta, cle)


for i, m in enumerate(st.session_state.messages):
    with st.chat_message(m["role"]):
        if m.get("meta"):
            afficher(m["meta"], f"graph_{i}")
        else:
            st.markdown(m["content"])

question = st.chat_input("Votre question…")
if question:
    st.session_state.messages.append({"role": "user", "content": question})
    with st.chat_message("user"):
        st.markdown(question)
    with st.chat_message("assistant"):
        historique = [{"role": m["role"], "content": m["content"]} for m in st.session_state.messages]
        with st.spinner("Analyse de la question…"):
            envoi, info_resume = resumer(historique)
            # Le classificateur lit la question actuelle (et le résumé s'il existe)
            contexte = question if not info_resume["utilise"] else \
                f"Contexte : {info_resume['resume'][:1500]}\n\nQuestion : {question}"
            formulaire, info_analyse = analyser(contexte)
            decision = evaluer(formulaire)
        attente = (f"Réponse locale ({C.MODELE_LOCAL_REPONSE}), mode démo…" if C.DEMO_MODE
                   else f"Réponse avec {decision['choix']}…")
        with st.spinner(attente):
            rep = repondre(envoi, decision, formulaire["length"])
    for k in st.session_state.cumul:
        st.session_state.cumul[k] += decision["gains"]["reference"][k] - decision["gains"]["choix"][k]
    meta = {"decision": decision, "formulaire": formulaire, "analyse": info_analyse,
            "resume": info_resume, "reponse": rep, "texte": rep["texte"]}
    st.session_state.messages.append({"role": "assistant", "content": rep["texte"], "meta": meta})
    st.rerun()
