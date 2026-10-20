import re
from pathlib import Path

import pytest

from app.niches.roles import ROLES

# Mounted read-only into the backend container (docker-compose.yml); in a bare checkout it is under the repo root.
CANDIDATES = [Path("/frontend-lib/roles.ts"), Path(__file__).resolve().parents[3] / "frontend/src/lib/roles.ts"]
_GROUP = re.compile(r'^\s*group:\s*"(\w+)"')
_ROLE = re.compile(r'\{\s*id:\s*"(\w+)",.*?type:\s*"(\w+)",\s*multi:\s*(true|false)\s*\}')


def _parse(source: str) -> dict[str, tuple[str, bool, str]]:
    roles: dict[str, tuple[str, bool, str]] = {}
    group = ""
    for line in source.splitlines():
        if m := _GROUP.match(line):
            group = m.group(1)
        elif m := _ROLE.search(line):
            roles[m.group(1)] = (m.group(2), m.group(3) == "true", group)
    return roles


def test_frontend_role_catalogue_matches_backend():
    path = next((p for p in CANDIDATES if p.is_file()), None)
    if path is None:
        pytest.skip("frontend/src/lib/roles.ts is not mounted in this environment (see docker-compose.yml)")
    frontend = _parse(path.read_text(encoding="utf-8"))
    backend = {role: (spec.expected_type, spec.multi, spec.group) for role, spec in ROLES.items()}
    assert frontend == backend
