"""Stable identities independent of the currently assigned bearer token."""
from dataclasses import dataclass

from .validation import APIError


@dataclass(frozen=True)
class Caller:
    role: str
    team_id: str | None = None

    @property
    def identity(self):
        return (self.role, self.team_id)


def authenticate(header, state):
    config = state["config"]
    if config is not None and header and header.startswith("Bearer "):
        token = header[7:]
        for role in ("feed", "scanner", "ops"):
            if token == config[role + "_token"]:
                return Caller(role)
        for team in config["teams"]:
            if token == team["token"]:
                return Caller("team", team["team_id"])
    raise APIError(401, "unauthenticated", "Missing or unknown bearer token")


def authorize(caller, roles):
    if caller.role not in roles:
        raise APIError(403, "forbidden", "Caller is not allowed")
