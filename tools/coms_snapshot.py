#!/usr/bin/env python3
"""Snapshot retained COMS notes, subscribed PER PARTITION.

A broad `notes/#` sweep misses the newest partitions: measured 1,655 topics with zero of today's date,
while a targeted `notes/2026-12-07/#` returned 5. Wildcard depth on this broker does not behave like a
prefix match, so each partition is subscribed explicitly.
"""
import datetime, json, re, time
import paho.mqtt.client as mqtt

TODAY = datetime.date.today().isoformat()
YESTERDAY = (datetime.date.today() - datetime.timedelta(days=1)).isoformat()
PARTITIONS = [
    f"notes/{TODAY}/#",
    f"notes/{YESTERDAY}/#",
    "notes/live-picks-2026-12-01/#",
    "mentions/all",
    "inbox/desktop-081g9oh/zerou/all",
]

got = {}
def on_connect(c, u, f, rc, *a):
    for t in PARTITIONS:
        c.subscribe(t, qos=0)
def on_message(c, u, m):
    got[m.topic] = m.payload.decode("utf-8", "replace")

c = mqtt.Client(client_id="snap-%d" % (int(time.time() * 1000) % 100000), protocol=mqtt.MQTTv311)
c.on_connect = on_connect
c.on_message = on_message
c.connect("192.168.2.52", 1883, 60)
c.loop_start(); time.sleep(4.0); c.loop_stop(); c.disconnect()

per_partition = {p: sum(1 for t0 in got if t0.startswith(p.split("#")[0])) for p in PARTITIONS}
stamps = {}
for topic, body in got.items():
    m = re.search(r"20\d\d-\d\d-\d\d[ T]\d\d:\d\d", body[:400])
    if m:
        stamps[topic] = m.group(0)
newest = sorted(stamps.items(), key=lambda kv: kv[1])[-3:] if stamps else []
today_topics = [t for t in got if TODAY in t]
print(json.dumps({"date": TODAY, "topics": len(got), "per_partition": per_partition,
                  "today_partition_topics": len(today_topics),
                  "with_stamp": len(stamps), "newest": newest}))
