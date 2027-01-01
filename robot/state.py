"""Память робота между запусками — ветка state: чтобы не спрашивать одно и то же. Пропала — соберётся заново."""
import gzip
import json
import os
from dataclasses import dataclass, field

FILE = "state.json.gz"


@dataclass
class State:
    tmdb: dict = field(default_factory=dict)  # ответы о тайтлах, см. tmdb.py
    misses: dict = field(default_factory=dict)  # {номер IMDb: день, когда TMDB его не знал}
    lists_day: int = 0  # когда в последний раз собраны списки


def load(folder):
    try:
        with gzip.open(os.path.join(folder, FILE), "rt") as f:
            data = json.load(f)
        return State(data["tmdb"], {int(t): day for t, day in data["misses"].items()}, data["lists_day"])
    except (OSError, ValueError, KeyError, EOFError):
        return State()


def save(folder, state):
    os.makedirs(folder, exist_ok=True)
    with gzip.open(os.path.join(folder, FILE), "wt") as f:
        json.dump({"tmdb": state.tmdb, "misses": state.misses, "lists_day": state.lists_day}, f, ensure_ascii=False, separators=(",", ":"))
