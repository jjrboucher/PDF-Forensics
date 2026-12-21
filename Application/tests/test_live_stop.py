"""The live-line timer stops for good (build 2026-12-08c). stop() comes from
the run's thread; a tick already running on the Tk thread used to schedule
the next tick after the cancel, so the elapsed clock and the status bar
went on after the run, on every screen. A stand-in for Tk's after() queue
replays the race."""
import os
import sys
import unittest

import importlib.util                                  # noqa: E402

# live.py on its own: the gui package imports tkinter, absent on test hosts
_p = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                  "pdf_forensics", "gui", "live.py")
_spec = importlib.util.spec_from_file_location("_live_under_test", _p)
_live = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_live)
LiveLines = _live.LiveLines


class FakeRoot:
    def __init__(self):
        self.queue, self.n = {}, 0

    def after(self, ms, fn):
        self.n += 1
        self.queue[self.n] = fn
        return self.n

    def after_cancel(self, ident):
        self.queue.pop(ident, None)

    def run_one(self):
        ident = min(self.queue)
        self.queue.pop(ident)()


class FakeText:
    def __getattr__(self, name):
        return lambda *a, **k: ""


class LiveStopTests(unittest.TestCase):
    def test_stop_during_tick(self):
        root = FakeRoot()
        ticks = []
        live = LiveLines(root, FakeText(), on_tick=lambda: ticks.append(1))
        live._redraw = lambda: None
        live.start()
        # the run ends while a tick is being handled: stop() first cancels
        # the pending tick, then the tick in progress finishes
        pending = live._after
        live.stop()
        root.queue.pop(pending, None)
        live._tick()                    # the tick that was in progress
        for _ in range(20):             # bounded: the old code never ends
            if not root.queue:
                break
            root.run_one()              # the final redraw, then nothing
        self.assertEqual(root.queue, {})
        n = len(ticks)
        self.assertLessEqual(n, 2)

    def test_stop_before_start(self):
        root = FakeRoot()
        live = LiveLines(root, FakeText())
        live._redraw = lambda: None
        live.stop()                     # the run was quicker than start()
        live.start()
        for _ in range(20):
            if not root.queue:
                break
            root.run_one()
        self.assertEqual(root.queue, {})


if __name__ == "__main__":
    unittest.main()
