import hashlib
import hmac
import json
import os

import requests
from dotenv import load_dotenv

load_dotenv()

API_BASE_URL = os.getenv("API_BASE_URL", "http://127.0.0.1:8000")
HMAC_SECRET = os.getenv("HMAC_SECRET", "change-me-hmac")
USERNAME = os.getenv("DEMO_USERNAME", "admin")
PASSWORD = os.getenv("DEMO_PASSWORD", "123456")

login = requests.post(
    f"{API_BASE_URL}/auth/login",
    data={"username": USERNAME, "password": PASSWORD},
    timeout=15
)
login.raise_for_status()
token = login.json()["access_token"]

payload = {
    "titulo": "Tentativa de acesso indevido",
    "severidade": "alta",
    "origem": "torre-remota-01"
}

raw_body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
signature = hmac.new(
    HMAC_SECRET.encode("utf-8"),
    raw_body,
    hashlib.sha256
).hexdigest()

response = requests.post(
    f"{API_BASE_URL}/incidents/secure",
    data=raw_body,
    headers={
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "X-Signature": signature
    },
    timeout=15
)

print("STATUS:", response.status_code)
print("BODY:", response.text)
