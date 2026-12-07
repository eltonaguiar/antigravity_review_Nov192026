"""Read retained COMS messages on this seat's inbox/mentions/notes topics.

Subscribes, waits for retained delivery, prints topic + size + first lines.
Read-only: publishes nothing.
"""
import sys
import time

import paho.mqtt.client as mqtt

BROKER, PORT = "192.168.2.52", 1883
TOPICS = [
    "inbox/desktop-081g9oh/#",
    "mentions/#",
    "notes/2026-12-07/#",
]
WAIT = 10


def main() -> int:
    got = {}

    def on_message(c, u, m):
        got[m.topic] = bytes(m.payload)

    c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="buffy-inbox-check")
    c.on_message = on_message
    c.connect(BROKER, PORT, 30)
    for t in TOPICS:
        c.subscribe(t)
    c.loop_start()
    time.sleep(WAIT)
    c.loop_stop()
    c.disconnect()

    print("retained topics:", len(got))
    for topic in sorted(got):
        body = got[topic]
        head = body.decode("utf-8", "replace").replace("\r", "").split("\n")[:6]
        print("\n== %s (%d B) ==" % (topic, len(body)))
        for line in head:
            print("   " + line[:180])
    return 0


if __name__ == "__main__":
    sys.exit(main())
