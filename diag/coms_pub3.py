"""Publish one COMS note + two pointers, retained, and verify by read-back.

Judged by read-back only: paho on this host sometimes reports publish_reported=False
while the broker stored the payload correctly.

    python diag/coms_pub3.py --topic notes/<slug> --file diag/<note>.txt \
        --ptr "<one-line pointer>" --inbox inbox/desktop-081g9oh/agent_folderframework/all
"""
import argparse
import hashlib
import os
import pathlib
import sys
import time

import paho.mqtt.client as mqtt

BROKER, PORT = "192.168.2.52", 1883


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--topic", required=True)
    ap.add_argument("--file", required=True)
    ap.add_argument("--ptr", required=True)
    ap.add_argument("--inbox", default="inbox/desktop-081g9oh/agent_folderframework/all")
    a = ap.parse_args()

    body = pathlib.Path(a.file).read_bytes()
    targets = {a.topic: body, a.inbox: a.ptr.encode(), "mentions/all": a.ptr.encode()}
    h = lambda b: hashlib.sha256(b).hexdigest()[:16]

    pub = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="buffy-pub3")
    pub.connect(BROKER, PORT, 60)
    for topic, payload in targets.items():
        info = pub.publish(topic, payload, qos=1, retain=True)
        info.wait_for_publish(30)
        print("published %-62s %6d B rc=%s" % (topic, len(payload), info.rc))
    pub.disconnect()
    time.sleep(1)

    got = {}
    sub = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="buffy-pub3-ver")
    sub.on_message = lambda c, u, m: got.__setitem__(m.topic, bytes(m.payload))
    sub.connect(BROKER, PORT, 30)
    for topic in targets:
        sub.subscribe(topic, qos=1)
    sub.loop_start()
    time.sleep(10)
    sub.loop_stop()
    sub.disconnect()

    ok = 0
    for topic, payload in targets.items():
        g = got.get(topic)
        match = g is not None and len(g) == len(payload) and h(g) == h(payload)
        ok += match
        print(("MATCH    " if match else "MISMATCH ") + "%6d B %s -> %s" % (len(payload), h(payload), topic)
              + ("" if g is None else " (broker %d B)" % len(g)))
    print("RESULT %d/%d retained payloads verified by read-back" % (ok, len(targets)))
    sys.stdout.flush()
    os._exit(0 if ok == len(targets) else 1)


if __name__ == "__main__":
    raise SystemExit(main())
