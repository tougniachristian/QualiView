import pandas as pd
import psycopg2
from geopy.geocoders import Nominatim
import time


def ajouter_coordonnees(df):
    if "Adresse postale" not in df.columns:
        return df  # pas d’adresse dispo → rien à faire

    geolocator = Nominatim(user_agent="business_reliability")
    latitudes, longitudes = [], []

    for adresse in df["Adresse postale"].fillna(""):
        if not adresse.strip():
            latitudes.append(None)
            longitudes.append(None)
            continue

        try:
            location = geolocator.geocode(adresse)
            if location:
                latitudes.append(location.latitude)
                longitudes.append(location.longitude)
            else:
                latitudes.append(None)
                longitudes.append(None)
        except Exception:
            latitudes.append(None)
            longitudes.append(None)

        time.sleep(1)  # éviter surcharge API

    df["lat"] = latitudes
    df["lon"] = longitudes
    return df


def analyser_fichier(fichier_excel: str, output_excel: str = "resultats_siret.xlsx"):
    # Charger le fichier Excel
    df = pd.read_excel(fichier_excel, engine="openpyxl")

    # Identifier la colonne SIRET
    siret_col = None
    for col in df.columns:
        if "siret" in col.lower():
            siret_col = col
            break

    if not siret_col:
        raise ValueError("Aucune colonne contenant 'SIRET' trouvée dans le fichier Excel")

    sirets = df[siret_col].dropna().astype(str).unique().tolist()

    # Connexion PostgreSQL
    conn = psycopg2.connect(
        host="localhost",
        port="5432",
        dbname="mydatabase",
        user="myuser",
        password="mysecretpassword"
    )
    cur = conn.cursor()

    # Requête SQL
    query = """
    SELECT 
        e.datecreationetablissement AS "Date inscription Insee",
        u.dateCreationUniteLegale AS "Date immatriculation RNE",
        u.denominationUniteLegale AS "Dénomination",
        e.siren AS "SIREN",
        e.siret AS "SIRET du siège social",
        NULL AS "N° TVA Intracommunautaire (non publié)",
        NULL AS "N° EORI (non publié)",
        u.activitePrincipaleUniteLegale AS "Code NAF/APE",
        u.nomenclatureActivitePrincipaleUniteLegale AS "Nomenclature NAF",
        CONCAT_WS(' ',
            e.numerovoieetablissement,
            e.typevoieetablissement,
            e.libellevoieetablissement,
            e.codepostaletablissement,
            e.libellecommuneetablissement
        ) AS "Adresse postale",
        u.categorieJuridiqueUniteLegale AS "Forme juridique",
        u.trancheEffectifsUniteLegale AS "Effectif salarié",
        u.categorieEntreprise AS "Taille de la structure",
        e.datecreationetablissement AS "Date de création",
        e.etatAdministratifEtablissement AS "Statut"
    FROM public.etablissements_clean e
    JOIN public.unites_legales u ON e.siren = u.siren
    WHERE e.siret = %s;
    """

    results = []
    for s in sirets:
        cur.execute(query, (s,))
        row = cur.fetchall()
        if row:
            results.extend(row)

    cols = [desc[0] for desc in cur.description]
    result_df = pd.DataFrame(results, columns=cols)

    # Fonction scoring
    def compute_score(row):
        score = 0
        if row["Statut"] == "A":  # actif
            score += 2
        if row["Date immatriculation RNE"] and (pd.to_datetime("today") - pd.to_datetime(row["Date immatriculation RNE"])).days > 5*365:
            score += 1
        if row["Effectif salarié"] and str(row["Effectif salarié"]).isdigit() and int(row["Effectif salarié"]) > 10:
            score += 1
        if row["Forme juridique"] in ["5498", "5710", "5720"]:  # SA, SAS, SARL
            score += 1
        if str(row["Code NAF/APE"]).startswith(("56", "43", "70.2")):  # secteurs sensibles
            score -= 2
        if str(row["Adresse postale"]).startswith("97"):  # DOM
            score -= 1
        return score

    def classify(score):
        if score <= 0:
            return "🔴 À surveiller"
        elif score <= 3:
            return "🟡 Fiabilité moyenne"
        else:
            return "🟢 Fiabilité élevée"

    result_df["Score"] = result_df.apply(compute_score, axis=1)
    result_df["Classe"] = result_df["Score"].apply(classify)

    # 🔹 Ajout coordonnées géographiques
    result_df = ajouter_coordonnees(result_df)

    # Sauvegarde Excel
    result_df.to_excel(output_excel, index=False)

    cur.close()
    conn.close()

    return result_df
