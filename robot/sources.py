"""Wikidata и выгрузки IMDb."""
import csv
import gzip
import io
import urllib.parse
import zlib

from robot import franchises
from robot.net import Service, Silent

IMDB = "https://datasets.imdbws.com/"


def wikidata():
    # По одному вопросу каждому: запрос тяжёлый, и отказ повтором не лечится.
    return [Service(f"Wikidata ({host})", {"Accept": "text/csv"}, timeout=90, tries=1) for host in ("WDQS", "QLever")]


def links(services):
    """Ответ первого, кто ответил целиком."""
    reasons = []
    for service, address in zip(services, franchises.SERVICES):
        try:
            body = service.get(address + "?" + urllib.parse.urlencode({"query": franchises.QUERY}))
            text = (body or b"").decode()
        except Silent as e:
            reasons.append(str(e))
            continue
        except UnicodeDecodeError:
            text = ""
        if franchises.whole(text) and any(True for _ in csv.DictReader(io.StringIO(text))):
            return text
        reasons.append(f"{service.name}: ответ пуст или оборван")
    raise Silent("; ".join(reasons))


class Imdb:
    def __init__(self, service):
        self.service, self._ratings = service, None

    def _rows(self, name):
        body = self.service.get(IMDB + name)
        rows = 0
        try:
            with gzip.open(io.BytesIO(body or b""), "rt", encoding="utf-8") as f:
                next(f, None)
                for line in f:
                    rows += 1
                    yield line.rstrip("\n").split("\t")
        except (OSError, EOFError, zlib.error, UnicodeDecodeError):
            rows = 0
        if not rows:
            raise Silent(f"IMDb: {name} пуст или оборван")

    def ratings(self):
        """{tconst: (оценка, голоса)}"""
        if self._ratings is None:
            self._ratings = {int(t[2:]): (float(rating), int(votes)) for t, rating, votes in self._rows("title.ratings.tsv.gz")}
        return self._ratings

    def episodes_among(self, wanted):
        if not wanted:
            return set()
        return {t for t in (int(row[0][2:]) for row in self._rows("title.episode.tsv.gz")) if t in wanted}

    def basics(self):
        return self._rows("title.basics.tsv.gz")
