"""Create local-only environment settings without overwriting an existing file."""
from pathlib import Path
from secrets import token_hex

root = Path(__file__).resolve().parent
contents = (root / ".env.example").read_text()
for key in ("POSTGRES_PASSWORD", "SECRET_KEY"):
    contents = contents.replace(f"{key}=\n", f"{key}={token_hex(32)}\n")
path = root / ".env"
if path.exists():
    print("Keeping existing .env")
else:
    path.touch(mode=0o600, exist_ok=False)
    path.write_text(contents)
    print("Demo .env created. Use a dedicated database and fictional information.")
