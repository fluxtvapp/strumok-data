import http.server
import threading
import unittest

from robot import net


class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.server.asked.append((self.path, dict(self.headers)))
        answers = self.server.answers.get(self.path, [404])
        code = answers.pop(0) if len(answers) > 1 else answers[0]
        body = b"" if isinstance(code, int) else code
        self.send_response(code if isinstance(code, int) else 200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


class NetTest(unittest.TestCase):
    def setUp(self):
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.asked, self.server.answers = [], {}
        threading.Thread(target=self.server.serve_forever, args=(0.01,), daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.base = f"http://127.0.0.1:{self.server.server_port}"
        self.slept = []

    def service(self, **kw):
        return net.Service("Проба", sleep=self.slept.append, **kw)

    def test_answer(self):
        self.server.answers["/a"] = [b"yes"]
        self.assertEqual(self.service(headers={"Accept": "text/csv"}).get(self.base + "/a"), b"yes")
        headers = self.server.asked[0][1]
        self.assertEqual((headers["User-Agent"], headers["Accept"]), (net.AGENT, "text/csv"))

    def test_absent_is_an_answer(self):
        service = self.service()
        self.assertIsNone(service.get(self.base + "/none"))
        self.server.answers["/a"] = [b"yes"]
        self.assertEqual(service.get(self.base + "/a"), b"yes")

    def test_tries_again_with_growing_pauses(self):
        self.server.answers["/a"] = [500, 429, b"yes"]
        self.assertEqual(self.service(tries=3).get(self.base + "/a"), b"yes")
        self.assertEqual(self.slept, [1, 2])

    def test_gave_up_once_is_not_asked_again(self):
        self.server.answers["/a"] = [500]
        service = self.service(tries=2)
        for _ in range(2):
            with self.assertRaises(net.Silent) as e:
                service.get(self.base + "/a")
            self.assertIn("Проба", str(e.exception))
        self.assertEqual(len(self.server.asked), 2)

    def test_one_bad_address_is_not_the_whole_service(self):
        """TMDB бывает не в силах ответить об одном тайтле — остальные тысячи от этого не зависят."""
        self.server.answers.update({"/a": [b"yes"], **{f"/bad{n}": [500] for n in range(5)}})
        service = self.service(tries=2, patience=3)
        for n in range(2):
            with self.assertRaises(net.Silent):
                service.get(self.base + f"/bad{n}")
        self.assertEqual(service.get(self.base + "/a"), b"yes")
        self.assertIsNone(service.failure)
        for n in range(2, 5):
            with self.assertRaises(net.Silent):
                service.get(self.base + f"/bad{n}")
        self.assertIn("500", service.failure)
        with self.assertRaises(net.Silent):
            service.get(self.base + "/a")

    def test_refusal_is_not_retried(self):
        self.server.answers["/a"] = [401]
        with self.assertRaises(net.Silent) as e:
            self.service(tries=4).get(self.base + "/a")
        self.assertIn("401", str(e.exception))
        self.assertEqual(len(self.server.asked), 1)

    def test_no_server(self):
        self.server.shutdown()
        self.server.server_close()
        with self.assertRaises(net.Silent):
            self.service(tries=1).get(self.base + "/a")

    def test_the_address_is_not_told(self):
        """Журнал задачи открыт всем, а в адресе бывает ключ."""
        self.server.answers["/a?key=secret"] = [500]
        with self.assertRaises(net.Silent) as e:
            self.service(tries=1).get(self.base + "/a?key=secret")
        self.assertNotIn("secret", str(e.exception))


if __name__ == "__main__":
    unittest.main()
