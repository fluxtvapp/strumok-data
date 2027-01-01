import json
import os
import tempfile
import unittest

from robot import state


class StateTest(unittest.TestCase):
    def setUp(self):
        box = tempfile.TemporaryDirectory()
        self.addCleanup(box.cleanup)
        self.path = os.path.join(box.name, "state")

    def test_survives(self):
        saved = state.State(tmdb={"m603": [1, {"votes": 5}]}, misses={7: 20000}, lists_day=19999)
        state.save(self.path, saved)
        self.assertEqual(state.load(self.path), saved)

    def test_nothing_yet(self):
        self.assertEqual(state.load(self.path), state.State({}, {}, 0))

    def test_broken_is_started_anew(self):
        """Это только память, чтобы не спрашивать лишнего: без неё работа дольше, но верна."""
        os.makedirs(self.path)
        with open(os.path.join(self.path, state.FILE), "wb") as f:
            f.write(b"oops")
        self.assertEqual(state.load(self.path), state.State({}, {}, 0))


if __name__ == "__main__":
    unittest.main()
