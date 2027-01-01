import gzip
import unittest

from robot import net, sources

LINKS = "link,group,kind,id,class\nhttp://w/P179,http://w/Q1,http://w/P4947,603,\n"


class Fake:
    name = "Проба"

    def __init__(self, answer):
        self.answer, self.asked = answer, []

    def get(self, url):
        self.asked.append(url)
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


class WikidataTest(unittest.TestCase):
    def test_first_that_answers(self):
        first, second = Fake(net.Silent("раз: HTTP 500")), Fake(LINKS.encode())
        self.assertEqual(sources.links([first, second]), LINKS)
        self.assertIn("query=", second.asked[0])

    def test_torn_answer_is_no_answer(self):
        self.assertEqual(sources.links([Fake((LINKS + "http://w/P179,http").encode()), Fake(LINKS.encode())]), LINKS)
        for bad in (b"", None, LINKS.splitlines(True)[0].encode(), "link,\xff".encode("latin-1")):
            with self.assertRaises(net.Silent, msg=bad):
                sources.links([Fake(bad)])

    def test_nobody(self):
        with self.assertRaises(net.Silent) as e:
            sources.links([Fake(net.Silent("раз: HTTP 500")), Fake(net.Silent("два: HTTP 429"))])
        self.assertEqual(str(e.exception), "раз: HTTP 500; два: HTTP 429")


class ImdbTest(unittest.TestCase):
    def imdb(self, text):
        self.service = Fake(gzip.compress(text.encode()))
        return sources.Imdb(self.service)

    def test_ratings_are_taken_once(self):
        imdb = self.imdb("tconst\taverageRating\tnumVotes\ntt0000007\t5.7\t2100\ntt12345678\t8.1\t99\n")
        self.assertEqual(imdb.ratings(), {7: (5.7, 2100), 12345678: (8.1, 99)})
        imdb.ratings()
        self.assertEqual(len(self.service.asked), 1)

    def test_episodes(self):
        imdb = self.imdb("tconst\tparentTconst\tseasonNumber\tepisodeNumber\ntt0000007\ttt1\t1\t1\ntt0000008\ttt1\t1\t2\n")
        self.assertEqual(imdb.episodes_among({7, 9}), {7})

    def test_nobody_to_look_for(self):
        imdb = self.imdb("")
        self.assertEqual(imdb.episodes_among(set()), set())
        self.assertEqual(self.service.asked, [])

    def test_basics(self):
        row = "tt0000007\tmovie\tA\tA\t0\t2000\t\\N\t90\tDrama"
        self.assertEqual(list(self.imdb("tconst\ttitleType\n" + row + "\n").basics()), [row.split("\t")])

    def test_broken_or_empty(self):
        for answer in (b"<html>", None, gzip.compress(b"tconst\taverageRating\tnumVotes\ntt0000007\t5.7\t2100\n")[:-9], gzip.compress(b"tconst\n")):
            with self.assertRaises(net.Silent, msg=answer):
                sources.Imdb(Fake(answer)).ratings()


if __name__ == "__main__":
    unittest.main()
