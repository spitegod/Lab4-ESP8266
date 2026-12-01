import sys, types, pathlib, time, socket, threading, urllib.request, json
p=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(p))
class Pin:
 IN=0; OUT=1; PULL_UP=2
 def __init__(self,num,*args):self.num=num;self.v=1 if num==0 else 0
 def value(self,*v):
  if v:self.v=v[0]
  return self.v
class PWM:
 def __init__(self,*args,**kw):self.value=None
 def duty(self,v):self.value=v
machine=types.ModuleType('machine');machine.Pin=Pin;machine.PWM=PWM
sensor={'distance':30,'fail':False}
def pulse(*args):
 if sensor['fail']:return -1
 return round(sensor['distance']*58)
machine.time_pulse_us=pulse;sys.modules['machine']=machine
class DHT:
 def __init__(self,*a):pass
 def measure(self):pass
 def temperature(self):return 24
 def humidity(self):return 43
dht=types.ModuleType('dht');dht.DHT11=DHT;sys.modules['dht']=dht
time.ticks_ms=lambda:int(time.monotonic()*1000);time.ticks_diff=lambda a,b:a-b;time.sleep_ms=lambda x:time.sleep(x/1000);time.sleep_us=lambda x:time.sleep(x/1000000)
code=(p/'main.py').read_text(encoding='utf-8').rsplit('\nrun()',1)[0];ns={};exec(compile(code,'main.py','exec'),ns)
s=socket.socket();s.bind(('127.0.0.1',0));port=s.getsockname()[1];s.close();ns['server']._host='127.0.0.1';ns['server']._port=port
threading.Thread(target=ns['run'],daemon=True).start();time.sleep(.4)
base=f'http://127.0.0.1:{port}'
def status():
 with urllib.request.urlopen(base+'/status',timeout=3) as r:return json.load(r)
def get(path):
 with urllib.request.urlopen(base+path,timeout=3) as r:return r.read()
def wait(pred):
 deadline=time.time()+3
 while time.time()<deadline:
  if pred():return
  time.sleep(.05)
 raise AssertionError('condition timed out')
assert b'html' in get('/')
ns['button'].value(0); time.sleep(.12); ns['button'].value(1); wait(lambda:status()['window']=='open'); get('/window/close')
get('/window/open');assert status()['window']=='open'
sensor['distance']=5;wait(lambda:status()['window']=='closed');assert status()['auto_close']==1
get('/window/open');assert status()['window']=='closed';assert status()['last_event']=='open_blocked:http'
sensor['distance']=30;get('/window/open');assert status()['window']=='open'
sensor['fail']=True;wait(lambda:status()['window']=='closed');assert status()['distance_cm'] is None
sensor['fail']=False;sensor['distance']=30
ns['button'].value(0);wait(lambda:status()['window']=='open')
sensor['distance']=5;wait(lambda:status()['window']=='closed');sensor['distance']=30;time.sleep(.8);assert status()['window']=='closed'
ns['button'].value(1);time.sleep(.4);ns['button'].value(0);wait(lambda:status()['window']=='open')
slow=socket.create_connection(('127.0.0.1',port));sensor['distance']=5;wait(lambda:status()['window']=='closed');slow.close()
st=status();assert st['temperature']==24 and st['humidity']==43
print('PASS: HTTP root/status/redirects, obstacle close, failed sensor, button debounce, held button, slow client timeout, DHT.')
