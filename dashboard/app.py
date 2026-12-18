
import os
import requests
import pandas as pd
import streamlit as st
import altair as alt


API_URL = os.getenv("API_URL", "http://localhost:8080")

st.set_page_config(
    page_title="Maritime Traffic Analytics",
    layout="wide",
    initial_sidebar_state="collapsed"
)


def get_data(endpoint, params=None):
    response = requests.get(
        API_URL + endpoint,
        params=params,
        timeout=30
    )
    response.raise_for_status()
    return response.json()


def format_number(value, decimals=0):
    return f"{value:,.{decimals}f}".replace(
        ",", " "
    ).replace(".", ",")


# Dates disponibles
try:
    datasets = get_data("/api/datasets")
except (requests.RequestException, ValueError):
    st.error("Impossible de se connecter à l'API.")
    st.stop()

if not datasets:
    st.warning("Aucune donnée disponible.")
    st.stop()

dates = sorted(item["dataset_date"] for item in datasets)


# Filtres
filter1, filter2, space = st.columns([1, 1, 3])

start_date = filter1.selectbox(
    "Date de début",
    dates
)

end_dates = [day for day in dates if day >= start_date]

end_date = filter2.selectbox(
    "Date de fin",
    end_dates,
    index=len(end_dates) - 1
)

params = {
    "start_date": start_date,
    "end_date": end_date
}


# Titre
st.title("Maritime Traffic Analytics")
st.caption("Analyse des données AIS - 2025")


# Récupération des statistiques
try:
    summary = get_data("/api/stats/summary", params)
    quality = get_data("/api/stats/quality", params)
    top = get_data("/api/stats/top-distance", params)

except (requests.RequestException, ValueError):
    st.error("Impossible de récupérer les statistiques.")
    st.stop()


# Indicateurs principaux
st.subheader("Vue générale")

col1, col2, col3, col4 = st.columns(4)

col1.metric(
    "Positions AIS",
    format_number(summary["total_points"])
)

col2.metric(
    "Navires uniques",
    format_number(summary["total_vessels"])
)

col3.metric(
    "Distance parcourue (NM)",
    format_number(summary["total_distance_nm"], 2)
)

col4.metric(
    "Qualité des données",
    f"{format_number(summary['valid_percentage'], 2)} %"
)

st.caption(
    f"Journées disponibles : {summary['loaded_days']} "
    f"/ {summary['requested_days']}"
)

st.divider()


# Activités maritimes
st.subheader("Activités maritimes")

activities = pd.DataFrame({
    "Activité": [
        "À quai",
        "En mouvement",
        "Au mouillage",
        "Inconnue"
    ],
    "Heures": [
        summary["moored_hours"],
        summary["moving_hours"],
        summary["anchored_hours"],
        summary["unknown_hours"]
    ]
})

chart = alt.Chart(activities).mark_bar(
    cornerRadiusEnd=5
).encode(
    x=alt.X(
        "Heures:Q",
        title="Durée en heures"
    ),
    y=alt.Y(
        "Activité:N",
        sort=[
            "À quai",
            "En mouvement",
            "Au mouillage",
            "Inconnue"
        ],
        title=None
    ),
    color=alt.Color(
        "Activité:N",
        scale=alt.Scale(
            domain=[
                "À quai",
                "En mouvement",
                "Au mouillage",
                "Inconnue"
            ],
            range=[
                "#38BDF8",
                "#34D399",
                "#FBBF24",
                "#64748B"
            ]
        ),
        legend=None
    ),
    tooltip=[
        "Activité",
        alt.Tooltip("Heures:Q", format=",.2f")
    ]
).properties(height=250)

st.altair_chart(chart, width="stretch")

st.divider()


# Top 5 des navires
st.subheader("Top 5 des navires par distance")

top_df = pd.DataFrame(top)

if not top_df.empty:
    top_df = top_df.rename(columns={
        "mmsi": "MMSI",
        "vessel_name": "Navire",
        "point_count": "Positions",
        "distance_nm": "Distance (NM)",
        "distance_km": "Distance (km)"
    })

    st.dataframe(
        top_df,
        hide_index=True,
        width="stretch"
    )

else:
    st.info("Aucun navire disponible.")


# Carte des positions maritimes
st.subheader("Positions GPS des navires")

if top:
    vessels = {
        f"{v['vessel_name'] or 'Navire inconnu'} - {v['mmsi']}":
        v["mmsi"]
        for v in top
    }

    selected_vessel = st.selectbox(
        "Sélectionner un navire",
        list(vessels.keys())
    )

    mmsi = vessels[selected_vessel]

    try:
        positions = []

        # Récupération par lots de 1 000 positions
        for offset in range(0, 5000, 1000):
            batch = get_data(
                f"/api/vessels/{mmsi}/positions",
                {
                    **params,
                    "limit": 1000,
                    "offset": offset
                }
            )

            positions.extend(batch)

            if len(batch) < 1000:
                break

        positions_df = pd.DataFrame(positions)

        if not positions_df.empty:

            st.map(
                positions_df,
                latitude="latitude",
                longitude="longitude",
                color="#38BDF8",
                height=450
            )

            total_positions = next(
                v["point_count"]
                for v in top
                if v["mmsi"] == mmsi
            )

            st.caption(
                f"Positions affichées : "
                f"{format_number(len(positions_df))} / "
                f"{format_number(total_positions)}"
            )

            if len(positions_df) < total_positions:
                st.warning(
                    "L'affichage est limité à 5 000 positions."
                )

            st.caption(
                "La carte représente les positions AIS enregistrées. "
                "Certaines interruptions peuvent être liées "
                "à l'absence de données."
            )

        else:
            st.info("Aucune position GPS disponible.")

    except (requests.RequestException, ValueError):
        st.warning(
            "Impossible de récupérer les positions GPS."
        )

st.divider()


# Qualité des données
st.subheader("Qualité des données")

q1, q2, q3 = st.columns(3)

q1.metric(
    "Lignes brutes",
    format_number(quality["total_rows"])
)

q2.metric(
    "Doublons supprimés",
    format_number(quality["duplicate_key_rows"])
)

q3.metric(
    "Lignes invalides",
    format_number(quality["invalid_core_rows"])
)

st.divider()

st.caption(
    "Maritime Traffic Analytics | "
    "Source des données : MarineCadastre - NOAA"
)
