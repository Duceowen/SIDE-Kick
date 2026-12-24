"""Run slow work off the main thread and hand the result back to tkinter safely."""
import queue
import threading

from config import config  # type: ignore


def run_in_background(widget, work, done, poll_ms=200):
    """Call work() in a thread, then done(result, error) on the main thread. `error` is an exception or None."""
    results = queue.Queue()

    def _worker():
        try:
            results.put((work(), None))
        except Exception as e:
            results.put((None, e))

    def _poll():
        if getattr(config, 'shutting_down', False):
            return
        try:
            result, error = results.get_nowait()
        except queue.Empty:
            widget.after(poll_ms, _poll)
            return
        done(result, error)

    threading.Thread(target=_worker, daemon=True, name='Side-Kick worker').start()
    widget.after(poll_ms, _poll)
