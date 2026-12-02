import sys, os, re, json, shutil, tempfile, subprocess, threading, queue, time
from pathlib import Path
if len(sys.argv)>2 and sys.argv[1]=='--worker':
    sys.stdout = open(sys.argv[2], 'w', encoding='utf-8', buffering=1)
    sys.stderr = sys.stdout
    wait_ready = float(sys.argv[3])
    sys.argv=sys.argv[4:]
    try:
        if sys.argv[0]=='esptool':
            import esptool
            esptool.main()
        else:
            if wait_ready:
                from mpremote.transport_serial import SerialTransport
                original_enter = SerialTransport.enter_raw_repl
                def enter_after_boot(self, *args, **kwargs):
                    time.sleep(wait_ready)
                    kwargs['timeout_overall'] = 45
                    return original_enter(self, *args, **kwargs)
                SerialTransport.enter_raw_repl = enter_after_boot
            from mpremote.main import main
            raise SystemExit(main())
    except Exception:
        import traceback
        traceback.print_exc(file=sys.stderr)
        raise SystemExit(1)
    raise SystemExit

import tkinter as tk
from tkinter import ttk, filedialog, messagebox, scrolledtext
from serial.tools import list_ports
BASE=Path(sys.executable if getattr(sys,'frozen',False) else __file__).resolve().parent
SETTINGS=BASE/'loader_settings.json'
PIN_MAP={'D1':5,'D2':4,'D3':0,'D4':2,'D5':14,'D6':12,'D7':13,'D8':15}
GPIO_TO_D={str(gpio):name for name,gpio in PIN_MAP.items()}
PIN_KEYS=('PIN_DHT','PIN_TRIG','PIN_ECHO','PIN_SERVO','PIN_LED','PIN_BUTTON')
def display_pin(value):
    value=str(value).upper()
    return GPIO_TO_D.get(value,value)

