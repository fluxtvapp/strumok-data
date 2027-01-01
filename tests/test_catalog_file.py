import unittest

from robot import catalog_file as cf
from tests import keys

PRIVATE, PUBLIC = keys.make()
PARTS = {
    "franchises": [[872585, 19560, -1396, 13899]],
    "titles": {"genres": [28, 12], "movies": [15398776, 872585, 3, 2023], "series": []},
    "lists": {"top_movies": [278, 238]},
    "collections": [],
}


class CatalogFileTest(unittest.TestCase):
    def test_round_trip(self):
        sealed = cf.seal(PARTS, 1798800000, PRIVATE)
        self.assertEqual(sealed[:4], b"SCD1")
        self.assertEqual(cf.open_file(sealed, PUBLIC), (1798800000, PARTS))

    def test_same_content_gives_same_bytes_before_the_signature(self):
        """Иначе «без изменений» было бы не узнать, а файл менялся бы каждую ночь."""
        first, second = (cf.seal(PARTS, 5, PRIVATE) for _ in range(2))
        self.assertEqual(first[:-1 - first[-1]], second[:-1 - second[-1]])

    def test_foreign_and_cut_files_are_refused(self):
        sealed = cf.seal(PARTS, 5, PRIVATE)
        other = cf.seal(PARTS, 5, keys.make()[0])
        changed = sealed[:30] + bytes([sealed[30] ^ 1]) + sealed[31:]
        for bad in (other, changed, sealed[:-1], sealed[:3], b"", b"SRM1" + sealed[4:]):
            with self.assertRaises(cf.BadFile):
                cf.open_file(bad, PUBLIC)

    def test_absent_part_stays_absent(self):
        parts = {k: v for k, v in PARTS.items() if k != "lists"}
        self.assertEqual(cf.open_file(cf.seal(parts, 5, PRIVATE), PUBLIC)[1], parts)

    def test_limits_of_the_app(self):
        with self.assertRaises(cf.BadFile):
            cf.seal({"lists": {"x": list(range(1_500_000))}}, 5, PRIVATE)


if __name__ == "__main__":
    unittest.main()
