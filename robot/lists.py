"""Списки «лучшего»: «Топ-250» фильмов и сериалов и «недооценённое» по жанрам. В файл идут только номера TMDB.

Порядок топа — открытая формула взвешенной оценки IMDb: W = v/(v+m)·R + m/(v+m)·C, где C — средняя оценка допущенных.
"""
import statistics

# m — сколько голосов нужно, чтобы собственная оценка весила половину; floor — порог допуска.
MOVIES = {"kind": "movie", "m": 25_000, "floor": 25_000, "limit": 250}
SERIES = {"kind": "tvSeries", "m": 17_000, "floor": 50_000, "limit": 250}

# «Недооценённое»: высокая оценка при умеренном числе голосов. Ниже 10 тысяч всплывают накрученные новинки, выше 100 тысяч —
# это уже просто известное. И не меньше 500 голосов TMDB: иначе у половины карточек нет ни постера, ни перевода названия.
GEMS_MIN_RATING = 7.3
GEMS_VOTES = (10_000, 100_000)
GEMS_MIN_TMDB_VOTES = 500
GEMS_PER_GENRE = 60

# Жанр IMDb → жанр TMDB.
GENRES = {
    "Action": 28, "Adventure": 12, "Animation": 16, "Comedy": 35, "Crime": 80,
    "Documentary": 99, "Drama": 18, "Family": 10751, "Fantasy": 14, "History": 36,
    "Horror": 27, "Music": 10402, "Musical": 10402, "Mystery": 9648, "Romance": 10749,
    "Sci-Fi": 878, "Thriller": 53, "War": 10752, "Western": 37,
}


def _top(spec, titles):
    """titles — [(номер TMDB, оценка, голоса)]"""
    fit = [t for t in titles if t[2] >= spec["floor"]]
    if not fit:
        return []
    mean, m = statistics.mean(t[1] for t in fit), spec["m"]
    fit.sort(key=lambda t: (-(t[2] / (t[2] + m) * t[1] + m / (t[2] + m) * mean), t[0]))
    return [t[0] for t in fit[:spec["limit"]]]


def build(basics, ratings, movies, series, tmdb_votes):
    """basics — строки title.basics; ratings — {tconst: (оценка, голоса)}; movies и series — {tconst: номер TMDB};
    tmdb_votes — голоса TMDB по списку фильмов."""
    pools = {"movie": [], "tvSeries": []}
    candidates = []
    for row in basics:
        kind = row[1]
        if kind not in pools or row[4] == "1":
            continue
        tconst = int(row[0][2:])
        rating = ratings.get(tconst)
        number = (movies if kind == "movie" else series).get(tconst)
        if rating is None or number is None:
            continue
        pools[kind].append((number, *rating))
        if kind == "movie" and rating[0] >= GEMS_MIN_RATING and GEMS_VOTES[0] <= rating[1] < GEMS_VOTES[1]:
            genres = {GENRES[g] for g in row[8].split(",") if g in GENRES}
            if genres:
                candidates.append((number, rating[0], genres))
    made = {"top_movies": _top(MOVIES, pools["movie"]), "top_series": _top(SERIES, pools["tvSeries"])}
    top = set(made["top_movies"])
    candidates = [c for c in candidates if c[0] not in top]
    known = tmdb_votes([c[0] for c in candidates])
    by_genre = {}
    for number, _, genres in sorted(candidates, key=lambda c: (-c[1], c[0])):
        if known.get(number, 0) >= GEMS_MIN_TMDB_VOTES:
            for genre in genres:
                by_genre.setdefault(genre, []).append(number)
    made.update({f"gems_{genre}": ids[:GEMS_PER_GENRE] for genre, ids in sorted(by_genre.items())})
    return made
