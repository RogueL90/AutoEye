"""Finalize FFmpeg if its Python owner disappears and closes the control pipe.

Run as a helper with trusted subprocess argument arrays, never a shell string.
The parent receives FFmpeg progress on stdout and controls shutdown with stdin.
"""

import subprocess
import sys
import threading


def main(args):
    process = subprocess.Popen(
        args, stdin=subprocess.PIPE, stdout=sys.stdout.buffer, stderr=sys.stderr.buffer
    )

    def control():
        # q or EOF both mean finalize. EOF also occurs after an abrupt parent exit.
        sys.stdin.buffer.readline()
        if process.poll() is None:
            try:
                process.stdin.write(b"q\n")
                process.stdin.flush()
                process.wait(timeout=7)
            except (OSError, subprocess.TimeoutExpired):
                if process.poll() is None:
                    process.kill()

    threading.Thread(target=control, daemon=True).start()
    code = process.wait()
    process.stdin.close()
    return code


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
