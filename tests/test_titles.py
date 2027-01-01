import unittest

from robot import titles


def found(kind, number, genres=(28,), date="2026-11-20"):
    key = "release_date" if kind == "movie" else "first_air_date"
    return {f"{kind}_results": [{"id": number, "genre_ids": list(genres), key: date}]}


class TitlesTest(unittest.TestCase):
    def setUp(self):
        self.asked = []
        self.answers = {}
        self.base = titles.Base({1: 100, 2: 200}, {3: 100})

    def find(self, tconsts):
        self.asked += tconsts
        return [self.answers.get(tconst, {}) for tconst in tconsts]

    def build(self, votes, previous=None, episodes=(), misses=None, day=20_000):
        misses = {} if misses is None else misses
        part = titles.build(self.base, previous, votes, lambda among: set(episodes) & among, misses, self.find, day)
        return part, misses

    def test_new_title(self):
        self.answers = {10: found("movie", 500, (28, 12)), 11: found("tv", 500, (), "")}
        part, _ = self.build({1: 5000, 10: 150, 11: 300})
        self.assertEqual(part, {"genres": [12, 28], "movies": [10, 500, 3, 2026], "series": [11, 500, 0, 0]})
        self.assertEqual(self.asked, [11, 10])  # известные — первыми

    def test_known_are_not_asked(self):
        previous = {"genres": [28], "movies": [10, 500, 1, 2026], "series": []}
        part, _ = self.build({1: 5000, 3: 100, 10: 150}, previous)
        self.assertEqual(self.asked, [])
        self.assertEqual(part, previous)

    def test_few_votes_and_episodes_are_skipped(self):
        self.build({10: 99, 11: 100, 12: 5000}, episodes=[12])
        self.assertEqual(self.asked, [11])

    def test_miss_is_remembered_for_thirty_days(self):
        _, misses = self.build({10: 150}, day=100)
        self.assertEqual(misses, {10: 100})
        self.build({10: 150}, misses=misses, day=129)
        self.assertEqual(self.asked, [10])
        self.answers = {10: found("movie", 500)}
        part, misses = self.build({10: 150}, misses=misses, day=130)
        self.assertEqual(part["movies"][:2], [10, 500])
        self.assertEqual(misses, {})

    def test_no_answer_is_not_a_miss(self):
        self.answers = {10: None, 11: found("movie", 500)}
        part, misses = self.build({10: 150, 11: 900})
        self.assertEqual((part["movies"][:2], misses), ([11, 500], {}))

    def test_taken_tmdb_number_is_a_miss(self):
        """Двум номерам IMDb один номер TMDB не отдать: поиск в приложении так не работает."""
        self.answers = {10: found("movie", 100), 11: found("movie", 500), 12: found("movie", 500), 13: found("tv", 200)}
        part, misses = self.build({10: 150, 11: 900, 12: 800, 13: 700})
        self.assertEqual(part["movies"][:2], [11, 500])
        self.assertEqual(len(part["movies"]), 4)
        self.assertEqual(part["series"][:2], [13, 200])
        self.assertEqual(sorted(misses), [10, 12])

    def test_genre_table_is_rebuilt(self):
        previous = {"genres": [18], "movies": [10, 500, 1, 2026], "series": []}
        self.answers = {11: found("movie", 501, (12, 18))}
        part, _ = self.build({10: 150, 11: 150}, previous)
        self.assertEqual(part, {"genres": [12, 18], "movies": [10, 500, 2, 2026, 11, 501, 3, 2026], "series": []})

    def test_base_replaced(self):
        """Вошедшее в новую базу из добавки уходит."""
        self.base = titles.Base({1: 100, 2: 200, 10: 500}, {3: 100})
        previous = {"genres": [28], "movies": [10, 500, 1, 2026, 11, 501, 1, 2026], "series": []}
        self.assertEqual(self.build({}, previous)[0]["movies"], [11, 501, 1, 2026])


if __name__ == "__main__":
    unittest.main()
