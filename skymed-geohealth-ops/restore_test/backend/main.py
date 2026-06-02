import hashlib
import hmac
import json
import logging
import os
import time
from logging.handlers import RotatingFileHandler

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware
from slowapi.util import get_remote_address

from backend.auth_config import FAKE_USER_DB
from backend.security import create_access_token, decode_token, verify_password

load_dotenv()

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG_DIR = os.path.join(BASE_DIR, "logs")
os.makedirs(LOG_DIR, exist_ok=True)
LOG_FILE = os.path.join(LOG_DIR, "security.log")

HMAC_SECRET = os.getenv("HMAC_SECRET", "change-me-hmac")

logger = logging.getLogger("skymed-api")
logger.setLevel(logging.INFO)
logger.handlers.clear()

formatter = logging.Formatter("%(asctime)s | %(levelname)s | %(message)s")

console_handler = logging.StreamHandler()
console_handler.setLevel(logging.INFO)
console_handler.setFormatter(formatter)

file_handler = RotatingFileHandler(
    LOG_FILE,
    maxBytes=2 * 1024 * 1024,
    backupCount=3,
    encoding="utf-8"
)
file_handler.setLevel(logging.INFO)
file_handler.setFormatter(formatter)

logger.addHandler(console_handler)
logger.addHandler(file_handler)

limiter = Limiter(key_func=get_remote_address, default_limits=["100/minute"])

app = FastAPI(title="SkyMed Nexus API")
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
app.add_middleware(SlowAPIMiddleware)

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")

FAILED_LOGINS = {}
MAX_FAILED_ATTEMPTS = 5
LOCKOUT_SECONDS = 120


@app.middleware("http")
async def audit_requests(request: Request, call_next):
    ip = get_remote_address(request)
    path = request.url.path
    method = request.method
    logger.info("REQUEST method=%s path=%s ip=%s", method, path, ip)
    response = await call_next(request)
    logger.info("RESPONSE method=%s path=%s ip=%s status=%s", method, path, ip, response.status_code)
    return response


def authenticate_user(username: str, password: str):
    user = FAKE_USER_DB.get(username)
    if not user:
        return None
    if not verify_password(password, user["hashed_password"]):
        return None
    return user


def get_current_user(token: str = Depends(oauth2_scheme)):
    payload = decode_token(token)
    if not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token invalido ou expirado",
        )

    username = payload.get("sub")
    if not username or username not in FAKE_USER_DB:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Usuario invalido",
        )

    return FAKE_USER_DB[username]


def is_ip_locked(ip: str):
    entry = FAILED_LOGINS.get(ip)
    if not entry:
        return False, 0

    locked_until = entry.get("locked_until", 0)
    now = time.time()

    if locked_until > now:
        remaining = int(locked_until - now)
        return True, remaining

    if locked_until and locked_until <= now:
        FAILED_LOGINS.pop(ip, None)

    return False, 0


def register_failed_login(ip: str):
    now = time.time()
    entry = FAILED_LOGINS.get(ip, {"count": 0, "locked_until": 0})
    entry["count"] += 1

    if entry["count"] >= MAX_FAILED_ATTEMPTS:
        entry["locked_until"] = now + LOCKOUT_SECONDS
        logger.warning("LOCKOUT_TRIGGERED ip=%s failed_attempts=%s", ip, entry["count"])

    FAILED_LOGINS[ip] = entry


def reset_failed_login(ip: str):
    FAILED_LOGINS.pop(ip, None)


def compute_hmac_signature(raw_body: bytes) -> str:
    digest = hmac.new(
        HMAC_SECRET.encode("utf-8"),
        raw_body,
        hashlib.sha256
    ).hexdigest()
    return digest


@app.get("/")
@limiter.exempt
async def root():
    logger.info("Health check root")
    return {"status": "ok", "service": "SkyMed Nexus API"}


@app.post("/auth/login")
@limiter.limit("5/minute")
async def login(request: Request, form_data: OAuth2PasswordRequestForm = Depends()):
    ip = get_remote_address(request)

    locked, remaining = is_ip_locked(ip)
    if locked:
        logger.warning("LOGIN_BLOCKED ip=%s remaining_seconds=%s", ip, remaining)
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"IP temporariamente bloqueado. Tente novamente em {remaining} segundos.",
        )

    user = authenticate_user(form_data.username, form_data.password)

    if not user:
        register_failed_login(ip)
        logger.warning(
            "LOGIN_FAIL username=%s ip=%s",
            form_data.username,
            ip
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Usuario ou senha invalidos",
        )

    reset_failed_login(ip)
    token = create_access_token({"sub": user["username"]})
    logger.info(
        "LOGIN_SUCCESS username=%s ip=%s",
        user["username"],
        ip
    )

    return {
        "access_token": token,
        "token_type": "bearer"
    }


@app.get("/auth/me")
@limiter.limit("30/minute")
async def me(request: Request, current_user: dict = Depends(get_current_user)):
    logger.info(
        "AUTH_ME username=%s ip=%s",
        current_user["username"],
        get_remote_address(request)
    )
    return {
        "username": current_user["username"],
        "disabled": current_user["disabled"]
    }


@app.get("/telemetry/")
@limiter.limit("60/minute")
async def get_telemetry(request: Request, current_user: dict = Depends(get_current_user)):
    logger.info(
        "READ_TELEMETRY username=%s ip=%s",
        current_user["username"],
        get_remote_address(request)
    )
    return [
        {
            "id": "DRN-001",
            "name": "Drone Alta Altitude 001",
            "lat": -14.23,
            "lon": -51.92,
            "battery_pct": 82,
            "altitude_m": 9200,
            "latency_ms": 31,
            "status": "stable"
        }
    ]


@app.get("/incidents/")
@limiter.limit("60/minute")
async def get_incidents(request: Request, current_user: dict = Depends(get_current_user)):
    logger.info(
        "READ_INCIDENTS username=%s ip=%s",
        current_user["username"],
        get_remote_address(request)
    )
    return []


@app.post("/incidents/")
@limiter.limit("20/minute")
async def create_incident(request: Request, payload: dict, current_user: dict = Depends(get_current_user)):
    logger.info(
        "CREATE_INCIDENT username=%s ip=%s payload=%s",
        current_user["username"],
        get_remote_address(request),
        payload
    )
    return {
        "message": "Incidente registrado com sucesso",
        "payload": payload
    }


@app.post("/incidents/secure")
@limiter.limit("20/minute")
async def create_secure_incident(request: Request, current_user: dict = Depends(get_current_user)):
    raw_body = await request.body()
    received_signature = request.headers.get("X-Signature")

    if not received_signature:
        logger.warning(
            "HMAC_MISSING username=%s ip=%s",
            current_user["username"],
            get_remote_address(request)
        )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Assinatura HMAC ausente",
        )

    expected_signature = compute_hmac_signature(raw_body)

    if not hmac.compare_digest(received_signature, expected_signature):
        logger.warning(
            "HMAC_INVALID username=%s ip=%s",
            current_user["username"],
            get_remote_address(request)
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Falha na verificacao de integridade",
        )

    payload = json.loads(raw_body.decode("utf-8"))
    logger.info(
        "HMAC_VALID username=%s ip=%s payload=%s",
        current_user["username"],
        get_remote_address(request),
        payload
    )

    return {
        "message": "Incidente seguro recebido com integridade validada",
        "payload": payload
    }
