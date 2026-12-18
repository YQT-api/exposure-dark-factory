"""Strict JSON and shared domain validators."""
import json
import re


class APIError(Exception):
    def __init__(self, status, code, message):
        self.status = status
        self.code = code
        self.message = message
        super().__init__(message)


def invalid(message):
    raise APIError(422, "validation_failed", message)


def parse_json(raw):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                invalid("Duplicate JSON key")
            result[key] = value
        return result

    def constant(value):
        invalid("Invalid JSON constant")

    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=pairs,
                          parse_constant=constant)
    except (ValueError, UnicodeError, RecursionError):
        invalid("Malformed JSON")


def object_fields(value, required, optional=()):
    if type(value) is not dict:
        invalid("Expected an object")
    if not set(required) <= value.keys() or value.keys() - set(required) - set(optional):
        invalid("Missing or unexpected field")
    return value


def string(value):
    if type(value) is not str or not value:
        invalid("Expected a non-empty string")
    return value


def integer(value, minimum=0, maximum=None):
    if type(value) is not int or value < minimum or (maximum is not None and value > maximum):
        invalid("Integer outside allowed range")
    return value


def identifier(value):
    if type(value) is not str or re.fullmatch(r"[A-Za-z0-9_.:-]{1,64}", value) is None:
        invalid("Invalid identifier")
    return value


def package(value):
    if type(value) is not str or re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", value) is None:
        invalid("Invalid package name")
    return value


def version(value):
    component = r"(?:0|[1-9][0-9]{0,8})"
    if type(value) is not str or re.fullmatch(rf"{component}\.{component}\.{component}", value) is None:
        invalid("Invalid version")
    return tuple(map(int, value.split(".")))


def version_range(value):
    object_fields(value, ("introduced", "fixed"))
    low = version(value["introduced"]) if value["introduced"] is not None else None
    high = version(value["fixed"]) if value["fixed"] is not None else None
    if low is not None and high is not None and low >= high:
        invalid("Range must have introduced < fixed")
    return value


def array(value):
    if type(value) is not list:
        invalid("Expected an array")
    return value


def windows(value):
    array(value)
    if not value:
        invalid("Windows must not be empty")
    for day in value:
        integer(day, 0, 6)
    if len(set(value)) != len(value):
        invalid("Duplicate window")
    return value


def reset_config(value):
    object_fields(value, ("teams", "deployments", "feed_token", "scanner_token", "ops_token"))
    teams = array(value["teams"])
    deployments = array(value["deployments"])
    ids = set()
    team_ids = set()
    tokens = set()

    def unique(value, seen, label):
        if value in seen:
            invalid("Duplicate " + label)
        seen.add(value)

    for role in ("feed", "scanner", "ops"):
        unique(string(value[role + "_token"]), tokens, "token")
    for team in teams:
        object_fields(team, ("team_id", "token"))
        team_id = identifier(team["team_id"])
        unique(team_id, ids, "id")
        team_ids.add(team_id)
        unique(string(team["token"]), tokens, "token")
    for deployment in deployments:
        object_fields(deployment, ("deployment_id", "team_id", "criticality", "windows"))
        unique(identifier(deployment["deployment_id"]), ids, "id")
        if identifier(deployment["team_id"]) not in team_ids:
            invalid("Unknown deployment team")
        integer(deployment["criticality"], 1, 5)
        windows(deployment["windows"])
    return value
