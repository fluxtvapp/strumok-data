import unittest

from robot import home_rows


def item(number, name=None, kind="movie"):
    return {kind: number, "name": name or f"Film {number}"}


def collection(**kw):
    base = {"id": "oscar-2027", "from": "2027-03-01", "until": "2027-03-31", "place": "top",
            "title": {"uk": "«Оскар» 2027", "ru": "«Оскар» 2027", "en": "Oscars 2027"},
            "items": [item(n) for n in range(1, 9)]}
    base.update(kw)
    return {k: v for k, v in base.items() if v is not None}


class HomeRowsTest(unittest.TestCase):
    def setUp(self):
        self.details = {(False, n): {"names": [f"Film {n}", "Фильм"], "date": "2020-01-01"} for n in range(1, 40)}
        self.details[(True, 1396)] = {"names": ["Breaking Bad", "Во все тяжкие"], "date": "2008-01-20"}

    def check(self, *collections, today="2027-02-01"):
        return home_rows.build({"collections": list(collections)}, lambda titles: {t: self.details.get(t) for t in titles}, today)

    def refused(self, *collections, today="2027-02-01"):
        with self.assertRaises(ValueError) as e:
            self.check(*collections, today=today)
        return str(e.exception)

    def test_good(self):
        made = self.check(collection(items=[item(n) for n in range(1, 8)] + [item(1396, "Во все тяжкие", "series")], replacesSeasonal=True))
        self.assertEqual(made, [{"id": "oscar-2027", "from": "2027-03-01", "until": "2027-03-31", "place": "top",
                                 "title": {"uk": "«Оскар» 2027", "ru": "«Оскар» 2027", "en": "Oscars 2027"},
                                 "items": [1, 2, 3, 4, 5, 6, 7, -1396], "replacesSeasonal": True}])
        self.assertEqual(self.check(), [])

    def test_every_year(self):
        made = self.check(collection(**{"from": "12-15", "until": "01-07", "place": "catalog"}))
        self.assertEqual((made[0]["from"], made[0]["until"]), ("12-15", "01-07"))

    def test_fields(self):
        self.assertIn("plase", self.refused(collection(plase="top")))
        self.assertIn("items", self.refused(collection(items=None)))
        self.assertIn("items", self.refused({**collection(), "items": "1"}))
        self.assertIn("note", self.refused(collection(items=[{**item(n), "note": 1} for n in range(1, 9)])))
        self.assertIn("replacesSeasonal", self.refused(collection(replacesSeasonal="yes")))
        for bad in ([], {"collections": {}}, {"collections": [], "more": 1}, {"collections": [1]}):
            with self.assertRaises(ValueError):
                home_rows.build(bad, lambda titles: {}, "2027-02-01")

    def test_dates(self):
        for start, end in (("2027-02-30", "2027-03-31"), ("1 марта", "2027-03-31"), ("2027-04-01", "2027-03-31"), ("03-01", "2027-03-31"),
                           ("2-1", "3-1")):
            self.assertIn("дат", self.refused(collection(**{"from": start, "until": end})), (start, end))

    def test_place_and_repeated_id(self):
        self.assertIn("bottom", self.refused(collection(place="bottom")))
        self.assertIn("дважды", self.refused(collection(), collection()))
        self.assertIn("id", self.refused(collection(id="Оскар 2027")))
        self.assertIn("id", self.refused(collection(id=2027)))

    def test_titles(self):
        self.assertIn("en", self.refused(collection(title={"uk": "А", "ru": "А"})))
        self.assertIn("de", self.refused(collection(title={"uk": "А", "ru": "А", "en": "A", "de": "A"})))
        self.assertIn("ru", self.refused(collection(title={"uk": "А", "ru": " ", "en": "A"})))
        self.assertEqual(len(self.check(collection(title={"uk": "А" * 60, "ru": "А", "en": "A"}))), 1)
        self.assertIn("60", self.refused(collection(title={"uk": "А" * 61, "ru": "А", "en": "A"})))

    def test_count(self):
        self.assertIn("8", self.refused(collection(items=[item(n) for n in range(1, 8)])))
        self.assertEqual(len(self.check(collection(items=[item(n) for n in range(1, 31)]))[0]["items"]), 30)
        self.assertIn("30", self.refused(collection(items=[item(n) for n in range(1, 32)])))
        self.assertIn("дважды", self.refused(collection(items=[item(1)] + [item(n) for n in range(1, 9)])))

    def test_number_and_name(self):
        self.assertIn("99", self.refused(collection(items=[item(n) for n in range(1, 9)] + [item(99)])))
        self.assertIn("Film 3", self.refused(collection(items=[item(n) for n in range(1, 9) if n != 3] + [item(3, "Oppenheimer")])))
        self.assertEqual(len(self.check(collection(items=[item(n, " фильм ") for n in range(1, 9)]))), 1)
        self.assertIn("name", self.refused(collection(items=[{"movie": n} for n in range(1, 9)])))

    def test_released_by_the_start(self):
        self.details[(False, 8)]["date"] = "2027-03-02"
        self.assertIn("выш", self.refused(collection()))
        self.details[(False, 8)]["date"] = "2027-03-01"
        self.assertEqual(len(self.check(collection())), 1)
        self.details[(False, 8)]["date"] = ""
        self.assertIn("выш", self.refused(collection()))

    def test_yearly_start_is_the_nearest(self):
        """15 декабря считается от ближайшего: к нему фильм ноября уже вышел, а к нынешнему дню — нет."""
        self.details[(False, 8)]["date"] = "2027-11-20"
        yearly = collection(**{"from": "12-15", "until": "01-07"})
        self.assertEqual(len(self.check(yearly)), 1)
        self.assertIn("выш", self.refused(yearly, today="2027-01-03"))  # уже идёт: считаем от сегодня


if __name__ == "__main__":
    unittest.main()
