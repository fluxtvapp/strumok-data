import unittest

from robot import franchises as fr

TODAY = "2026-12-27"


def title(**kw):
    base = {"type": "", "status": "", "genres": [18], "date": "2020-01-01", "minutes": 100, "votes": 500, "adult": False, "names": []}
    return {**base, **kw}


class KeepTest(unittest.TestCase):
    def test_game_of_thrones(self):
        self.assertTrue(fr.keep(True, title(type="Scripted", minutes=0, votes=28433), TODAY))
        self.assertFalse(fr.keep(True, title(type="Talk Show", genres=[10767], votes=8), TODAY))
        self.assertFalse(fr.keep(False, title(genres=[99], minutes=113, votes=360), TODAY))
        self.assertTrue(fr.keep(False, title(date="2029-05-31", minutes=0, votes=0), TODAY))

    def test_length(self):
        self.assertFalse(fr.keep(False, title(minutes=39), TODAY))
        self.assertTrue(fr.keep(False, title(minutes=40), TODAY))
        self.assertFalse(fr.keep(False, title(minutes=0), TODAY))
        self.assertFalse(fr.keep(True, title(minutes=14), TODAY))
        self.assertTrue(fr.keep(True, title(minutes=15), TODAY))

    def test_votes(self):
        self.assertFalse(fr.keep(False, title(votes=9), TODAY))
        self.assertTrue(fr.keep(False, title(votes=10), TODAY))

    def test_unknown_adult_canceled(self):
        self.assertFalse(fr.keep(False, None, TODAY))
        self.assertFalse(fr.keep(False, title(adult=True), TODAY))
        self.assertFalse(fr.keep(False, title(status="Canceled", date=""), TODAY))


class GroupsTest(unittest.TestCase):
    def test_answer_cut_by_server_timeout(self):
        """Обрыв на полуслове и след ошибки Java — при ответе 200."""
        text = "link,group,kind,id,class\np/P179,e/Q1,p/P4947,27205,\n"
        self.assertTrue(fr.whole(text))
        self.assertFalse(fr.whole(text + "p/P179,e/Q2,p/P49"))
        self.assertFalse(fr.whole(text + "java.util.concurrent.TimeoutException\n\tat java.lang.Thread.run(Thread.java:750)\n"))

    def test_known_first_and_no_doubles(self):
        details = {(False, 1): title(votes=20), (True, 1): title(votes=90), (False, 2): None}
        groups = {("P179", "Q1"): {(False, 1), (True, 1), (False, 2)}, ("P8345", "Q2"): {(False, 1), (True, 1)},
                  ("P179", "Q3"): {(False, 1), (False, 2)}}
        self.assertEqual(fr.clean(groups, details, TODAY), [(("P179", "Q1"), [(True, 1), (False, 1)])])

    def test_series_catalog_is_dropped_franchise_is_not(self):
        titles = {(False, n) for n in range(1, 22)}
        details = {t: title() for t in titles}
        self.assertEqual(fr.clean({("P179", "Q1"): titles}, details, TODAY), [])
        self.assertEqual(len(fr.clean({("P8345", "Q1"): titles}, details, TODAY)), 1)
        self.assertEqual(len(fr.clean({("P179", "Q1"): titles - {(False, 1)}}, details, TODAY)), 1)

    def test_lists_of_articles_are_not_series(self):
        prop, entity = "http://www.wikidata.org/prop/direct/", "http://www.wikidata.org/entity/"
        rows = [("P179", "Q1", "P4947", "27205", "Q13406463"), ("P179", "Q2", "P4983", "1399", "Q24856"),
                ("P8345", "Q1", "P4983", "1399", "Q13406463"), ("P179", "Q2", "P4947", "мусор", "")]
        text = "link,group,kind,id,class\n" + "".join(
            f"{prop}{link},{entity}{group},{prop}{kind},{number},{entity + c if c else ''}\n"
            for link, group, kind, number, c in rows)
        self.assertEqual(fr.read_groups(text), {("P179", "Q2"): {(True, 1399)}, ("P8345", "Q1"): {(True, 1399)}})

    def test_pack(self):
        self.assertEqual(
            fr.pack([[(True, 1399), (False, 11), (False, 12)]],
                    {(True, 1399): title(date="2011-04-17"), (False, 11): title(date="1969-05-25"), (False, 12): title(date="")}),
            [[-1399, 15081, 11, 0, 12, -1]],
        )


class RulesTest(unittest.TestCase):
    GROUPS = {("P179", "Q1"): {(False, 1), (False, 2)}, ("P8345", "Q1"): {(False, 1), (False, 3)}, ("P179", "Q2"): {(True, 5), (True, 6)}}

    def rules(self, *rules):
        return fr.read_rules({"rules": list(rules)})

    def test_drop_add_remove(self):
        rules = self.rules({"group": "Q2", "drop": True, "note": "пример"},
                           {"group": "Q1", "add": [{"series": 9}], "remove": [{"movie": 2}]})
        self.assertEqual(fr.apply_rules(self.GROUPS, rules),
                         {("P179", "Q1"): {(False, 1), (True, 9)}, ("P8345", "Q1"): {(False, 1), (False, 3), (True, 9)}})

    def test_mistakes(self):
        for bad in ({"group": "Q1", "dorp": True}, {"group": "1", "drop": True}, {"drop": True}, {"group": "Q1"},
                    {"group": "Q1", "add": [{"film": 1}]}, {"group": "Q1", "add": [{"movie": "1"}]}, {"group": "Q1", "drop": 1}, "Q1"):
            with self.assertRaises(ValueError):
                self.rules(bad)
        for bad in ({}, {"rules": {}}, {"rules": [], "more": 1}, []):
            with self.assertRaises(ValueError):
                fr.read_rules(bad)

    def test_big_new_group_waits(self):
        big = [(False, n) for n in range(1, 22)]
        cleaned = [(("P8345", "Q7"), big), (("P8345", "Q8"), big[:20])]
        kept, waiting = fr.hold_big(cleaned, previous=[], allowed=set())
        self.assertEqual([label[1] for label, _ in kept], ["Q8"])
        self.assertEqual([label[1] for label, _ in waiting], ["Q7"])
        self.assertEqual(fr.hold_big(cleaned, [], {"Q7"}), (cleaned, []))

    def test_known_group_may_grow_past_twenty(self):
        big = [(False, n) for n in range(1, 22)]
        known = [[c for _, n in big[:11] for c in (n, 10)]]
        self.assertEqual(fr.hold_big([(("P8345", "Q7"), big)], known, set())[1], [])
        half_less = [[c for _, n in big[:10] for c in (n, 10)]]
        self.assertEqual(len(fr.hold_big([(("P8345", "Q7"), big)], half_less, set())[1]), 1)


class ControlTest(unittest.TestCase):
    def test_lost_neighbour(self):
        self.assertTrue(fr.broken([[(True, 1399)]]))
        whole = [list(group) for group in fr.CONTROL]
        self.assertEqual(fr.broken(whole), None)


if __name__ == "__main__":
    unittest.main()
