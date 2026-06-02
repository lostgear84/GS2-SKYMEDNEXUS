import random
from datetime import datetime

import folium
import pandas as pd
import requests
import streamlit as st
from folium.plugins import MarkerCluster, FastMarkerCluster
from streamlit_folium import st_folium

BRAZIL_CENTER = [-14.2350, -51.9253]
ALL_UFS = ["SP", "RJ", "MG", "PE", "BA", "PR", "SC", "RS", "GO", "DF", "AM", "PA", "CE", "ES", "MT", "MS", "RN", "PB", "AL", "SE", "PI", "MA", "RO", "RR", "AP", "TO"]
PAGES = ["Mapa", "Drones", "Resumo"]

API_BASE_URL = "http://127.0.0.1:8000"

st.set_page_config(
    page_title="SkyMed Nexus | GeoHealth Ops",
    page_icon="🛰️",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.title("SkyMed Nexus | GeoHealth Ops")
st.caption("CNES real com filtros por UF + drones + áreas de conectividade")

if "initialized" not in st.session_state:
    st.session_state.initialized = True
    st.session_state.page = "Mapa"
    st.session_state.drones = []
    st.session_state.last_added = None
    st.session_state.show_drones = True
    st.session_state.show_health = True
    st.session_state.show_anatel = True
    st.session_state.health_types = ["UBS", "UPA", "Hospital", "Pronto Socorro"]
    st.session_state.health_states = ["SP"]
    st.session_state.refresh_token = 0
    st.session_state.use_fast_cluster = True
    st.session_state.max_health_points = 5000
    st.session_state.cnes_date = 202303
    st.session_state.access_token = None
    st.session_state.api_user = None
    st.session_state.api_me = None
    st.session_state.api_telemetry = []
    st.session_state.api_incidents = []
    st.session_state.api_status = "desconectado"

try:
    from geobr import read_health_facilities
    HAS_GEOBR = True
except Exception:
    HAS_GEOBR = False


def api_headers():
    headers = {}
    if st.session_state.get("access_token"):
        headers["Authorization"] = f"Bearer {st.session_state.access_token}"
    return headers


def api_login(username, password):
    response = requests.post(
        f"{API_BASE_URL}/auth/login",
        data={"username": username, "password": password},
        timeout=15,
    )
    response.raise_for_status()
    return response.json()


def api_get_me():
    response = requests.get(
        f"{API_BASE_URL}/auth/me",
        headers=api_headers(),
        timeout=15,
    )
    response.raise_for_status()
    return response.json()


def api_get_telemetry():
    response = requests.get(
        f"{API_BASE_URL}/telemetry/",
        headers=api_headers(),
        timeout=15,
    )
    response.raise_for_status()
    return response.json()


def api_list_incidents():
    response = requests.get(
        f"{API_BASE_URL}/incidents/",
        headers=api_headers(),
        timeout=15,
    )
    response.raise_for_status()
    return response.json()


def api_create_incident(payload):
    response = requests.post(
        f"{API_BASE_URL}/incidents/",
        headers=api_headers(),
        json=payload,
        timeout=15,
    )
    response.raise_for_status()
    return response.json()


@st.cache_data(ttl=7200, max_entries=20)
def load_health_geobr(date=202303):
    if not HAS_GEOBR:
        return pd.DataFrame(columns=["name", "lat", "lon", "type", "state"])
    h = read_health_facilities(date=date)
    if h is None or len(h) == 0:
        return pd.DataFrame(columns=["name", "lat", "lon", "type", "state"])

    df = h.copy()
    df.columns = [c.lower().strip() for c in df.columns]
    if "geometry" not in df.columns:
        return pd.DataFrame(columns=["name", "lat", "lon", "type", "state"])

    df["lon"] = df.geometry.x
    df["lat"] = df.geometry.y
    df["name"] = df["no_fantasia"] if "no_fantasia" in df.columns else "Estabelecimento CNES"
    df["state"] = df["abbrev_state"] if "abbrev_state" in df.columns else ""

    def classify_unidade(row):
        tp = str(row.get("tp_unidade", "")).upper()
        fantasia = str(row.get("name", "")).upper()
        if "UPA" in tp or "UPA" in fantasia:
            return "UPA"
        if "HOSP" in tp or "HOSP" in fantasia:
            return "Hospital"
        if "PRONTO SOCORRO" in tp or "PS" == tp or "PS" in fantasia:
            return "Pronto Socorro"
        return "UBS"

    df["type"] = df.apply(classify_unidade, axis=1)
    return df.dropna(subset=["lat", "lon"])[["name", "lat", "lon", "type", "state"]].drop_duplicates()


@st.cache_data(ttl=3600, max_entries=50)
def get_mock_drones():
    random.seed(42)
    return [
        {
            "id": f"DRN-{i:03d}",
            "name": f"Drone Alta Altitude {i:03d}",
            "lat": BRAZIL_CENTER[0] + random.uniform(-0.65, 0.65),
            "lon": BRAZIL_CENTER[1] + random.uniform(-0.9, 0.9),
            "coverage_radius_m": random.randint(22000, 58000),
            "temperature_c": round(random.uniform(-8, 29), 1),
            "humidity_pct": round(random.uniform(12, 88), 1),
            "pressure_hpa": round(random.uniform(420, 1013), 1),
            "altitude_m": random.randint(6800, 14800),
            "battery_pct": random.randint(22, 97),
            "signal_dbm": random.randint(-92, -44),
            "latency_ms": random.randint(14, 195),
            "status": random.choice(["stable", "stable", "warning"]),
        }
        for i in range(8)
    ]


@st.cache_data(ttl=3600, max_entries=20)
def get_low_connectivity_areas():
    return [
        {"name": "Baixa Conectividade - Amazônia", "lat": -3.5, "lon": -60.5, "radius": 450000, "level": "muito baixa"},
        {"name": "Baixa Conectividade - Pará Interior", "lat": -5.8, "lon": -52.5, "radius": 380000, "level": "baixa"},
        {"name": "Baixa Conectividade - Sertão Nordestino", "lat": -8.5, "lon": -40.5, "radius": 320000, "level": "baixa"},
        {"name": "Área Rural - Mato Grosso", "lat": -13.5, "lon": -56.0, "radius": 400000, "level": "média"},
        {"name": "Interior SP/PR", "lat": -23.0, "lon": -51.0, "radius": 250000, "level": "baixa"},
    ]


def drone_color(status):
    return {"stable": "blue", "warning": "orange", "alert": "red"}.get(status, "blue")


def health_color(t):
    return {"UBS": "green", "UPA": "orange", "Hospital": "red", "Pronto Socorro": "darkred"}.get(t, "green")


def get_low_conn_color(level):
    return {"muito baixa": "darkred", "baixa": "red", "média": "orange"}.get(level, "orange")


with st.sidebar:
    st.header("Navegação")
    st.session_state.page = st.radio("Seção", PAGES, index=PAGES.index(st.session_state.page))

    st.divider()
    st.header("API FastAPI")

    if not st.session_state.access_token:
        with st.form("api_login_form"):
            api_username = st.text_input("Usuário API", value="admin")
            api_password = st.text_input("Senha API", type="password")
            api_login_submit = st.form_submit_button("Entrar na API")

        if api_login_submit:
            try:
                token_data = api_login(api_username, api_password)
                st.session_state.access_token = token_data.get("access_token")
                st.session_state.api_status = "autenticado"
                try:
                    st.session_state.api_me = api_get_me()
                    st.session_state.api_user = st.session_state.api_me.get("username") or st.session_state.api_me.get("email")
                except Exception:
                    st.session_state.api_me = None
                    st.session_state.api_user = api_username
                st.rerun()
            except Exception as e:
                st.session_state.api_status = "erro"
                st.error(f"Erro ao autenticar na API: {e}")
    else:
        st.success(f"API conectada: {st.session_state.api_user or 'usuário autenticado'}")

        col_api_1, col_api_2 = st.columns(2)
        with col_api_1:
            if st.button("Perfil API", use_container_width=True):
                try:
                    st.session_state.api_me = api_get_me()
                except Exception as e:
                    st.error(f"Erro ao buscar perfil: {e}")
        with col_api_2:
            if st.button("Logout API", use_container_width=True):
                st.session_state.access_token = None
                st.session_state.api_user = None
                st.session_state.api_me = None
                st.session_state.api_status = "desconectado"
                st.session_state.api_telemetry = []
                st.session_state.api_incidents = []
                st.rerun()

        if st.button("Atualizar telemetria API", use_container_width=True):
            try:
                st.session_state.api_telemetry = api_get_telemetry()
            except Exception as e:
                st.error(f"Erro ao buscar telemetria: {e}")

        if st.button("Atualizar incidentes API", use_container_width=True):
            try:
                st.session_state.api_incidents = api_list_incidents()
            except Exception as e:
                st.error(f"Erro ao buscar incidentes: {e}")

    st.divider()
    st.header("Camadas")
    st.session_state.show_drones = st.checkbox("Drones / sensores", value=st.session_state.show_drones)
    st.session_state.show_health = st.checkbox("🏥 Unidades de Saúde", value=st.session_state.show_health)
    st.session_state.show_anatel = st.checkbox("📡 Áreas de Baixa Conectividade", value=st.session_state.show_anatel)

    st.divider()
    st.header("Filtros CNES")
    with st.form("cnes_filters"):
        st.session_state.health_states = st.multiselect("UF", ALL_UFS, default=st.session_state.health_states)
        st.session_state.health_types = st.multiselect(
            "Tipo de Unidade",
            ["UBS", "UPA", "Hospital", "Pronto Socorro"],
            default=st.session_state.health_types,
        )
        st.session_state.cnes_date = st.number_input("Competência CNES (YYYYMM)", value=st.session_state.cnes_date, step=1)
        st.session_state.max_health_points = st.slider("Máx. pontos no mapa", 500, 10000, st.session_state.max_health_points, step=500)
        st.session_state.use_fast_cluster = st.checkbox("Usar FastMarkerCluster", value=st.session_state.use_fast_cluster)
        submitted = st.form_submit_button("Aplicar filtros")

    st.divider()
    st.header("Controles")
    if st.button("🔄 Atualizar Dados", use_container_width=True):
        load_health_geobr.clear()
        st.session_state.refresh_token += 1
        st.rerun()

    if st.button("🗑️ Limpar Drones", use_container_width=True):
        st.session_state.drones = []
        st.rerun()

    st.divider()
    st.header("Adicionar Drone")
    with st.form("add_drone_form"):
        drone_name = st.text_input("Nome", value=f"DRN-{len(st.session_state.drones)+1:03d}")
        col_a, col_b = st.columns(2)
        with col_a:
            lat = st.number_input("Latitude", value=-14.2350, format="%.6f")
            lon = st.number_input("Longitude", value=-51.9253, format="%.6f")
            coverage_km = st.slider("Cobertura (km)", 5, 80, 25)
            altitude_m = st.slider("Altitude (m)", 1000, 15000, 8500, step=100)
        with col_b:
            temperature_c = st.number_input("Temperatura (°C)", value=-8.0, format="%.1f")
            humidity_pct = st.number_input("Umidade (%)", value=42.0, format="%.1f")
            pressure_hpa = st.number_input("Pressão (hPa)", value=720.0, format="%.1f")
            battery_pct = st.slider("Bateria (%)", 5, 100, 78)
        add_submitted = st.form_submit_button("Adicionar ao mapa")

    if add_submitted:
        st.session_state.drones.append({
            "id": drone_name,
            "name": drone_name,
            "lat": float(lat),
            "lon": float(lon),
            "coverage_radius_m": int(coverage_km * 1000),
            "temperature_c": float(temperature_c),
            "humidity_pct": float(humidity_pct),
            "pressure_hpa": float(pressure_hpa),
            "altitude_m": int(altitude_m),
            "battery_pct": int(battery_pct),
            "signal_dbm": random.randint(-92, -48),
            "latency_ms": random.randint(18, 180),
            "status": "stable" if battery_pct > 25 else "warning",
            "created_at": datetime.utcnow().isoformat(),
        })
        st.rerun()

if not st.session_state.get("access_token"):
    st.stop()

health_df = load_health_geobr(date=st.session_state.cnes_date)
if not health_df.empty:
    filtered_health = health_df.copy()
    if st.session_state.health_states:
        filtered_health = filtered_health[filtered_health["state"].isin(st.session_state.health_states)].copy()
    if st.session_state.health_types:
        filtered_health = filtered_health[filtered_health["type"].isin(st.session_state.health_types)].copy()
    if len(filtered_health) > st.session_state.max_health_points:
        filtered_health = filtered_health.sample(st.session_state.max_health_points, random_state=42).copy()
else:
    filtered_health = pd.DataFrame(columns=["name", "lat", "lon", "type", "state"])

mock_drones = get_mock_drones()
all_drones = mock_drones + st.session_state.drones
df_drones = pd.DataFrame(all_drones)
low_conn_areas = get_low_connectivity_areas()

c1, c2, c3, c4 = st.columns(4)
c1.metric("Drones ativos", len(df_drones))
c2.metric("Cobertura total", f"{int(df_drones['coverage_radius_m'].sum()/1000)} km²" if not df_drones.empty else "0 km²")
c3.metric("Unidades de saúde", len(filtered_health))
c4.metric("Áreas de baixa conectividade", len(low_conn_areas))

if st.session_state.page == "Mapa":
    m = folium.Map(location=BRAZIL_CENTER, zoom_start=4.4, tiles="cartodbpositron")

    if st.session_state.show_anatel:
        fg_low = folium.FeatureGroup(name="📡 Áreas de Baixa Conectividade", show=True)
        for area in low_conn_areas:
            folium.Circle(
                location=[area["lat"], area["lon"]],
                radius=area["radius"],
                color=get_low_conn_color(area["level"]),
                fill=True,
                fill_color=get_low_conn_color(area["level"]),
                fill_opacity=0.28,
                weight=2,
                popup=f"<b>{area['name']}</b><br>Nível: {area['level'].upper()}",
            ).add_to(fg_low)
        fg_low.add_to(m)

    if st.session_state.show_health and not filtered_health.empty:
        fg_health = folium.FeatureGroup(name="🏥 Unidades de Saúde", show=True)
        if st.session_state.use_fast_cluster:
            popup_rows = []
            for _, r in filtered_health.iterrows():
                popup_html = f"<b>{r['name']}</b><br>Tipo: {r['type']}<br>UF: {r['state']}"
                popup_rows.append([float(r["lat"]), float(r["lon"]), popup_html])

            FastMarkerCluster(
                data=popup_rows,
                callback="""
                function (row) {
                    var marker = L.marker(new L.LatLng(row[0], row[1]));
                    marker.bindPopup(row[2]);
                    return marker;
                }
                """,
            ).add_to(fg_health)
        else:
            cluster_h = MarkerCluster().add_to(fg_health)
            for _, r in filtered_health.iterrows():
                folium.Marker(
                    location=[float(r["lat"]), float(r["lon"])],
                    popup=f"<b>{r['name']}</b><br>Tipo: {r['type']}<br>UF: {r['state']}",
                    icon=folium.Icon(color=health_color(r["type"]), icon="plus-sign", prefix="glyphicon"),
                ).add_to(cluster_h)
        fg_health.add_to(m)

    if st.session_state.show_drones and not df_drones.empty:
        fg_drones = folium.FeatureGroup(name="Drones / Sensores", show=True)
        cluster = MarkerCluster().add_to(fg_drones)
        for _, r in df_drones.iterrows():
            folium.Circle(
                location=[r["lat"], r["lon"]],
                radius=float(r["coverage_radius_m"]),
                color=drone_color(r.get("status", "stable")),
                fill=True,
                fill_color=drone_color(r.get("status", "stable")),
                fill_opacity=0.15,
                weight=2,
            ).add_to(fg_drones)
            folium.Marker(
                location=[r["lat"], r["lon"]],
                popup=folium.Popup(f"<b>{r.get('name')}</b><br>Status: {r.get('status')}", max_width=300),
                icon=folium.Icon(color=drone_color(r.get("status", "stable")), icon="plane", prefix="fa"),
            ).add_to(cluster)
        fg_drones.add_to(m)

    folium.LayerControl(collapsed=False).add_to(m)
    st_folium(m, width=1350, height=780, key=f"main_map_{st.session_state.refresh_token}")
    st.info(f"Unidades de saúde mostradas: **{len(filtered_health)}**")

elif st.session_state.page == "Drones":
    st.subheader("Frota de Drones")
    st.dataframe(df_drones, use_container_width=True)

elif st.session_state.page == "Resumo":
    st.subheader("Resumo Operacional")
    st.json({
        "drones_ativos": len(df_drones),
        "unidades_saude": len(filtered_health),
        "pontos_conectividade": len(low_conn_areas),
        "cnes_date": st.session_state.cnes_date,
        "ufs": st.session_state.health_states,
        "api_status": st.session_state.api_status,
        "api_user": st.session_state.api_user,
        "telemetry_items": len(st.session_state.api_telemetry) if isinstance(st.session_state.api_telemetry, list) else 0,
        "incident_items": len(st.session_state.api_incidents) if isinstance(st.session_state.api_incidents, list) else 0,
    })

    if st.session_state.api_me:
        st.markdown("### Usuário da API")
        st.json(st.session_state.api_me)

    if st.session_state.api_telemetry:
        st.markdown("### Telemetria da API")
        if isinstance(st.session_state.api_telemetry, list):
            st.dataframe(pd.DataFrame(st.session_state.api_telemetry), use_container_width=True)
        else:
            st.json(st.session_state.api_telemetry)

    if st.session_state.api_incidents:
        st.markdown("### Incidentes da API")
        if isinstance(st.session_state.api_incidents, list):
            st.dataframe(pd.DataFrame(st.session_state.api_incidents), use_container_width=True)
        else:
            st.json(st.session_state.api_incidents)

    if st.session_state.access_token:
        with st.expander("Criar incidente na FastAPI"):
            with st.form("create_incident_api_form"):
                incident_title = st.text_input("Título", value="Falha de conectividade")
                incident_description = st.text_area("Descrição", value="Perda de sinal detectada pelo sistema")
                incident_lat = st.number_input("Latitude", value=-23.5505, format="%.6f")
                incident_lon = st.number_input("Longitude", value=-46.6333, format="%.6f")
                incident_severity = st.selectbox("Severidade", ["low", "medium", "high", "critical"])
                incident_submit = st.form_submit_button("Enviar incidente")

            if incident_submit:
                try:
                    created = api_create_incident({
                        "title": incident_title,
                        "description": incident_description,
                        "latitude": incident_lat,
                        "longitude": incident_lon,
                        "severity": incident_severity,
                    })
                    st.success(f"Incidente criado com sucesso: {created}")
                    try:
                        st.session_state.api_incidents = api_list_incidents()
                    except Exception:
                        pass
                except Exception as e:
                    st.error(f"Erro ao criar incidente: {e}")

st.caption("SkyMed Nexus - Trabalho Escolar")

if not st.session_state.get("access_token"):
    st.warning("Faça login na API no menu lateral para liberar o dashboard protegido.")