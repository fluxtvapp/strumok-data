import json
import os
import tempfile
import unittest

from robot import catalog_file, net, update
from tests import keys

DAY = 20_820  # 2027-01-01
NOW = DAY * 86400 + 3600

GROUP = [[603, 10681, 604, 12187], [1396 * -1, 13898, 60059 * -1, 16474], *([n, 1, n + 1, 2] for n in range(20, 36, 2))]
OLD = {
    "franchises": GROUP,
    "titles": {"genres": [18], "movies": [900, 9000, 1, 2026], "series": []},
    "lists": {"top_movies": [1, 2, 3, 4, 5]},
    "collections": [],
}
NEW = {
    "franchises": GROUP + [[-10, 1, -11, 2]],
    "titles": {"genres": [18], "movies": [900, 9000, 1, 2026, 901, 9001, 1, 2026], "series": []},
    "lists": {"top_movies": [1, 2, 3, 4, 6]},
    "collections": [{"id": "a"}],
}


class UpdateTest(unittest.TestCase):
    """Сборка частей проверена у самих частей; здесь — что делает робот с их ответами."""

    def setUp(self):
        self.private, self.public = keys.make()
        self.box = tempfile.TemporaryDirectory()
        self.addCleanup(self.box.cleanup)
        self.path = os.path.join(self.box.name, "catalog.bin")
        self.put(OLD)
        self.made = {name: (lambda previous, report, value=value: value) for name, value in NEW.items()}

    def put(self, parts, serial=NOW - 86400):
        with open(self.path, "wb") as f:
            f.write(catalog_file.seal(parts, serial, self.private))

    def run_robot(self, accept=(), restore=None, now=NOW, held=()):
        report = update.run(self.path, self.made, self.private, self.public, now, accept=accept, restore=restore, held=held)
        with open(self.path, "rb") as f:
            self.serial, self.parts = catalog_file.open_file(f.read(), self.public)
        return report

    def breaks(self, name, error):
        def maker(previous, report):
            raise error
        self.made[name] = maker

    def test_everything_new(self):
        report = self.run_robot()
        self.assertEqual((self.serial, self.parts), (NOW, NEW))
        self.assertTrue(report.changed)
        self.assertEqual(report.problems, [])

    def test_the_same_file_is_not_touched(self):
        self.made = {name: (lambda previous, report: previous) for name in NEW}
        report = self.run_robot()
        self.assertEqual(self.serial, NOW - 86400)
        self.assertFalse(report.changed)

    def test_silent_service_keeps_its_part(self):
        self.breaks("franchises", net.Silent("Wikidata не отвечает: HTTP 500"))
        report = self.run_robot()
        self.assertEqual(self.parts, {**NEW, "franchises": OLD["franchises"]})
        self.assertIn("Wikidata не отвечает: HTTP 500", report.problems[0])

    def test_error_in_the_file_of_people(self):
        self.breaks("collections", ValueError("oscar-2027: даты не складываются"))
        report = self.run_robot()
        self.assertEqual(self.parts["collections"], [])
        self.assertIn("oscar-2027: даты не складываются", report.problems[0])

    def test_unexpected_error_keeps_its_part_too(self):
        self.breaks("titles", KeyError("id"))
        report = self.run_robot()
        self.assertEqual(self.parts, {**NEW, "titles": OLD["titles"]})
        self.assertIn("KeyError", report.problems[0])

    def test_stop(self):
        self.made["franchises"] = lambda previous, report: [GROUP[0]]
        report = self.run_robot()
        self.assertEqual(self.parts, {**NEW, "franchises": OLD["franchises"]})
        self.assertIn("accept", report.problems[0])
        self.assertIn("franchises", report.problems[0])

    def test_accept_only_the_named(self):
        self.made["franchises"] = lambda previous, report: [GROUP[0]]
        self.made["titles"] = lambda previous, report: {"genres": [], "movies": [], "series": []}
        report = self.run_robot(accept=("franchises",))
        self.assertEqual((self.parts["franchises"], self.parts["titles"]), ([GROUP[0]], OLD["titles"]))
        self.assertEqual(len(report.problems), 1)

    def test_accept_does_not_publish_the_empty(self):
        self.made["franchises"] = lambda previous, report: []
        self.run_robot(accept=("franchises",))
        self.assertEqual(self.parts["franchises"], OLD["franchises"])

    def test_restore(self):
        """Прошлое содержимое — с новым номером: иначе телевизоры его не возьмут. Подборки — нынешние: их правят люди."""
        good = {**OLD, "franchises": [GROUP[0]], "collections": [{"id": "old"}]}
        self.breaks("franchises", AssertionError("собирать не должен"))
        report = self.run_robot(restore=good)
        self.assertEqual((self.serial, self.parts), (NOW, {**good, "collections": NEW["collections"]}))
        self.assertEqual(report.held, {"franchises", "titles", "lists"})

    def test_restored_stays_until_accepted(self):
        """Источник ещё отдаёт то же самое: собрать части ночью заново — вернуть мусор, от которого ушли."""
        held = self.run_robot(restore=OLD).held
        report = self.run_robot(now=NOW + 86400, held=held)
        self.assertEqual(self.parts, {**OLD, "collections": NEW["collections"]})
        self.assertEqual(report.held, held)
        self.assertIn("`franchises,lists,titles`", report.problems[0])
        report = self.run_robot(now=NOW + 2 * 86400, held=held, accept=("franchises",))
        self.assertEqual(self.parts, {**NEW, "titles": OLD["titles"], "lists": OLD["lists"]})
        self.assertEqual(report.held, {"titles", "lists"})
        report = self.run_robot(now=NOW + 3 * 86400, held=report.held, accept=("titles", "lists"))
        self.assertEqual((self.parts, report.held, report.problems), (NEW, set(), []))

    def test_first_run(self):
        os.remove(self.path)
        self.run_robot()
        self.assertEqual(self.parts, NEW)

    def test_broken_published_file_is_not_the_base(self):
        """Испорченный файл за прошлое не взять: «стоп» сравнивать не с чем — собирать обязан человек через restore."""
        with open(self.path, "wb") as f:
            f.write(b"broken")
        with self.assertRaises(catalog_file.BadFile):
            update.run(self.path, self.made, self.private, self.public, NOW)

    def test_restore_over_the_broken(self):
        with open(self.path, "wb") as f:
            f.write(b"broken")
        self.run_robot(restore=OLD)
        self.assertEqual(self.parts["franchises"], GROUP)

    def test_serial_always_grows(self):
        self.put(OLD, serial=NOW + 50)
        self.run_robot()
        self.assertEqual(self.serial, NOW + 51)

    def test_word_of_the_part_reaches_the_report(self):
        def maker(previous, report):
            report.problem("новая группа Q1 из 40 частей ждёт")
            return NEW["franchises"]
        self.made["franchises"] = maker
        report = self.run_robot()
        self.assertEqual(self.parts, NEW)
        self.assertEqual(report.problems, ["новая группа Q1 из 40 частей ждёт"])
        self.assertIn("новая группа Q1 из 40 частей ждёт", report.text())

    def test_not_this_time(self):
        self.made["lists"] = lambda previous, report: None
        report = self.run_robot()
        self.assertEqual(self.parts["lists"], OLD["lists"])
        self.assertEqual((report.taken, report.problems), ({"franchises", "titles", "collections"}, []))

    def test_stopped_part_is_not_taken(self):
        self.made["lists"] = lambda previous, report: {"top_movies": [9]}
        self.assertNotIn("lists", self.run_robot().taken)
        self.assertIn("lists", self.run_robot(accept=("lists",)).taken)

    def test_titles_moved_into_the_base(self):
        """База приложения пополнилась — добавка законно стала короче."""
        from functools import partial
        from robot import checks
        self.made["titles"] = lambda previous, report: {"genres": [], "movies": [], "series": []}
        update.run(self.path, self.made, self.private, self.public, NOW, guards={**update.GUARDS, "titles": partial(checks.titles, base={900})})
        with open(self.path, "rb") as f:
            self.assertEqual(catalog_file.open_file(f.read(), self.public)[1]["titles"]["movies"], [])


class HeldTest(unittest.TestCase):
    def test_written_and_read(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "held.json")
            self.assertEqual(update.read_held(path), set())
            update.write_held(path, {"titles", "lists"})
            self.assertEqual(update.read_held(path), {"titles", "lists"})


class WeeklyTest(unittest.TestCase):
    def test_once_a_week(self):
        make = lambda: {"top_movies": [9]}
        self.assertIsNone(update.weekly(DAY - 6, DAY, make)(OLD["lists"], None))
        self.assertEqual(update.weekly(DAY - 7, DAY, make)(OLD["lists"], None), make())

    def test_absent_are_made_at_once(self):
        self.assertEqual(update.weekly(DAY - 1, DAY, lambda: {"top_movies": [9]})(None, None), {"top_movies": [9]})


if __name__ == "__main__":
    unittest.main()
