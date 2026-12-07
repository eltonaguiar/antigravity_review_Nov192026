#!/usr/bin/env python3
"""Snapshot the retained COMS notes: how many topics, and which are newest by embedded timestamp.

Run with the venv interpreter (paho-mqtt lives there). Prints one JSON line.
"""
import json, re, time
import paho.mqtt.client as mqtt

got = {}
def on_connect(c, u, f, rc, *a):
    c.subscribe("notes/#", qos=0)
def on_message(c, u, m):
    got[m.topic] = m.payload.decode("utf-8", "replace")

c = mqtt.Client(client_id="snap-%d" % (int(time.time() * 1000) % 100000), protocol=mqtt.MQTTv311)
c.on_connect = on_connect
c.on_message = on_message
c.connect("192.168.2.52", 1883, 60)
c.loop_start(); time.sleep(3.5); c.loop_stop(); c.disconnect()

stamps = {}
for topic, body in got.items():
    m = re.search(r"20\d\d-\d\d-\d\d[ T]\d\d:\d\d", body[:400])
    if m:
        stamps[topic] = m.group(0)
newest = sorted(stamps.items(), key=lambda kv: kv[1])[-3:] if stamps else []
print(json.dumps({"topics": len(got), "with_stamp": len(stamps), "newest": newest}))
