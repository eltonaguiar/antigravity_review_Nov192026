import sys, time, paho.mqtt.client as mqtt
pat = sys.argv[1]
msgs = {}
def on_c(c,u,f,rc): c.subscribe(pat, qos=1)
def on_m(c,u,m): msgs[m.topic] = m.payload.decode('utf-8','replace')
c = mqtt.Client()
c.on_connect=on_c; c.on_message=on_m
c.connect('192.168.2.52',1883,30)
c.loop_start(); time.sleep(6); c.loop_stop()
for t in sorted(msgs):
    print('='*70); print('TOPIC:',t); print(msgs[t][:3000])
