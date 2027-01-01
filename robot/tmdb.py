"""Ответы TMDB. Сведения о тайтле живут две недели в кэше: {"m603": [день, сведения или null — такого нет]}."""
import json
from concurrent.futures import ThreadPoolExecutor

from robot.net import Silent

API = "https://api.themoviedb.org/3/"
FRESH_DAYS = 14
SPREAD_DAYS = 7
UNUSED_DAYS = 45


def _key(title):
    return f"{'s' if title[0] else 'm'}{title[1]}"


def fresh_days(title):
    """Срок у каждого свой, от 8 до 14 дней: всё сразу не стареет, и запросы расходятся по дням."""
    return FRESH_DAYS - title[1] % SPREAD_DAYS


def _brief(is_series, d):
    if is_series:
        last = d.get("last_episode_to_air") or {}
        runs = [m for m in (d.get("episode_run_time") or []) + [last.get("runtime")] if m]
        date, minutes = d.get("first_air_date"), max(runs, default=0)
    else:
        date, minutes = d.get("release_date"), d.get("runtime") or 0
    return {"type": d.get("type") or "", "status": d.get("status") or "", "genres": [g["id"] for g in d.get("genres", [])],
            "date": date or "", "minutes": minutes, "votes": d.get("vote_count") or 0, "adult": bool(d.get("adult"))}


def _names(d):
    others = d.get("alternative_titles") or {}
    found = [d.get("original_title"), d.get("original_name"), d.get("title"), d.get("name")]
    found += [t.get("title") for t in others.get("titles") or others.get("results") or []]
    for translation in (d.get("translations") or {}).get("translations") or []:
        data = translation.get("data") or {}
        found += [data.get("title"), data.get("name")]
    return list(dict.fromkeys(name for name in found if name))


class Tmdb:
    def __init__(self, service, cache, day, threads=12):
        self.service, self.cache, self.day, self.threads = service, cache, day, threads
        self.skipped = 0  # сколько тайтлов остались без ответа, хотя сам TMDB отвечал

    def _ask_all(self, paths, take, every=False):
        """Ответы по порядку вопросов; take получает каждый сразу, чтобы сбой не унёс уже отвеченное.

        Без ответа остался один адрес, а сервис жив, — take о нём не зовётся; every — нужны все, и это тоже сбой.
        """
        with ThreadPoolExecutor(self.threads) as pool:
            asked = [pool.submit(self.service.get, API + path) for path in paths]
            for n, answer in enumerate(asked):
                try:
                    body = answer.result()
                except Exception as e:
                    if isinstance(e, Silent) and not every and not self.service.failure:
                        self.skipped += 1
                        continue
                    pool.shutdown(wait=False, cancel_futures=True)
                    raise
                take(n, None if body is None else json.loads(body))

    def details(self, titles):
        """{(сериал?, номер): сведения или None, если TMDB такого не знает}. Не ответил об одном — прошлые сведения или None."""
        stale = []
        for title in sorted(titles):
            entry = self.cache.get(_key(title))
            if entry is None or self.day - entry[0] >= fresh_days(title):
                stale.append(title)

        def take(n, d):
            self.cache[_key(stale[n])] = [self.day, None if d is None else _brief(stale[n][0], d)]

        self._ask_all([f"{'tv' if is_series else 'movie'}/{number}" for is_series, number in stale], take)
        return {title: self.cache.get(_key(title), (0, None))[1] for title in titles}

    def votes(self, movies):
        known = self.details({(False, number) for number in movies})
        return {number: d["votes"] for (_, number), d in known.items() if d}

    def find_all(self, tconsts):
        """Ответы в том же порядке; None — об этом номере TMDB не ответил."""
        answers = [None] * len(tconsts)
        self._ask_all([f"find/tt{t:07d}?external_source=imdb_id" for t in tconsts], answers.__setitem__)
        return answers

    def named(self, titles):
        """Все названия и дата — для сверки подборок; в кэш не идёт."""
        titles = sorted(titles)
        found = {}

        def take(n, d):
            date = d and (d.get("first_air_date" if titles[n][0] else "release_date") or "")
            found[titles[n]] = d and {"names": _names(d), "date": date}

        self._ask_all([f"{'tv' if is_series else 'movie'}/{number}?append_to_response=alternative_titles,translations"
                       for is_series, number in titles], take, every=True)
        return found

    def forget_old(self):
        for key in [k for k, (day, _) in self.cache.items() if self.day - day >= UNUSED_DAYS]:
            del self.cache[key]
