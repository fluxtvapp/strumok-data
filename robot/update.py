"""Собрать файл каталога заново и заменить опубликованный, если есть чем.

    python3 -m robot.update [--accept franchises,lists] [--restore base|<коммит>]

accept — принять названные части, хотя проверка их остановила; restore — вернуть прошлое содержимое с новым номером и закрепить
его: источник ещё отдаёт то, от чего ушли. Закреплённые части названы в held.json и стоят на месте, пока их не отпустит accept.
Нужны переменные TMDB_TOKEN и CATALOG_KEY (закрытый ключ подписи, текст PEM).
"""
import argparse
import datetime
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import traceback
from functools import partial

from robot import catalog_file, checks, franchises, home_rows, lists, net, sources, state, titles, tmdb

GUARDS = {"franchises": checks.franchises, "titles": checks.titles, "lists": checks.lists}
LISTS_DAYS = 7


class Report:
    def __init__(self):
        self.changed = False
        self.taken = set()  # части, собранные заново и принятые
        self.held = set()  # закреплены после restore
        self.facts, self.problems = [], []

    def fact(self, text):
        self.facts.append(text)

    def problem(self, text):
        self.problems.append(text)

    def text(self):
        lines = ["Требуют внимания:", "", *(f"- {p}" for p in self.problems), ""] if self.problems else []
        lines += ["Файл обновлён." if self.changed else "Файл прежний.", "", *(f"- {f}" for f in self.facts)]
        return "\n".join(lines).rstrip() + "\n"


