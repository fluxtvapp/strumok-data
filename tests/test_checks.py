import unittest

from robot import checks


def groups(count, size=2, start=0):
    return [[c for i in range(size) for c in (start + g * 100 + i + 1, 10)] for g in range(count)]


class FranchiseStopTest(unittest.TestCase):
    def test_lost_groups(self):
        old = groups(100)
        self.assertEqual(checks.franchises(old, old[5:]), None)
        self.assertIn("групп", checks.franchises(old, old[6:]))

    def test_lost_titles(self):
        old = groups(10, size=10)
        less = [g[:-2] for g in old[:5]] + old[5:]
        self.assertIn("изменилось", checks.franchises(old, less))
        big = groups(99) + [[c for i in range(20) for c in (90000 + i, 10)]]
        self.assertIn("тайтлов", checks.franchises(big, big[:-1]))

    def test_changed_groups(self):
        old = groups(100, size=3)
        grown = [g + [7_000_000 + i, 5] for i, g in enumerate(old)]
        self.assertEqual(checks.franchises(old, grown[:10] + old[10:]), None)
        self.assertIn("изменилось", checks.franchises(old, grown[:11] + old[11:]))

    def test_new_day_is_not_a_change(self):
        old = groups(10)
        self.assertEqual(checks.franchises(old, [[g[0], 11, g[2], 12] for g in old]), None)

    def test_too_many_new_groups(self):
        """Отсев не сработал или в Wikidata прошла массовая правка: прежние группы на месте, а чужих — тысячи."""
        self.assertEqual(checks.franchises(groups(100), groups(110)), None)
        self.assertIn("новых", checks.franchises(groups(100), groups(111)))

    def test_first_run(self):
        self.assertEqual(checks.franchises(None, groups(1)), None)
        self.assertIn("пусто", checks.franchises(None, []))


class TitlesStopTest(unittest.TestCase):
    def part(self, count):
        return {"genres": [], "movies": [x for i in range(count) for x in (i, i, 0, 0)], "series": []}

    def test_limits(self):
        self.assertEqual(checks.titles(self.part(10), self.part(10)), None)
        self.assertIn("меньше", checks.titles(self.part(10), self.part(9)))
        self.assertEqual(checks.titles(self.part(10), self.part(5010)), None)
        self.assertIn("прибавилось", checks.titles(self.part(10), self.part(5011)))
        self.assertEqual(checks.titles(None, self.part(5000)), None)
        self.assertEqual(checks.titles(None, self.part(0)), None)


class ListsStopTest(unittest.TestCase):
    def test_limits(self):
        old = {"top_movies": list(range(250)), "gems_28": list(range(60))}
        self.assertEqual(checks.lists(old, {**old, "gems_28": list(range(48))}), None)
        self.assertIn("gems_28", checks.lists(old, {**old, "gems_28": list(range(47))}))
        self.assertEqual(checks.lists(old, {**old, "gems_28": list(range(20, 80))}), None)
        self.assertIn("сменил", checks.lists(old, {**old, "gems_28": list(range(21, 81))}))
        self.assertIn("top_movies", checks.lists(old, {"gems_28": old["gems_28"]}))
        self.assertEqual(checks.lists(None, old), None)
        self.assertEqual(checks.lists({}, old), None)

    def test_new_list_is_fine(self):
        self.assertEqual(checks.lists({"a": [1]}, {"a": [1], "b": [2]}), None)


if __name__ == "__main__":
    unittest.main()
