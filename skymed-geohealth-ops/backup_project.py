from pathlib import Path
from datetime import datetime
import zipfile

BASE_DIR = Path(__file__).resolve().parent
BACKUP_DIR = BASE_DIR / "backups"
BACKUP_DIR.mkdir(parents=True, exist_ok=True)

INCLUDE_PATHS = [
    BASE_DIR / "backend",
    BASE_DIR / "logs",
    BASE_DIR / "app.py",
    BASE_DIR / ".env",
    BASE_DIR / ".gitignore",
    BASE_DIR / "test_secure_incident.py",
]

EXCLUDE_PARTS = {".venv", "__pycache__", "backups"}
MAX_BACKUPS = 5


def should_skip(path: Path) -> bool:
    return any(part in EXCLUDE_PARTS for part in path.parts)


timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
zip_name = BACKUP_DIR / f"skymed_backup_{timestamp}.zip"

with zipfile.ZipFile(zip_name, "w", compression=zipfile.ZIP_DEFLATED) as zf:
    for item in INCLUDE_PATHS:
        if not item.exists():
            continue

        if item.is_file():
            zf.write(item, arcname=item.relative_to(BASE_DIR))
        else:
            for sub in item.rglob("*"):
                if sub.is_file() and not should_skip(sub):
                    zf.write(sub, arcname=sub.relative_to(BASE_DIR))

backups = sorted(BACKUP_DIR.glob("skymed_backup_*.zip"), key=lambda p: p.stat().st_mtime, reverse=True)
for old_file in backups[MAX_BACKUPS:]:
    old_file.unlink()

print(f"Backup criado com sucesso: {zip_name}")
