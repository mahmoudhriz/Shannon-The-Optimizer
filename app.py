"""GreenPick : interface Streamlit.  Lancer : streamlit run app.py"""
import streamlit as st
import pandas as pd
import config as C
from analyseur import analyser
from decision import evaluer
from resume import resumer
from reponse import repondre, accessible

st.set_page_config(page_title="GreenPick", page_icon="🌱", layout="centered")
st.title("🌱 GreenPick")
st.caption("Posez votre question : GreenPick choisit le modèle suffisant le plus sobre. "
           "Tous les impacts sont **estimés** (jeu officiel MindShift).")

if "messages" not in st.session_state:
    st.session_state.messages = []   # {role, content, meta}
    st.session_state.cumul = {"carbone_g": 0.0, "energie_wh": 0.0, "eau_ml": 0.0}

with st.sidebar:
    st.subheader("Économies cumulées (estimées)")
    cu = st.session_state.cumul
    st.metric("Carbone évité", f"{cu['carbone_g']:.2f} gCO2e")
    st.metric("Énergie évitée", f"{cu['energie_wh']:.2f} Wh")
    st.metric("Eau évitée", f"{cu['eau_ml']:.1f} mL")
    st.caption("Par rapport au modèle le plus compétent pour chaque question.")
    if st.button("Nouvelle conversation"):
        st.session_state.clear()
        st.rerun()


def afficher_details(meta):
    d, f, a = meta["decision"], meta["formulaire"], meta["analyse"]
    g = d["gains"]
    st.caption(f"**Modèle choisi : {d['choix']}** · gain estimé vs {d['reference']} : "
               f"carbone −{g['carbone_g']} %, énergie −{g['energie_wh']} %, eau −{g['eau_ml']} % · "
               f"compétence conservée {g['competence_conservee'] if g['competence_conservee'] is not None else 'n/d'} %")
    rep = meta["reponse"]
    if rep["repondu_par"] != d["choix"]:
        st.warning(f"Le modèle choisi ({d['choix']}) n'est pas accessible par API. "
                   f"Réponse fournie par : **{rep['repondu_par']}**.")
    if meta["resume"]["utilise"]:
        r = meta["resume"]
        st.info(f"Conversation résumée : {r['tokens_avant']} → {r['tokens_apres']} tokens d'entrée "
                f"(approximation tiktoken).")
    for al in d["alertes"]:
        st.warning(al)
    with st.expander("Pourquoi ce modèle ?"):
        st.markdown("**Formulaire du classificateur** "
                    f"({a['modele']}, {a['duree_s']} s, JSON {'valide' if a['json_valide'] else 'invalide → défaut'})")
        st.json(f)
        seuils = (", ".join(f"{c} ≥ {v:.2f}" for c, v in d["seuils"].items())
                  or "question triviale : tout modèle admissible")
        st.markdown(f"**Règles** : {seuils} (score normalisé) · délai max {d['delai_max']:.0f} s · "
                    f"longueur {d['tokens']} tokens · {len(d['candidats'])} candidats")
        t = d["table"].copy()
        t["API"] = [("oui" if accessible(m) else "non") for m in t.index]
        st.dataframe(t.round(3), use_container_width=True)
        st.markdown("**Sources des scores du modèle choisi**")
        st.json(d["sources_choix"])
        st.caption("Impact = moyenne de carbone, énergie et eau, chacun divisé par le maximum de la base "
                   "à cette longueur. Valeurs estimées.")


for m in st.session_state.messages:
    with st.chat_message(m["role"]):
        st.markdown(m["content"])
        if m.get("meta"):
            afficher_details(m["meta"])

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
        with st.spinner(f"Réponse avec {decision['choix']}…"):
            rep = repondre(envoi, decision, formulaire["length"])
        st.markdown(rep["texte"])
        meta = {"decision": decision, "formulaire": formulaire, "analyse": info_analyse,
                "resume": info_resume, "reponse": rep}
        afficher_details(meta)
        for k in st.session_state.cumul:
            st.session_state.cumul[k] += decision["gains"]["reference"][k] - decision["gains"]["choix"][k]
    st.session_state.messages.append({"role": "assistant", "content": rep["texte"], "meta": meta})
    st.rerun()
