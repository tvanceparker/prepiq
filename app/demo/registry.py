"""Private local enrollment file; a database flag alone cannot enroll a tenant."""

import hashlib
import json
import os
from pathlib import Path

REGISTRY = Path(__file__).resolve().parents[2] / "data" / "demo" / "registry.json"


def fingerprint():
    return hashlib.sha256(
        f"{os.environ.get('DB_HOST')}:{os.environ.get('DB_NAME')}".encode()
    ).hexdigest()


def read_registry():
    if not REGISTRY.exists():
        return {"database": fingerprint(), "tenants": []}
    registry = json.loads(REGISTRY.read_text())
    if registry.get("database") != fingerprint():
        raise ValueError(
            "Demo registry belongs to a different database; provision a separate registry"
        )
    return registry


def write_registry(registry):
    REGISTRY.parent.mkdir(parents=True, exist_ok=True)
    os.chmod(REGISTRY.parent, 0o700)
    temporary = REGISTRY.with_suffix(".tmp")
    with os.fdopen(
        os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w"
    ) as stream:
        json.dump(registry, stream, indent=2)
    os.chmod(temporary, 0o600)
    temporary.replace(REGISTRY)
