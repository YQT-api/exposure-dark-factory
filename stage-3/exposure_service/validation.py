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


def ecosystem(value):
    if type(value) is not str or value not in ("plain", "wren", "heron", "crane"): invalid("Invalid ecosystem")
    return value

def version(value, eco="plain"):
    if type(value) is not str or len(value)>64: invalid("Invalid version")
    n=r"(?:0|[1-9][0-9]{0,8})"
    if eco=="plain":
        if re.fullmatch(rf"{n}\.{n}\.{n}",value) is None: invalid("Invalid version")
        return tuple(map(int,value.split(".")))
    if eco=="wren":
        m=re.fullmatch(rf"({n})\.({n})\.({n})(?:-([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?(?:\+([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?",value)
        if not m: invalid("Invalid version")
        pre=m.group(4)
        if pre:
            for x in pre.split("."):
                if x.isdigit() and re.fullmatch(n,x) is None: invalid("Invalid version")
        return tuple(map(int,m.group(1,2,3))), pre.split(".") if pre else None
    if eco=="heron":
        m=re.fullmatch(rf"(?:(\d+)!)?([0-9]+(?:\.[0-9]+){{0,4}})(?:(a|b|rc)(\d+)|\.(post|dev)(\d+))?",value)
        if not m: invalid("Invalid version")
        nums=[int(x) for x in m.group(2).split('.')]
        if any(len(x)>9 for x in m.group(2).split('.')): invalid("Invalid version")
        kind=m.group(3) or ('.'+m.group(5) if m.group(5) else None); num=int(m.group(4) or m.group(6) or 0)
        return int(m.group(1) or 0),tuple(nums),kind,num
    m=re.fullmatch(rf"(?:(\d+):)?([0-9A-Za-z.+~]+)(?:-([0-9A-Za-z.+~]+))?",value)
    if not m or not m.group(2)[0].isdigit(): invalid("Invalid version")
    for part in (m.group(2),m.group(3) or '0'):
        if any(len(x)>9 for x in re.findall(r'\d+',part)): invalid("Invalid version")
    return int(m.group(1) or 0),m.group(2),m.group(3) or '0'

def _crane_non_digit(a, b):
    # Compare character runs with end-of-run between tilde and letters.
    for n in range(max(len(a), len(b))):
        x = a[n] if n < len(a) else None
        y = b[n] if n < len(b) else None
        if x == y: continue
        rank = lambda ch: 0 if ch == "~" else 1 if ch is None else 3 if ch == "." else 4 if ch == "+" else 2
        rx, ry = rank(x), rank(y)
        if rx != ry: return (rx > ry) - (rx < ry)
        return (x > y) - (x < y)
    return 0

def _crane_part(a, b, reverse_digits=False):
    i=j=0
    while i<len(a) or j<len(b):
        ia, jb = i, j
        while i<len(a) and not a[i].isdigit(): i += 1
        while j<len(b) and not b[j].isdigit(): j += 1
        c=_crane_non_digit(a[ia:i],b[jb:j])
        if c:return c
        ia, jb = i, j
        while i<len(a) and a[i].isdigit(): i += 1
        while j<len(b) and b[j].isdigit(): j += 1
        c=(int(a[ia:i] or '0')>int(b[jb:j] or '0'))-(int(a[ia:i] or '0')<int(b[jb:j] or '0'))
        if c:return -c if reverse_digits else c
    return 0

def compare_versions(a,b,eco):
    if eco=='plain': return (a>b)-(a<b)
    if eco=='wren':
        if a[0]!=b[0]: return (a[0]>b[0])-(a[0]<b[0])
        if a[1] is None or b[1] is None: return 0 if a[1]==b[1] else (1 if a[1] is None else -1)
        for x,y in zip(a[1],b[1]):
            if x.isdigit() != y.isdigit(): return 1 if x.isdigit() else -1
            if x!=y: return (int(x)>int(y))-(int(x)<int(y)) if x.isdigit() else (x>y)-(x<y)
        return (len(a[1])>len(b[1]))-(len(a[1])<len(b[1]))
    if eco=='heron':
        c=(a[0]>b[0])-(a[0]<b[0])
        if c:return c
        # Compare all release positions with implicit zero padding.
        for x, y in zip(a[1] + (0,) * (5-len(a[1])), b[1] + (0,) * (5-len(b[1]))):
            c=(x>y)-(x<y)
            if c:return c
        rank={'.dev':0,'a':1,'b':2,'rc':3,None:4,'.post':5}
        return (rank[a[2]]>rank[b[2]])-(rank[a[2]]<rank[b[2]]) or (a[3]>b[3])-(a[3]<b[3])
    c=(a[0]>b[0])-(a[0]<b[0])
    return c or _crane_part(a[1], b[1], True) or _crane_part(a[2], b[2])

def same_version(a,b,eco): return compare_versions(version(a,eco),version(b,eco),eco)==0


def version_range(value, eco="plain"):
    object_fields(value, ("introduced", "fixed"))
    low = version(value["introduced"], eco) if value["introduced"] is not None else None
    high = version(value["fixed"], eco) if value["fixed"] is not None else None
    if low is not None and high is not None and compare_versions(low, high, eco) >= 0:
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
