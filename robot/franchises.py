"""Франшизы: связи Wikidata (данные CC0), отсев по ответам TMDB, ручные правки из franchise-rules.json.

Группы берутся по двум связям: «медиафраншиза» P8345 и «часть серии» P179. В файл идёт только художественное; анонсы — тоже:
приложение покажет их, когда наступит дата.
"""
import csv
import datetime
import io
import re

SERVICES = ("https://query.wikidata.org/sparql", "https://qlever.dev/api/wikidata")
QUERY = """PREFIX wdt: <http://www.wikidata.org/prop/direct/>
SELECT ?link ?group ?kind ?id ?class WHERE {
  VALUES ?kind { wdt:P4947 wdt:P4983 }
  VALUES ?link { wdt:P8345 wdt:P179 }
  ?title ?kind ?id . ?title ?link ?group .
  OPTIONAL { ?group wdt:P31 ?class }
}"""
MAX_ID = 0x7FFFFFFF

MIN_MOVIE_MINUTES = 40
MIN_EPISODE_MINUTES = 15
MIN_VOTES = 10
# Документальное, новости, реалити, ток-шоу.
DROPPED_GENRES = {99, 10763, 10764, 10767}
DROPPED_TYPES = {"Documentary", "News", "Reality", "Talk Show"}

# «Частью серии» в Wikidata бывает и каталог: все мультфильмы студии, список статей, телевизионный слот. Такие группы —
# больше 20 частей или класса «список статей» / «слот». «Медиафраншизам» верим.
PART_OF_SERIES = "P179"
MAX_SERIES_PARTS = 20
CATALOG_CLASSES = {"Q13406463", "Q2155186"}

# Новая группа крупнее ждёт, пока её впустит человек.
BIG_GROUP = 20

# Пропал кто-то из них — сломан запрос или отсев, а не Wikidata. (сериал?, номер TMDB)
CONTROL = (
    ((True, 224372), (True, 1399), (True, 94997)),
    ((True, 1405), (True, 131927)),
    ((True, 1396), (True, 60059), (False, 559969)),
    ((False, 245891), (False, 541671)),
)


def whole(text):
    """Не успел сервер — ответ 200 обрывается на полуслове, а в конце — след ошибки. Такой не годится."""
    return all(None not in row and None not in row.values() for row in csv.DictReader(io.StringIO(text)))


def read_groups(text):
    """{(связь, группа): {(сериал?, номер TMDB)}} без каталогов."""
    groups, catalogs = {}, set()
    for row in csv.DictReader(io.StringIO(text)):
        number = row["id"].strip()
        if not number.isdigit() or not 0 < int(number) < MAX_ID:
            continue
        key = (row["link"].rsplit("/", 1)[1], row["group"].rsplit("/", 1)[1])
        if key[0] == PART_OF_SERIES and row["class"].rsplit("/", 1)[-1] in CATALOG_CLASSES:
            catalogs.add(key)
        groups.setdefault(key, set()).add((row["kind"].endswith("P4983"), int(number)))
    return {k: v for k, v in groups.items() if k not in catalogs}


def _titles(items, where):
    found = set()
    if not isinstance(items, list):
        raise ValueError(f"{where}: нужен список")
    for item in items:
        kind = next(iter(item), None) if isinstance(item, dict) and len(item) == 1 else None
        if kind not in ("movie", "series") or type(item[kind]) is not int or item[kind] <= 0:
            raise ValueError(f"{where}: нужно {{\"movie\": номер}} или {{\"series\": номер}}, а не {item}")
        found.add((kind == "series", item[kind]))
    return found


def read_rules(data):
    """{группа: {"drop", "allow", "add", "remove"}}; ошибка в файле — ValueError со словами, где она."""
    if not isinstance(data, dict) or set(data) != {"rules"} or not isinstance(data["rules"], list):
        raise ValueError('franchise-rules.json: нужно {"rules": [ … ]}')
    rules = {}
    for rule in data["rules"]:
        if not isinstance(rule, dict) or not re.fullmatch(r"Q\d+", str(rule.get("group"))):
            raise ValueError(f"правило без группы (\"group\": \"Q…\"): {rule}")
        name = rule["group"]
        unknown = set(rule) - {"group", "note", "drop", "allow", "add", "remove"}
        if unknown:
            raise ValueError(f"{name}: незнакомое поле {', '.join(sorted(unknown))}")
        if not set(rule) & {"drop", "allow", "add", "remove"}:
            raise ValueError(f"{name}: правило ничего не делает")
        for flag in ("drop", "allow"):
            if flag in rule and rule[flag] is not True:
                raise ValueError(f"{name}: {flag} — только true")
        rules[name] = {"drop": "drop" in rule, "allow": "allow" in rule,
                       "add": _titles(rule.get("add", []), name), "remove": _titles(rule.get("remove", []), name)}
    return rules


def apply_rules(groups, rules):
    changed = {}
    for key, titles in groups.items():
        rule = rules.get(key[1])
        if rule is None:
            changed[key] = titles
        elif not rule["drop"]:
            changed[key] = (titles | rule["add"]) - rule["remove"]
    return changed


def keep(is_series, d, today):
    """Художественный фильм или сериал: вышедший и хоть кому-то известный — или ещё не вышедший."""
    if d is None or d["adult"] or d["status"] == "Canceled" and not d["date"]:
        return False
    if DROPPED_GENRES & set(d["genres"]) or d["type"] in DROPPED_TYPES:
        return False
    shortest = MIN_EPISODE_MINUTES if is_series else MIN_MOVIE_MINUTES
    if 0 < d["minutes"] < shortest:
        return False
    if not d["date"] or d["date"] > today:
        return True
    return d["votes"] >= MIN_VOTES and (is_series or d["minutes"] > 0)


def clean(groups, details, today):
    """[(группа, [части от самых известных])] без повторов одного и того же состава."""
    result, seen = [], set()
    for label, titles in sorted(groups.items()):
        parts = [t for t in titles if keep(t[0], details[t], today)]
        if len(parts) < 2 or frozenset(parts) in seen:
            continue
        if label[0] == PART_OF_SERIES and len(parts) > MAX_SERIES_PARTS:
            continue
        seen.add(frozenset(parts))
        parts.sort(key=lambda t: (-details[t]["votes"], t))
        result.append((label, parts))
    return result


def _code(title):
    is_series, number = title
    return -number if is_series else number


def hold_big(cleaned, previous, allowed):
    """(впущенные, ждущие). Ждёт группа крупнее BIG_GROUP, если её не впустили и ни одна прежняя не была хотя бы её половиной."""
    known = [set(group[::2]) for group in previous or []]
    kept, waiting = [], []
    for label, parts in cleaned:
        codes = {_code(t) for t in parts}
        fine = len(parts) <= BIG_GROUP or label[1] in allowed or any(len(codes & old) * 2 > len(codes) for old in known)
        (kept if fine else waiting).append((label, parts))
    return kept, waiting


def release_day(date):
    if not date:
        return -1
    return max(0, (datetime.date.fromisoformat(date) - datetime.date(1970, 1, 1)).days)


def pack(groups, details):
    return [[x for t in parts for x in (_code(t), release_day(details[t]["date"]))] for parts in groups]


def broken(groups):
    """Чего не хватает из проверочных групп."""
    for first, *others in CONTROL:
        together = {t for parts in groups if first in parts for t in parts}
        lost = [t for t in others if t not in together]
        if lost:
            return f"рядом с {_code(first)} нет {', '.join(str(_code(t)) for t in lost)}"
    return None
