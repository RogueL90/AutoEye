"""Small process-lock adapter for the demo's Windows and Unix hosts."""

import os
import time


def exclusive(file, *, blocking=True):
    if os.name != "nt":
        import fcntl

        fcntl.flock(file, fcntl.LOCK_EX | (0 if blocking else fcntl.LOCK_NB))
        return
    import msvcrt

    file.seek(0, 2)
    if file.tell() == 0:
        file.write("\0")
        file.flush()
    while True:
        try:
            file.seek(0)
            msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
            return
        except OSError as exc:
            if not blocking:
                raise BlockingIOError("Another process owns this lock") from exc
            time.sleep(0.05)
