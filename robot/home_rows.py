"""Подборки для Главной: проверка collections.json. Одна ошибка — и весь набор остаётся прежним."""
import datetime
import re

FIELDS = {"id", "from", "until", "place", "title", "items", "replacesSeasonal"}
LANGUAGES = ("uk", "ru", "en")
TITLE_CHARS = 60
COUNT = (8, 30)


def _day(text, where):
    """(год или None, месяц, число)"""
    try:
        if re.fullmatch(r"\d\d-\d\d", text):
            day = datetime.date.fromisoformat("2028-" + text)  # високосный: 29 февраля — тоже день
            return None, day.month, day.day
        if re.fullmatch(r"\d{4}-\d\d-\d\d", text):
            day = datetime.date.fromisoformat(text)
            return day.year, day.month, day.day
    except (TypeError, ValueError):
        pass
    raise ValueError(f"{where}: дата {text} — нужно 2027-03-01 или, на каждый год, 03-01")


def _start(begin, end, today):
    """День, к которому тайтлы обязаны выйти: начало, а если подборка уже идёт — сегодня."""
    now = datetime.date.fromisoformat(today)
    if begin[0] is not None:
        return max(datetime.date(*begin), now)
    here, start, stop = (now.month, now.day), begin[1:], end[1:]
    if start <= here <= stop if start <= stop else here >= start or here <= stop:
        return now
    year = now.year if here < start else now.year + 1
    month, day = start
    return datetime.date(year, month, 28 if (month, day) == (2, 29) else day)


def _item(item, where):
    if not isinstance(item, dict):
        raise ValueError(f"{where}: items — записи вида {{\"movie\": 872585, \"name\": \"Oppenheimer\"}}")
    unknown = set(item) - {"movie", "series", "name"}
    if unknown:
        raise ValueError(f"{where}: незнакомое поле {', '.join(sorted(unknown))}")
    kinds = [k for k in ("movie", "series") if k in item]
    if len(kinds) != 1 or type(item[kinds[0]]) is not int or item[kinds[0]] <= 0:
        raise ValueError(f"{where}: нужен один номер TMDB — movie или series: {item}")
    if not isinstance(item.get("name"), str) or not item["name"].strip():
        raise ValueError(f"{where}: у {item[kinds[0]]} нет name")
    return (kinds[0] == "series", item[kinds[0]]), item["name"].strip()


def _read(data):
    if not isinstance(data, dict) or set(data) != {"collections"} or not isinstance(data["collections"], list):
        raise ValueError('нужно {"collections": [ … ]}')
    seen = set()
    for entry in data["collections"]:
        if not isinstance(entry, dict) or not isinstance(entry.get("id"), str) \
                or not re.fullmatch(r"[a-z0-9-]{1,40}", entry["id"]):
            raise ValueError("id: нужны латинские буквы, цифры и дефис, в кавычках")
        name = entry["id"]
        if name in seen:
            raise ValueError(f"{name}: id встречается дважды")
        seen.add(name)
        unknown, absent = set(entry) - FIELDS, FIELDS - {"replacesSeasonal"} - set(entry)
        if unknown or absent:
            raise ValueError(f"{name}: " + "; ".join(
                f"{what} {', '.join(sorted(which))}" for what, which in (("незнакомое поле", unknown), ("нет поля", absent)) if which))
        begin, end = _day(entry["from"], name), _day(entry["until"], name)
        if (begin[0] is None) != (end[0] is None) or begin[0] is not None and begin > end:
            raise ValueError(f"{name}: даты {entry['from']} … {entry['until']} не складываются в срок")
        if entry["place"] not in ("top", "catalog"):
            raise ValueError(f"{name}: place {entry['place']} — нужно top или catalog")
        if type(entry.get("replacesSeasonal", False)) is not bool:
            raise ValueError(f"{name}: replacesSeasonal — true или false")
        title = entry["title"]
        if not isinstance(title, dict) or set(title) != set(LANGUAGES):
            wrong = set(LANGUAGES) ^ set(title) if isinstance(title, dict) else LANGUAGES
            raise ValueError(f"{name}: title — на трёх языках (uk, ru, en); не так: {', '.join(sorted(wrong))}")
        for language, text in title.items():
            if not isinstance(text, str) or not text.strip() or len(text) > TITLE_CHARS:
                raise ValueError(f"{name}: title {language} — от 1 до {TITLE_CHARS} знаков")
        if not isinstance(entry["items"], list) or not COUNT[0] <= len(entry["items"]) <= COUNT[1]:
            raise ValueError(f"{name}: items — от {COUNT[0]} до {COUNT[1]} тайтлов")
        items = [_item(item, name) for item in entry["items"]]
        if len({t for t, _ in items}) < len(items):
            raise ValueError(f"{name}: один тайтл встречается дважды")
        yield entry, begin, end, items


def _plain(text):
    return " ".join(text.casefold().split())


def build(data, details_of, today):
    """Часть collections; ошибка — ValueError со словами, где она. details_of — сведения TMDB по списку тайтлов."""
    entries = list(_read(data))
    details = details_of({t for _, _, _, items in entries for t, _ in items})
    made = []
    for entry, begin, end, items in entries:
        name = entry["id"]
        for title, called in items:
            d = details[title]
            if d is None:
                raise ValueError(f"{name}: номера {title[1]} ({called}) нет в TMDB")
            if _plain(called) not in map(_plain, d["names"]):
                raise ValueError(f"{name}: номер {title[1]} — это «{d['names'][0]}», а не «{called}»")
        start = _start(begin, end, today).isoformat()
        out = sum(1 for title, _ in items if details[title]["date"] and details[title]["date"] <= start)
        if out < COUNT[0]:
            raise ValueError(f"{name}: к началу ({start}) вышло {out} тайтлов, нужно не меньше {COUNT[0]}")
        entry = {"id": name, "from": entry["from"], "until": entry["until"], "place": entry["place"],
                 "title": {language: entry["title"][language].strip() for language in LANGUAGES},
                 "items": [-number if is_series else number for (is_series, number), _ in items],
                 **({"replacesSeasonal": True} if entry.get("replacesSeasonal") else {})}
        made.append(entry)
    return made
