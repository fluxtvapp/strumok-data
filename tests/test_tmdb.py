import json
import unittest

from robot import net, tmdb

DAY = 20_000


class FakeService:
    """Отвечает по пути адреса, без языка и прочих параметров."""

    def __init__(self, answers, failure=None):
        self.answers, self.asked, self.failure = answers, [], failure

    def get(self, url):
        self.asked.append(url)
        path = url.split("/3/")[1].split("?")[0]
        answer = self.answers.get(path)
        if isinstance(answer, Exception):
            raise answer
        return None if answer is None else json.dumps(answer).encode()


MOVIE = {"title": "Матрица", "original_title": "The Matrix", "status": "Released", "genres": [{"id": 28}], "release_date": "1999-03-31",
         "runtime": 136, "vote_count": 25000, "adult": False}
SERIES = {"name": "Во все тяжкие", "original_name": "Breaking Bad", "type": "Scripted", "status": "Ended", "genres": [{"id": 18}],
          "first_air_date": "2008-01-20", "episode_run_time": [], "last_episode_to_air": {"runtime": 56}, "vote_count": 14000}


class TmdbTest(unittest.TestCase):
    def test_details(self):
        service = FakeService({"movie/603": MOVIE, "tv/1396": SERIES})
        got = tmdb.Tmdb(service, {}, DAY).details({(False, 603), (True, 1396), (False, 9)})
        self.assertEqual(got[(False, 603)], {"type": "", "status": "Released", "genres": [28], "date": "1999-03-31", "minutes": 136,
                                             "votes": 25000, "adult": False})
        self.assertEqual(got[(True, 1396)], {"type": "Scripted", "status": "Ended", "genres": [18], "date": "2008-01-20", "minutes": 56,
                                             "votes": 14000, "adult": False})
        self.assertIsNone(got[(False, 9)])

    def test_remembers_up_to_two_weeks(self):
        service = FakeService({"movie/603": MOVIE})
        cache = {}
        tmdb.Tmdb(service, cache, DAY).details({(False, 603), (False, 9)})
        again = tmdb.Tmdb(service, json.loads(json.dumps(cache)), DAY + 11).details({(False, 603), (False, 9)})
        self.assertEqual((again[(False, 603)]["votes"], again[(False, 9)], len(service.asked)), (25000, None, 2))
        tmdb.Tmdb(service, cache, DAY + 14).details({(False, 603)})
        self.assertEqual(len(service.asked), 3)

    def test_the_whole_cache_does_not_age_in_one_day(self):
        """Засеянный одним днём кэш иначе раз в две недели требовал бы все тринадцать тысяч ответов разом."""
        ages = {tmdb.fresh_days((False, n)) for n in range(1, 200)}
        self.assertEqual((min(ages), max(ages)), (8, 14))

    def test_what_was_answered_survives_the_failure(self):
        service = FakeService({"movie/603": MOVIE, "movie/604": net.Silent("TMDB: 500")}, failure="TMDB: 500")
        cache = {}
        with self.assertRaises(net.Silent):
            tmdb.Tmdb(service, cache, DAY, threads=1).details({(False, 603), (False, 604)})
        self.assertIn("m603", cache)

    def test_one_title_without_an_answer(self):
        """О нём — прошлые сведения, а не было их — «не знаем», и завтра спросим снова; остальные не страдают."""
        broken = net.Silent("TMDB: 500")
        service = FakeService({"movie/603": broken, "movie/604": broken, "movie/605": MOVIE})
        cache = {"m603": [DAY - 20, {"votes": 7}]}
        got = tmdb.Tmdb(service, cache, DAY).details({(False, 603), (False, 604), (False, 605)})
        self.assertEqual((got[(False, 603)], got[(False, 604)], got[(False, 605)]["votes"]), ({"votes": 7}, None, 25000))
        self.assertNotIn("m604", cache)

    def test_one_find_without_an_answer(self):
        service = FakeService({"find/tt0000001": net.Silent("TMDB: 500"), "find/tt0000002": {"movie_results": []}})
        self.assertEqual(tmdb.Tmdb(service, {}, DAY).find_all([1, 2]), [None, {"movie_results": []}])

    def test_collections_need_every_answer(self):
        """Иначе человек прочёл бы, что номера нет в TMDB."""
        with self.assertRaises(net.Silent):
            tmdb.Tmdb(FakeService({"movie/603": net.Silent("TMDB: 500")}), {}, DAY).named({(False, 603)})

    def test_forgets_the_unused(self):
        cache = {"m1": [DAY - 60, None], "m2": [DAY - 3, None]}
        tmdb.Tmdb(FakeService({}), cache, DAY).forget_old()
        self.assertEqual(list(cache), ["m2"])

    def test_find_keeps_the_order(self):
        service = FakeService({"find/tt0000007": {"movie_results": [{"id": 7}]}, "find/tt12345678": {"movie_results": [{"id": 8}]}})
        self.assertEqual([a and a["movie_results"][0]["id"] for a in tmdb.Tmdb(service, {}, DAY).find_all([12345678, 1, 7])], [8, None, 7])
        self.assertTrue(all("external_source=imdb_id" in url for url in service.asked))

    def test_votes(self):
        cache = {}
        service = FakeService({"movie/603": MOVIE})
        self.assertEqual(tmdb.Tmdb(service, cache, DAY).votes([603, 9]), {603: 25000})

    def test_names(self):
        service = FakeService({
            "movie/603": {**MOVIE, "alternative_titles": {"titles": [{"title": "Matriks"}]},
                          "translations": {"translations": [{"data": {"title": "Матриця"}}, {"data": {"title": ""}}]}},
            "tv/1396": {**SERIES, "alternative_titles": {"results": [{"title": "BrBa"}]},
                        "translations": {"translations": [{"data": {"name": "Пуститися берега"}}]}},
        })
        got = tmdb.Tmdb(service, {}, DAY).named({(False, 603), (True, 1396), (False, 9)})
        self.assertEqual(got[(False, 603)], {"names": ["The Matrix", "Матрица", "Matriks", "Матриця"], "date": "1999-03-31"})
        self.assertEqual(got[(True, 1396)]["names"], ["Breaking Bad", "Во все тяжкие", "BrBa", "Пуститися берега"])
        self.assertIsNone(got[(False, 9)])


if __name__ == "__main__":
    unittest.main()
