"""List every retained COMS topic, filter, and optionally dump a body.

Read-only: publishes nothing.

    python diag/coms_scan.py                     # list everything
    python diag/coms_scan.py --grep freebuff     # list matching topics only
    python diag/coms_scan.py --dump notes/freebuff-crosscheck-20261214
"""
import argparse
import sys
import time

import paho.mqtt.client as mqtt

BROKER, PORT = "192.168.2.52", 1883


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--grep", default=None)
    ap.add_argument("--dump", default=None)
    ap.add_argument("--wait", type=float, default=12.0)
    ap.add_argument("--max", type=int, default=400)
    a = ap.parse_args()

    got = {}

    def on_message(c, u, m):
        got[m.topic] = bytes(m.payload)

    c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="buffy-coms-scan")
    c.on_message = on_message
    c.connect(BROKER, PORT, 60)
    c.subscribe("#", qos=0)
    c.loop_start()
    time.sleep(a.wait)
    c.loop_stop()
    c.disconnect()

    print("retained topics: %d" % len(got))
    rows = sorted(got.items())
    if a.grep:
        rows = [(t, b) for t, b in rows if a.grep.lower() in t.lower()
                or a.grep.lower() in b[:4000].decode("utf-8", "replace").lower()]
    for topic, body in rows[: a.max]:
        head = body.decode("utf-8", "replace").replace("\r", "").split("\n")[0][:110]
        print("%-72s %7d B  %s" % (topic, len(body), head))

    if a.dump:
        body = got.get(a.dump)
        if body is None:
            print("\nNO SUCH TOPIC: %s" % a.dump)
            return 2
        print("\n===== %s (%d B) =====\n%s" % (a.dump, len(body),
                                               body.decode("utf-8", "replace")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
