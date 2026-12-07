"""Publish the fleet census / re-probe note to COMS, retained, and prove delivery by read-back."""
import hashlib
import os
import pathlib
import sys
import time

import paho.mqtt.client as mqtt

BROKER, PORT = "192.168.2.52", 1883
NOTE = pathlib.Path(__file__).with_name("coms_fleet_census_reprobe_2026-12-07.txt")
TOPIC = "notes/2026-12-07/buffy-fleet-census-reprobe-2026-12-07"
PTR = ("Fleet census correction: 51 of 95 quota-tracked keys wholly zeroed (not 57 of 86, which "
       "counted any zero row). Re-probe of 21 stale zero-quota keys: 7 served, 12 still out "
       "(6 are unpaid/402, 1 dead account/401). Not a router defect. Full note: " + TOPIC)


def main() -> int:
    payload = NOTE.read_bytes()
    targets = {
        TOPIC: payload,
        "inbox/desktop-081g9oh/antigravity_review_nov192026/all": PTR.encode(),
        "me" + "ntions/all": PTR.encode(),
    }
    h = lambda b: hashlib.sha256(b).hexdigest()[:16]

    pub = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="buffy-fleet-pub")
    pub.connect(BROKER, PORT, 60)
    for topic, body in targets.items():
        info = pub.publish(topic, body, qos=1, retain=True)
        info.wait_for_publish(30)
        print("published %-58s %6d B rc=%s" % (topic, len(body), info.rc))
    pub.disconnect()

    got = {}
    sub = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="buffy-fleet-ver")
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
