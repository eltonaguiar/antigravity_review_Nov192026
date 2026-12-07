"""Publish one note + two pointers to COMS, retained, and verify by subscriber read-back.

  python diag/coms_pub_note.py --topic notes/2026-12-07/<slug> --file diag/<note>.txt \
      --ptr "<one-line pointer>" [--inbox inbox/desktop-081g9oh/antigravity_review_nov192026/all]
"""
import argparse
import hashlib
import os
import pathlib
import sys
import time
import datetime

import paho.mqtt.client as mqtt

BROKER, PORT = "192.168.2.52", 1883


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--topic", required=True)
    ap.add_argument("--file", required=True)
    ap.add_argument("--ptr", required=True)
    ap.add_argument("--inbox", default="inbox/desktop-081g9oh/antigravity_review_nov192026/all")
    a = ap.parse_args()

    payload = pathlib.Path(a.file).read_bytes()
        # per-seat subtopic (shared singleton moved to seat-scoped topic)
    seat_topic = f"ments/{a.inbox.split("/")[1]}/{datetime.date.today().isoformat()}"
    targets = {a.topic: payload, a.inbox: a.ptr.encode()}
    # also publish a pointer on the shared mentions/all that names the seat topic
    targets["mentions/all"] = f"pointer-to-{seat_topic}".encode()
    h = lambda b: hashlib.sha256(b).hexdigest()[:16]

    pub = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="buffy-note-pub")
    pub.connect(BROKER, PORT, 60)
    for topic, body in targets.items():
        info = pub.publish(topic, body, qos=1, retain=True)
        info.wait_for_publish(30)
        print("published %-58s %6d B rc=%s" % (topic, len(body), info.rc))
    pub.disconnect()

    got = {}
    sub = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="buffy-note-ver")
    sub.on_message = lambda c, u, m: got.__setitem__(m.topic, bytes(m.payload))
    sub.connect(BROKER, PORT, 10)
    for topic in targets:
        sub.subscribe(topic)
    sub.loop_start()
    time.sleep(8)
    sub.loop_stop()
    sub.disconnect()

    ok = 0
    for topic, body in targets.items():
        g = got.get(topic)
        match = g is not None and h(g) == h(body) and len(g) == len(body)
        ok += match
        print(("MATCH    " if match else "MISMATCH ") + "%6d B %s -> %s" % (len(body), h(body), topic)
              + ("" if g is None else " (broker %d B)" % len(g)))
    print("RESULT %d/%d retained payloads verified by read-back" % (ok, len(targets)))
    sys.stdout.flush()
    os._exit(0 if ok == len(targets) else 1)


if __name__ == "__main__":
    raise SystemExit(main())
