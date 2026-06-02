import os
from dotenv import load_dotenv
from .security import get_password_hash

load_dotenv()

DEMO_USERNAME = os.getenv("DEMO_USERNAME", "admin")
DEMO_PASSWORD = os.getenv("DEMO_PASSWORD", "123456")

FAKE_USER_DB = {
    DEMO_USERNAME: {
        "username": DEMO_USERNAME,
        "hashed_password": get_password_hash(DEMO_PASSWORD),
        "disabled": False,
    }
}