DEFAULTS={'PIN_DHT':'D5','PIN_TRIG':'D6','PIN_ECHO':'D7','PIN_SERVO':'D1','PIN_LED':'D2','PIN_BUTTON':'D3','ANGLE_CLOSED':'0','ANGLE_OPEN':'90','OBSTACLE_CM':'10'}
LABELS={'PIN_DHT':'DHT11 DATA','PIN_TRIG':'HC-SR04 TRIG','PIN_ECHO':'HC-SR04 ECHO','PIN_SERVO':'Серво сигнал','PIN_LED':'Светодиод','PIN_BUTTON':'Кнопка','ANGLE_CLOSED':'Угол закрытия','ANGLE_OPEN':'Угол открытия','OBSTACLE_CM':'Порог, см'}
class App:
 def __init__(self,root):
    self.root=root; root.title('ESP8266 — загрузчик лабораторной 4'); root.geometry('950x790'); root.minsize(800,650)
    self.q=queue.Queue(); self.busy=False; self.saved={}
    try: self.saved=json.loads(SETTINGS.read_text(encoding='utf-8'))
    except (OSError,ValueError): pass
    self.project=tk.StringVar(value=str(BASE if self.saved.get('project', '.') == '.' else self.saved['project'])); self.port=tk.StringVar(); self.ssid=tk.StringVar(); self.password=tk.StringVar(); self.firmware=tk.StringVar(); self.vals={k:tk.StringVar(value=str(self.saved.get(k,v))) for k,v in DEFAULTS.items()}
    outer=ttk.Frame(root,padding=10); outer.pack(fill='both',expand=True)
    f=ttk.LabelFrame(outer,text='1. Проект и плата',padding=8); f.pack(fill='x')
    ttk.Label(f,text='Папка проекта').grid(row=0,column=0,sticky='w'); ttk.Entry(f,textvariable=self.project).grid(row=0,column=1,sticky='ew',padx=5); ttk.Button(f,text='Выбрать...',command=self.choose).grid(row=0,column=2)
    ttk.Label(f,text='COM-порт').grid(row=1,column=0,sticky='w'); self.ports=ttk.Combobox(f,textvariable=self.port); self.ports.grid(row=1,column=1,sticky='ew',padx=5,pady=4); ttk.Button(f,text='Обновить',command=self.refresh).grid(row=1,column=2)
    ttk.Label(f,text='Прошивка .bin').grid(row=2,column=0,sticky='w'); self.fwbox=ttk.Combobox(f,textvariable=self.firmware); self.fwbox.grid(row=2,column=1,sticky='ew',padx=5); ttk.Button(f,text='Обзор...',command=self.choose_fw).grid(row=2,column=2); f.columnconfigure(1,weight=1)
    g=ttk.LabelFrame(outer,text='2. Настройки, записываемые на плату',padding=8); g.pack(fill='x',pady=6)
    ttk.Label(g,text='Wi-Fi SSID').grid(row=0,column=0,sticky='w'); ttk.Entry(g,textvariable=self.ssid,width=22).grid(row=0,column=1,sticky='ew'); ttk.Label(g,text='Пароль').grid(row=0,column=2,padx=5); ttk.Entry(g,textvariable=self.password,width=22).grid(row=0,column=3,sticky='ew')
    for i,(key,label) in enumerate(LABELS.items()):
        row=1+i//3; col=(i%3)*2; ttk.Label(g,text=label).grid(row=row,column=col,sticky='w',pady=3,padx=(0,4))
        field = ttk.Combobox(g,textvariable=self.vals[key],values=list(PIN_MAP),state='readonly',width=7) if key in PIN_KEYS else ttk.Entry(g,textvariable=self.vals[key],width=9)
        field.grid(row=row,column=col+1,sticky='w',padx=(0,12))
    ttk.Label(g,text='Пины указаны по маркировке D на платах NodeMCU / Wemos D1 mini.').grid(row=5,column=0,columnspan=6,sticky='w')
    ttk.Label(g,text='D3, D4 и D8 влияют на запуск платы. Схема подключения — в README.md.').grid(row=6,column=0,columnspan=6,sticky='w')
    a=ttk.Frame(outer); a.pack(fill='x',pady=4)
    for label,cb in [('Проверить порт',lambda:self.start('check')),('Загрузить файлы',lambda:self.start('upload')),('Прошить и загрузить',lambda:self.start('flash')),('Показать IP',lambda:self.start('ip')),('Сохранить настройки',self.save),('Открыть README',self.readme)]: ttk.Button(a,text=label,command=cb).pack(side='left',padx=2)
    ttk.Label(outer,text='Журнал: перед работой закройте Thonny и другие программы, использующие порт.').pack(anchor='w')
    self.log=scrolledtext.ScrolledText(outer,height=15,wrap='word',state='disabled');self.log.pack(fill='both',expand=True)
    self.refresh(); self.load_project();
    for key in DEFAULTS:
      if key in self.saved: self.vals[key].set(display_pin(self.saved[key]) if key in PIN_KEYS else str(self.saved[key]))
    root.after(100,self.poll)
 def msg(self,text): self.q.put(str(text)+'\n')
 def poll(self):
    try:
      while True:
       text=self.q.get_nowait()
       if text=='__DONE__': self.busy=False; continue
       self.log.configure(state='normal');self.log.insert('end',text);self.log.see('end');self.log.configure(state='disabled')
    except queue.Empty: pass
    self.root.after(100,self.poll)
 def refresh(self):
    ports=list(list_ports.comports()); self.ports['values']=[x.device for x in ports]
    if ports and self.port.get() not in [x.device for x in ports]: self.port.set(ports[0].device)
    self.msg('Порты: '+(', '.join(x.device+' — '+x.description for x in ports) or 'не найдены'))
 def choose(self):
    v=filedialog.askdirectory(initialdir=self.project.get() if Path(self.project.get()).is_dir() else str(BASE))
    if v: self.project.set(v); self.load_project()
 def choose_fw(self):
    v=filedialog.askopenfilename(initialdir=self.project.get(),filetypes=[('Прошивка','*.bin'),('Все файлы','*.*')])
    if v:self.firmware.set(v)
 def load_project(self):
    p=Path(self.project.get()); bins=list(p.glob('*.bin'));self.fwbox['values']=[x.name for x in bins];self.firmware.set(bins[0].name if bins else '')
    try:
      b=(p/'boot.py').read_text(encoding='utf-8-sig');m=(p/'main.py').read_text(encoding='utf-8-sig')
      import ast
      for key,var in [('SSID',self.ssid),('PASSWORD',self.password)]:
        match=re.search(r'^'+key+r'\s*=\s*(.+)$',b,re.M)
        if match: var.set(ast.literal_eval(match.group(1).split('  #')[0].strip()))
      for key,var in self.vals.items():
        match=re.search(r'^'+key+r'\s*=\s*(\d+)',m,re.M)
        if match: var.set(display_pin(match.group(1)) if key in PIN_KEYS else match.group(1))
      self.msg('Проект прочитан: '+str(p))
    except Exception as e:self.msg('Не удалось прочитать проект: '+str(e))
 def save(self):
    try:
      # Относительный путь сохраняется только если выбранная папка рядом с программой.
      p=Path(self.project.get()).resolve(); project='.' if p==BASE else str(p)
      SETTINGS.write_text(json.dumps({'project':project,**{k:v.get() for k,v in self.vals.items()}},ensure_ascii=False,indent=2),encoding='utf-8')
      self.msg('Настройки сохранены рядом с программой; пароль Wi-Fi отдельно не сохранялся.')
    except Exception as e:messagebox.showerror('Ошибка',str(e))
 def readme(self):
    p=Path(self.project.get())/'README.md'
    if p.exists():os.startfile(str(p))
    else:messagebox.showerror('Ошибка','README.md не найден в выбранной папке.')
 def start(self,action):
    if self.busy: messagebox.showwarning('Подождите','Предыдущая операция ещё выполняется.');return
    port=self.port.get().strip().upper(); p=Path(self.project.get()).resolve()
    if not re.fullmatch(r'COM\d+',port):messagebox.showerror('Ошибка','Выберите COM-порт, например COM3.');return
    try:
      cfg={k:(PIN_MAP[v.get()] if k in PIN_KEYS else int(v.get())) for k,v in self.vals.items()}
      pins=[cfg[x] for x in PIN_KEYS]
      if len(set(pins))!=len(pins): raise ValueError('Для каждого устройства выберите отдельный D-пин.')
      if not all(0<=cfg[x]<=180 for x in ['ANGLE_CLOSED','ANGLE_OPEN']) or not 1<=cfg['OBSTACLE_CM']<=400: raise ValueError('Углы: 0–180; порог: 1–400 см.')
      if action in ('upload','flash'):
       for name in ['boot.py','main.py','utils.py','micropyserver.py']:
        if not (p/name).is_file():raise ValueError('В папке проекта отсутствует '+name)
       for key in cfg:
        if not re.search(r'^'+key+r'\s*=\s*\d+', (p/'main.py').read_text(encoding='utf-8-sig'),re.M):raise ValueError('В main.py отсутствует настройка '+key)
      fw=Path(self.firmware.get());fw=fw if fw.is_absolute() else p/fw
      if action=='flash' and (not fw.is_file() or fw.suffix.lower()!='.bin'):raise ValueError('Выберите файл прошивки .bin.')
    except Exception as e:messagebox.showerror('Проверьте настройки',str(e));return
    if action=='flash' and not messagebox.askyesno('Внимание','Флеш-память платы будет полностью стёрта. Продолжить?'):return
    ssid=self.ssid.get();password=self.password.get();self.busy=True
    threading.Thread(target=self.worker,args=(action,port,p,fw,cfg,ssid,password),daemon=True).start()
 def command(self,*args,wait_ready=0):
    attempts = 3 if args[0] == 'mpremote' else 1
    for attempt in range(attempts):
     with tempfile.TemporaryDirectory() as td:
      log_path=str(Path(td)/'worker.log')
      cmd=([sys.executable] if getattr(sys,'frozen',False) else [sys.executable,__file__])+['--worker',log_path,str(wait_ready)]+list(args)
      env=os.environ.copy();env['PYTHONIOENCODING']='utf-8';env['PYTHONUTF8']='1'
      try:
       run=subprocess.run(cmd,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,env=env,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),timeout=80 if args[0] == 'mpremote' else None)
      except subprocess.TimeoutExpired:
       raise RuntimeError('Плата не ответила за 80 секунд. Закройте загрузчик, отключите плату от USB, затем подключите снова. Для диагностики проверьте вывод платы в Thonny или Serial Monitor.')
      output=Path(log_path).read_text(encoding='utf-8',errors='replace') if Path(log_path).exists() else ''
      if output: self.msg(output)
     if not run.returncode: return
     if 'could not enter raw repl' in output.lower() and attempt+1 < attempts:
      self.msg('Плата пока не ответила на запрос MicroPython. Повторная попытка через 4 секунды...')
      time.sleep(4)
      continue
     if 'could not enter raw repl' in output.lower():
      raise RuntimeError('MicroPython не ответил. Отключите плату от USB, отсоедините внешние провода (особенно D3), подключите снова, подождите 20 секунд и нажмите «Загрузить файлы». Закройте Serial Monitor и Thonny.')
     raise RuntimeError('Команда завершилась с ошибкой '+str(run.returncode))
 def worker(self,action,port,p,fw,cfg,ssid,password):
  try:
   self.msg('Операция: '+action+'; порт '+port)
   if action in ('check','flash'):self.command('esptool','--chip','esp8266','--port',port,'flash-id')
   if action=='flash':
    self.command('esptool','--chip','esp8266','--port',port,'erase-flash')
    self.command('esptool','--chip','esp8266','--port',port,'--baud','460800','write-flash','--flash-size','detect','0',str(fw))
    self.msg('Ожидание запуска MicroPython после прошивки (10 секунд)...')
    time.sleep(10)
   if action in ('upload','flash'):
    with tempfile.TemporaryDirectory() as temp:
     t=Path(temp);boot=(p/'boot.py').read_text(encoding='utf-8-sig');main=(p/'main.py').read_text(encoding='utf-8-sig')
     for key,val in [('SSID',ssid),('PASSWORD',password)]:
      boot,n=re.subn(r'^'+key+r'\s*=.*$',lambda m:key+' = '+repr(val),boot,count=1,flags=re.M)
      if not n:raise ValueError('В boot.py отсутствует '+key)
     for key,val in cfg.items(): main=re.sub(r'^('+key+r'\s*=\s*)\d+',lambda m:m.group(1)+str(val),main,count=1,flags=re.M)
     (t/'boot.py').write_text(boot,encoding='utf-8');(t/'main.py').write_text(main,encoding='utf-8')
     for f in ['micropyserver.py','utils.py']:shutil.copy2(p/f,t/f)
     for f in ['boot.py','main.py','micropyserver.py','utils.py']:
      if f == 'boot.py': self.msg('Ожидание запуска платы и подключения Wi-Fi — до 25 секунд...')
      self.msg('Загрузка '+f+' ...');self.command('mpremote','connect',port,'resume','fs','cp',str(t/f),':'+f,wait_ready=25 if f == 'boot.py' else 1)
     self.command('mpremote','connect',port,'reset')
    self.msg('Готово. Для получения адреса дождитесь подключения и нажмите «Показать IP».')
   if action=='ip':
    self.msg('Ожидание запуска платы и подключения Wi-Fi — до 25 секунд...')
    self.command('mpremote','connect',port,'resume','exec','import network; w=network.WLAN(network.STA_IF); print("Connected:", w.isconnected(), "IP:", w.ifconfig()[0])',wait_ready=25)
    self.command('mpremote','connect',port,'reset')
    self.msg('Плата перезапущена; веб-сервер снова запустится после подключения к Wi-Fi.')
   if action=='check': self.msg('Порт и чип ответили. Проверка не подтверждает работоспособность датчиков.')
  except Exception as e:self.msg('ОШИБКА: '+str(e)+'\nПроверьте порт, кабель, драйвер и что порт не занят другой программой.')
  finally:self.q.put('__DONE__')
if __name__=='__main__':
 root=tk.Tk();App(root);root.mainloop()
