"""Create staging-only credentials, never overwrite an existing environment."""
import argparse
import os
from pathlib import Path
import re
import secrets

parser = argparse.ArgumentParser()
parser.add_argument("--host", default="staging.carnetnumerique.com")
parser.add_argument("--port", type=int, default=8001)
parser.add_argument("--local-http", action="store_true", help="For disposable loopback CI only")
args = parser.parse_args()
if not re.fullmatch(r"[a-zA-Z0-9.-]+", args.host) or args.host in ("carnetnumerique.com","www.carnetnumerique.com"):
    parser.error("Use a dedicated staging hostname, not the production domain")
if not 1024 <= args.port <= 65535 or args.port == 8000:
    parser.error("Use a separate unprivileged port, not production port 8000")
path = Path(".env.staging")
values = {"STAGING_HOST": args.host, "STAGING_PORT": str(args.port),
          "STAGING_HTTPS": "False" if args.local_http else "True",
          "STAGING_SECRET_KEY": secrets.token_urlsafe(64), "STAGING_DB_PASSWORD": secrets.token_urlsafe(32)}
for name in ("ADMIN","NURSE_A","DOCTOR_A","MANAGER_A","NURSE_B","DOCTOR_B","MANAGER_B"):
    values[f"STAGING_{name}_PASSWORD"] = secrets.token_urlsafe(24)
try:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
except FileExistsError:
    parser.error(".env.staging exists; preserve it and do not rotate credentials implicitly")
with os.fdopen(fd, "w") as f:
    f.write("".join(f"{key}={value}\n" for key, value in values.items()))
print("Created .env.staging with independent credentials (not printed).")