def _size(name, part):
    if part is None:
        return "нет"
    if name == "titles":
        return str(sum(len(part[kind]) // 4 for kind in ("movies", "series")))
    return str(len(part))


def _replace(path, content):
    with open(path + ".part", "wb") as f:
        f.write(content)
    os.replace(path + ".part", path)


def read(path, public_key):
    """(номер, части) опубликованного; файла нет — (0, {})."""
    if not os.path.exists(path):
        return 0, {}
    with open(path, "rb") as f:
        return catalog_file.open_file(f.read(), public_key)


def read_held(path):
    if not os.path.exists(path):
        return set()
    with open(path) as f:
        return set(json.load(f)["held"])


def write_held(path, held):
    _replace(path, (json.dumps({"held": sorted(held)}) + "\n").encode())


def run(path, makers, private_key, public_key, now, accept=(), restore=None, guards=GUARDS, held=()):
    """makers — {часть: function(прежняя, отчёт)}: новая часть или None — «не в этот раз». Сбой одной остальным не мешает."""
    report = Report()
    try:
        serial, previous = read(path, public_key)
    except catalog_file.BadFile:
        if restore is None:
            raise
        serial, previous = 0, {}
    parts = dict(previous)
    if restore is not None:
        parts.update({name: restore.get(name) for name in GUARDS})
        report.held = set(GUARDS)
    else:
        report.held = set(held) - set(accept)
    if report.held:
        names = sorted(report.held)
        report.problem(f"{', '.join(f'`{name}`' for name in names)} — закреплены после `restore` и сами не обновляются. Источник"
                       f" исправился — запустите задачу кнопкой с `accept`: `{','.join(names)}`")
    for name, make in makers.items():
        if name in report.held:
            continue
        before = previous.get(name)
        try:
            made = make(before, report)
        except (net.Silent, ValueError) as e:
            report.problem(f"`{name}` — прежняя: {e}")
            continue
        except Exception as e:
            traceback.print_exc()
            report.problem(f"`{name}` — прежняя: сбой {type(e).__name__}, подробности в журнале запуска")
            continue
        if made is None:
            continue
        reason = guards[name](before, made) if name in guards else None
        if reason and (not made or name not in accept):
            report.problem(f"`{name}` — прежняя: {reason}. Если всё верно — запустите задачу кнопкой с `accept`: `{name}`")
            continue
        parts[name] = made
        report.taken.add(name)
    parts = {name: part for name, part in parts.items() if part is not None}
    for name in catalog_file.NAMES:
        report.fact(f"{name}: {_size(name, previous.get(name))} → {_size(name, parts.get(name))}")
    if parts != previous or restore is not None:
        serial = max(now, serial + 1)
        sealed = catalog_file.seal(parts, serial, private_key)
        if catalog_file.open_file(sealed, public_key) != (serial, parts):
            raise catalog_file.BadFile("собранный файл читается не так, как записан")
        _replace(path, sealed)
        report.changed = True
        report.fact(f"номер {serial}, {len(sealed)} байт")
    return report


def weekly(last_day, day, make):
    return lambda previous, report: make() if previous is None or day - last_day >= LISTS_DAYS else None


def _franchises(answers, today, previous, report):
    with open("franchise-rules.json") as f:
        rules = franchises.read_rules(json.load(f))
    groups = franchises.apply_rules(franchises.read_groups(sources.links(sources.wikidata())), rules)
    details = answers.details({t for parts in groups.values() for t in parts})
    allowed = {name for name, rule in rules.items() if rule["allow"]}
    kept, waiting = franchises.hold_big(franchises.clean(groups, details, today), previous, allowed)
    lost = franchises.broken([parts for _, parts in kept])
    if lost:
        raise ValueError(f"не собралась проверочная группа — {lost}")
    for (_, name), parts in waiting:
        report.problem(f"новая группа https://www.wikidata.org/wiki/{name} из {len(parts)} частей ждёт: впустите её или уберите"
                       f" в `franchise-rules.json` — `{{\"group\": \"{name}\", \"allow\": true}}` или `\"drop\": true`")
    return franchises.pack([parts for _, parts in kept], details)


def _restored(name, public_key):
    if name == "base":
        with open("base/catalog.bin", "rb") as f:
            body = f.read()
    elif re.fullmatch(r"[0-9a-f]{7,40}", name):
        body = subprocess.run(["git", "show", f"{name}:catalog.bin"], stdout=subprocess.PIPE, check=True).stdout
    else:
        raise SystemExit("restore: нужно base или номер коммита")
    return catalog_file.open_file(body, public_key)[1]


def _output(**values):
    if "GITHUB_OUTPUT" in os.environ:
        with open(os.environ["GITHUB_OUTPUT"], "a") as f:
            f.writelines(f"{name}={str(value).lower()}\n" for name, value in values.items())


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--accept", default="")
    parser.add_argument("--restore", default="")
    parser.add_argument("--state", default="work/state")
    options = parser.parse_args()
    accept = {name for name in re.split(r"[,\s]+", options.accept) if name}
    if accept - set(GUARDS):
        raise SystemExit(f"accept: есть только {', '.join(GUARDS)}")
    path, held_path, public_key, now = "catalog.bin", "held.json", "catalog-public.pem", int(time.time())
    day = now // 86400
    today = datetime.datetime.fromtimestamp(now, datetime.timezone.utc).date().isoformat()
    memory = state.load(options.state)
    answers = tmdb.Tmdb(net.Service("TMDB", {"Authorization": "Bearer " + os.environ["TMDB_TOKEN"].strip()}, patience=5),
                        memory.tmdb, day)
    imdb = sources.Imdb(net.Service("IMDb", timeout=120))
    base = titles.Base.read("base/titles.tsv.gz")

    def collections(previous, report):
        with open("collections.json") as f:
            return home_rows.build(json.load(f), answers.named, today)

    def additions(previous, report):
        votes = {t: count for t, (_, count) in imdb.ratings().items()}
        return titles.build(base, previous, votes, imdb.episodes_among, memory.misses, answers.find_all, day)

    def best():
        known = titles.unpack(read(path, public_key)[1].get("titles"))
        ids = {kind: dict(own) | {t: row[0] for (of_kind, t), row in known.items() if of_kind == kind}
               for kind, own in (("movies", base.movies), ("series", base.series))}
        return lists.build(imdb.basics(), imdb.ratings(), ids["movies"], ids["series"], answers.votes)

    makers = {"collections": collections, "titles": additions, "franchises": partial(_franchises, answers, today),
              "lists": weekly(memory.lists_day, day, best)}
    guards = {**GUARDS, "titles": partial(checks.titles, base=base)}
    held = read_held(held_path)
    with tempfile.NamedTemporaryFile("w") as key:  # права 600
        key.write(os.environ["CATALOG_KEY"].strip() + "\n")
        key.flush()
        try:
            restore = _restored(options.restore, public_key) if options.restore else None
            report = run(path, makers, key.name, public_key, now, accept, restore, guards, held)
            failed = False
        except catalog_file.BadFile as e:
            report, failed = Report(), True
            report.problem(f"файл не собран: {e}. Вернуть рабочий — запустите задачу кнопкой с `restore`: `base` или номер коммита")
    if answers.skipped:
        report.fact(f"TMDB не ответил о тайтлах: {answers.skipped}")
    moved = not failed and report.held != held
    if moved:
        write_held(held_path, report.held)
    if "lists" in report.taken:
        memory.lists_day = day
    answers.forget_old()
    state.save(options.state, memory)
    with open("report.md", "w") as f:
        f.write(report.text())
    print(report.text())
    _output(changed=report.changed or moved)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
