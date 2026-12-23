"""Start everything at once: the web server, two workers and the sender. Ctrl+C stops it all."""
import argparse
import signal
import socket
import subprocess
import sys
import time

from common import PROJECT

PORT = 5054


def start(script, *options):
    return subprocess.Popen([sys.executable, str(PROJECT / script)] + list(options))


def is_open(port):
    with socket.socket() as tester:
        return tester.connect_ex(("127.0.0.1", port)) == 0


def stop(number, frame):
    raise KeyboardInterrupt


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--per-second", type=int, default=1000, help="how fast to send events")
    parser.add_argument("--no-sender", action="store_true", help="open the dashboard without sending")
    options = parser.parse_args()
    if is_open(PORT):
        raise SystemExit("Something is already running on port " + str(PORT))

    # Closing the terminal window should stop the other programs too.
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGHUP, stop)

    programs = [start("app.py")]
    try:
        while not is_open(PORT):
            if programs[0].poll() is not None:
                raise SystemExit("The web server stopped. Read the message above.")
            time.sleep(0.1)
        programs.append(start("worker.py"))
        programs.append(start("worker.py"))
        if not options.no_sender:
            programs.append(start("sender.py", "--per-second", str(options.per_second)))
        print("Open http://127.0.0.1:" + str(PORT) + "  (Ctrl+C to stop)")
        programs[0].wait()
    except KeyboardInterrupt:
        pass
    finally:
        for program in programs:
            program.terminate()


if __name__ == "__main__":
    main()
