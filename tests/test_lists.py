import unittest

from robot import lists


def basics(*rows):
    """tconst, вид, взрослое, жанры — как строки title.basics."""
    return [[f"tt{t:07d}", kind, "", "", adult, "", "", "", genres] for t, kind, adult, genres in rows]


class ListsTest(unittest.TestCase):
    def test_top_order_is_the_weighted_rating(self):
        """Оценка 9,5 при 25 тысячах голосов уступает 9,3 при трёх миллионах."""
        rows = basics((1, "movie", "0", "Drama"), (2, "movie", "0", "Drama"), (3, "movie", "0", "Drama"), (4, "tvSeries", "0", "Drama"))
        ratings = {1: (9.5, 25_000), 2: (9.3, 3_000_000), 3: (6.0, 900_000), 4: (9.0, 60_000)}
        made = lists.build(rows, ratings, {1: 11, 2: 12, 3: 13}, {4: 14}, lambda ids: {})
        self.assertEqual(made["top_movies"], [12, 11, 13])
        self.assertEqual(made["top_series"], [14])

    def test_who_is_not_taken(self):
        rows = basics((1, "movie", "0", "Drama"), (2, "movie", "1", "Drama"), (3, "short", "0", "Drama"), (4, "movie", "0", "Drama"),
                      (5, "tvSeries", "0", ""), (6, "movie", "0", "Drama"))
        ratings = {1: (9.0, 24_999), 2: (9.0, 90_000), 3: (9.0, 90_000), 4: (9.0, 90_000), 5: (9.0, 49_999), 6: (8.0, 25_000)}
        made = lists.build(rows, ratings, {1: 11, 2: 12, 3: 13, 6: 16}, {5: 15}, lambda ids: {})
        self.assertEqual((made["top_movies"], made["top_series"]), ([16], []))

    def test_top_is_250_long(self):
        rows = basics(*((n, "movie", "0", "Drama") for n in range(1, 301)))
        made = lists.build(rows, {n: (8.0, 30_000 + n) for n in range(1, 301)}, {n: n for n in range(1, 301)}, {}, lambda ids: {})
        self.assertEqual(len(made["top_movies"]), 250)

    def test_gems(self):
        rows = basics((1, "movie", "0", "Drama,Music"), (2, "movie", "0", "Drama"), (3, "movie", "0", "Drama"), (4, "movie", "0", "Musical"),
                      (5, "movie", "0", "Drama"), (6, "movie", "0", "Drama"), (7, "movie", "0", "Drama"), (8, "tvSeries", "0", "Drama"))
        ratings = {1: (7.3, 10_000), 2: (7.2, 20_000), 3: (8.0, 9_999), 4: (8.5, 24_000), 5: (8.1, 100_000), 6: (8.2, 20_000), 7: (7.9, 24_999),
                   8: (8.0, 20_000)}
        asked = []

        def votes(ids):
            asked.extend(ids)
            return {11: 500, 14: 9000, 16: 499, 17: 501}

        made = lists.build(rows, ratings, {n: 10 + n for n in range(1, 8)}, {8: 18}, votes)
        self.assertEqual(sorted(asked), [11, 14, 16, 17])  # лишних вопросов к TMDB нет; 15 — в «Топ-250»
        self.assertEqual(made["gems_18"], [17, 11])
        self.assertEqual(made["gems_10402"], [14, 11])
        self.assertEqual(made["top_movies"], [15])

    def test_gems_are_sixty_long(self):
        rows = basics(*((n, "movie", "0", "War") for n in range(1, 91)))
        made = lists.build(rows, {n: (8.0, 20_000) for n in range(1, 91)}, {n: n for n in range(1, 91)}, {}, lambda ids: {n: 600 for n in ids})
        self.assertEqual(len(made["gems_10752"]), 60)


if __name__ == "__main__":
    unittest.main()
