import streamlit as st
import pandas as pd
import plotly.express as px
from Analyse import analyser_fichier

# Injecter CSS custom
with open("assets/style.css") as f:
    st.markdown(f"<style>{f.read()}</style>", unsafe_allow_html=True)

# --------------------------
# CONFIG
# --------------------------
st.set_page_config(
    page_title="Business Reliability Solution",
    page_icon="",
    layout="wide"
)

# --------------------------
# SIDEBAR NAV
# --------------------------
st.sidebar.title(" Navigation")
page = st.sidebar.radio(
    "Choisissez une page",
    [" Analyse", " Visualisation", " Export"],
    index=0
)

# --------------------------
# SESSION VAR
# --------------------------
if "df_results" not in st.session_state:
    st.session_state.df_results = None
if "export_filename" not in st.session_state:
    st.session_state.export_filename = "resultats_siret.xlsx"

# --------------------------
# PAGE : ANALYSE
# --------------------------
if page == " Analyse":
    #st.markdown("<h1 style='text-align: center;'> Business Reliability Solution</h1>", unsafe_allow_html=True)
    st.markdown("<h1 style='text-align: center; color: #333333;'>Business Reliability Solution</h1>", unsafe_allow_html=True)
    st.markdown("<hr style='border: 1px solid #e0e0e0;'>", unsafe_allow_html=True)
    
    st.markdown("<p style='text-align: center;'>Analyse structurelle et fiabilité des entreprises via leurs SIRET</p>", unsafe_allow_html=True)

    uploaded_file = st.file_uploader(" Déposez votre fichier Excel (.xlsx)", type=["xlsx"])
    run_analysis = st.button(" Lancer l’analyse", use_container_width=True)

    if uploaded_file and run_analysis:
        tmp_path = "temp_upload.xlsx"
        with open(tmp_path, "wb") as f:
            f.write(uploaded_file.read())

        with st.spinner("Analyse en cours… ⏳"):
            df = analyser_fichier(tmp_path, st.session_state.export_filename)

        if df.empty:
            st.warning("Aucun résultat retourné pour les SIRET fournis.")
        else:
            st.success("✅ Analyse terminée avec succès !")
            st.session_state.df_results = df

    if st.session_state.df_results is not None:
        st.subheader(" Aperçu des données enrichies")
        st.dataframe(st.session_state.df_results.head(20), use_container_width=True)

        st.divider()

        with st.popover("ℹ️ Comment est calculé le scoring ?"):
            st.markdown(
                """
                Le **score de fiabilité** repose sur plusieurs critères :  
                -  **Statut juridique et robustesse** (SA, SAS, SARL = robuste)  
                -  **Ancienneté** (entreprises anciennes plus solides)  
                -  **Secteur d’activité** (certains NAF sont à risque : 56, 43, 70.2…)  
                -  **Localisation géographique**  

                > Ces critères peuvent être **ajustés selon les besoins métier**  
                (pondération différente, ajout de règles sectorielles, etc.)
                """
            )

# --------------------------
# PAGE : VISUALISATION
# --------------------------
elif page == " Visualisation":
    st.title(" Visualisation interactive")

    if st.session_state.df_results is None:
        st.warning("⚠️ Veuillez d’abord lancer une analyse dans l’onglet **Analyse**.")
    else:
        df = st.session_state.df_results.copy()

        st.subheader(" Filtres d’analyse")
        colf1, colf2 = st.columns(2)

        statut_filter = colf1.multiselect(
            "Filtrer par statut",
            options=df["Statut"].dropna().unique().tolist() if "Statut" in df.columns else [],
            default=[]
        )
        dep_filter = colf2.multiselect(
            "Filtrer par département",
            options=df["Adresse postale"].str[:2].dropna().unique().tolist() if "Adresse postale" in df.columns else [],
            default=[]
        )

        df_filtered = df.copy()
        if statut_filter and "Statut" in df.columns:
            df_filtered = df_filtered[df_filtered["Statut"].isin(statut_filter)]
        if dep_filter and "Adresse postale" in df.columns:
            df_filtered = df_filtered[df_filtered["Adresse postale"].str[:2].isin(dep_filter)]

        # KPI
        st.subheader(" Indicateurs clés")
        col1, col2, col3 = st.columns(3)
        col1.metric("Entreprises analysées", f"{len(df_filtered):,}".replace(",", " "))
        if "Statut" in df_filtered.columns:
            col2.metric("% Actives", f"{(df_filtered['Statut'].eq('A').mean()*100):.1f}%")
        if "Date immatriculation RNE" in df_filtered.columns:
            df_filtered["Anciennete_annees"] = (
                (pd.to_datetime("today") - pd.to_datetime(df_filtered["Date immatriculation RNE"]))
                .dt.days / 365
            )
            col3.metric("Ancienneté médiane", f"{df_filtered['Anciennete_annees'].median():.1f} ans")

        st.divider()

        # Histogramme ancienneté
        if "Anciennete_annees" in df_filtered.columns:
            fig = px.histogram(df_filtered, x="Anciennete_annees", nbins=20, title=" Répartition par ancienneté")
            st.plotly_chart(fig, use_container_width=True)

        # Top secteurs
        naf_col = "Code NAF/APE" if "Code NAF/APE" in df_filtered.columns else None
        if naf_col:
            top_naf = df_filtered[naf_col].value_counts().head(10).reset_index()
            top_naf.columns = ["Code NAF", "Nombre"]
            fig = px.bar(top_naf, x="Code NAF", y="Nombre", text_auto=True, title="🚧 Top secteurs d’activité")
            st.plotly_chart(fig, use_container_width=True)

        # Carte interactive
        if {"lat", "lon"}.issubset(df_filtered.columns):
            st.subheader("🗺️ Localisation des entreprises")
            fig = px.scatter_mapbox(
                df_filtered,
                lat="lat", lon="lon",
                hover_name="Dénomination" if "Dénomination" in df_filtered.columns else None,
                hover_data=["Statut", "Score", "Classe"],
                zoom=4,
                height=600
            )
            fig.update_layout(mapbox_style="carto-positron")
            st.plotly_chart(fig, use_container_width=True)

# --------------------------
# PAGE : EXPORT
# --------------------------
elif page == " Export":
    st.title(" Export des résultats")

    if st.session_state.df_results is None:
        st.warning("⚠️ Aucun résultat à exporter. Lancez d’abord une analyse.")
    else:
        df = st.session_state.df_results.copy()

        st.subheader("📌 Synthèse des résultats")
        st.write(f"- Nombre total d’entreprises : **{len(df):,}**")
        if "Statut" in df.columns:
            st.write(f"- Entreprises actives : **{df['Statut'].eq('A').sum()}**")
        if "Score" in df.columns:
            st.write(f"- Score moyen : **{df['Score'].mean():.2f}**")

        st.divider()

        with open(st.session_state.export_filename, "rb") as f:
            st.download_button(
                "⬇️ Télécharger le fichier Excel enrichi",
                data=f.read(),
                file_name=st.session_state.export_filename,
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            )
