"""Тайтлы IMDb, которых нет в базе приложения: номер IMDb → номер TMDB, жанры, год."""
import gzip

MIN_VOTES = 100
MISS_DAYS = 30
MAX_GENRES = 31


class Base:
    """Что уже лежит в приложении: {tconst: номер TMDB} порознь для фильмов и сериалов."""

    def __init__(self, movies, series):
        self.movies, self.series = movies, series

    def __contains__(self, tconst):
        return tconst in self.movies or tconst in self.series

    @staticmethod
    def read(path):
        movies, series = {}, {}
        with gzip.open(path, "rt") as f:
            for line in f:
                tconst, kind, number = line.split()
                (movies if kind == "m" else series)[int(tconst)] = int(number)
        return Base(movies, series)


def unpack(part):
    """{(вид, tconst): (номер TMDB, жанры, год)}"""
    rows = {}
    for kind in ("movies", "series"):
        cells = (part or {}).get(kind, [])
        for i in range(0, len(cells), 4):
            tconst, number, mask, year = cells[i:i + 4]
            rows[(kind, tconst)] = (number, {g for bit, g in enumerate(part["genres"]) if mask >> bit & 1}, year)
    return rows


def pack(rows):
    genres = sorted({g for _, of_title, _ in rows.values() for g in of_title})
    if len(genres) > MAX_GENRES:
        raise ValueError(f"жанров {len(genres)} — в маску не влезают")
    part = {"genres": genres, "movies": [], "series": []}
    for (kind, tconst), (number, of_title, year) in sorted(rows.items()):
        part[kind] += [tconst, number, sum(1 << genres.index(g) for g in of_title), year]
    return part


def _row(answer):
    for field, kind, date in (("movie_results", "movies", "release_date"), ("tv_results", "series", "first_air_date")):
        if answer.get(field):
            title = answer[field][0]
            year = (title.get(date) or "")[:4]
            return kind, (title["id"], set(title.get("genre_ids") or []), int(year) if year.isdigit() else 0)
    return None


def build(base, previous, votes, episodes_among, misses, find_all, day):
    """Новая часть titles. misses — {tconst: день}, правится на месте; find_all — ответы TMDB /find на список номеров IMDb,
    None — не ответил: спросим завтра."""
    rows = {key: row for key, row in unpack(previous).items() if key[1] not in base}
    known = {tconst for _, tconst in rows}
    for tconst in [t for t, asked in misses.items() if day - asked >= MISS_DAYS]:
        del misses[tconst]
    unknown = {t for t, count in votes.items() if count >= MIN_VOTES and t not in base and t not in known and t not in misses}
    # Серии занимают две трети очереди, а искать их некому.
    queue = sorted(unknown - episodes_among(unknown), key=lambda t: (-votes[t], t))
    taken = {"movies": set(base.movies.values()), "series": set(base.series.values())}
    for (kind, _), (number, _, _) in rows.items():
        taken[kind].add(number)
    for tconst, answer in zip(queue, find_all(queue)):
        if answer is None:
            continue
        row = _row(answer)
        if row is None or row[1][0] in taken[row[0]]:
            misses[tconst] = day
            continue
        kind, fields = row
        taken[kind].add(fields[0])
        rows[(kind, tconst)] = fields
    return pack(rows)

