import requests
import streamlit as st

BASE_URL = "http://127.0.0.1:8000"

def _headers():
    token = st.session_state.get("access_token")
    headers = {}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers

def api_login(username: str, password: str):
    response = requests.post(
        f"{BASE_URL}/auth/login",
        data={"username": username, "password": password},
        timeout=15,
    )
    response.raise_for_status()
    return response.json()

def api_get_me():
    response = requests.get(
        f"{BASE_URL}/auth/me",
        headers=_headers(),
        timeout=15,
    )
    response.raise_for_status()
    return response.json()

def api_get_telemetry():
    response = requests.get(
        f"{BASE_URL}/telemetry/",
        timeout=15,
    )
    response.raise_for_status()
    return response.json()

def api_list_incidents():
    response = requests.get(
        f"{BASE_URL}/incidents/",
        headers=_headers(),
        timeout=15,
    )
    response.raise_for_status()
    return response.json()

def api_create_incident(payload: dict):
    response = requests.post(
        f"{BASE_URL}/incidents/",
        headers=_headers(),
        json=payload,
        timeout=15,
    )
    response.raise_for_status()
    return response.json()
