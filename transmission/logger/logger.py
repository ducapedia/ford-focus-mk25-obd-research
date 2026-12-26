#!/usr/bin/env python3
"""Aquisição Wi-Fi, comandos de leitura fixos, sem varredura ou escrita em ECU."""
import argparse, datetime as dt, json, re, socket, time, sys, statistics
from pathlib import Path
from transmission.logger.catalog import SIGNALS,BY_NAME,decode

PORT=35000
class Stop(Exception): pass
class Unsupported(Exception): pass

# Nunca aceitar texto desconhecido, origem incorreta, multiframe, NRC pendente etc.
def parse(raw,s):
    lines=[x.strip().upper() for x in raw.rstrip('>').splitlines() if x.strip()]
    if lines==['NO DATA']: raise Unsupported('NO DATA')
    allowed={'7E8','7E9'} if s.module=='7DF' else {f'{int(s.module,16)+8:03X}'}
    replies={}
    for line in lines:
        flat=''.join(line.split())
        if not re.fullmatch(r'[0-7][0-9A-F]{2}(?:[0-9A-F]{2}){2,8}',flat): raise Stop('resposta não reconhecida')
        header=flat[:3]; b=bytes.fromhex(flat[3:])
        if header not in allowed or header in replies: raise Stop('origem inesperada ou duplicada')
        if not 1<=b[0]<=7 or len(b)<b[0]+1: raise Stop('PCI inválido/truncado')
        p=b[1:1+b[0]]
        if p[:2]==bytes([0x7f,int(s.cmd[:2],16)]) and len(p)==3:
            if p[2] in (0x11,0x12,0x31): replies[header]=None; continue
            raise Stop('NRC não tolerado: '+p.hex())
        if s.cmd=='010C0D':
            if len(p)!=6 or p[:2]!=b'\x41\x0c' or p[4]!=0x0d: raise Stop('grupo inesperado')
            data=p[2:4]+p[5:6]
        else:
            prefix=bytes.fromhex(('41' if s.cmd.startswith('01') else '62')+s.cmd[2:])
            if not p.startswith(prefix): raise Stop('PID/serviço inesperado')
            data=p[len(prefix):]
        if len(data)!=s.size: raise Stop('comprimento inesperado')
        replies[header]=data
    if not replies: raise Stop('resposta vazia')
    # Funcional: selecionar PCM; registrar as demais respostas sem misturar fontes.
    preferred='7E8' if s.module=='7DF' else next(iter(allowed))
    if preferred not in replies: raise Stop('módulo esperado ausente')
    if replies[preferred] is None: raise Unsupported('NRC de não suporte')
    return replies[preferred],{h:b.hex().upper() if b is not None else None for h,b in replies.items()}

class Journal:
    def __init__(self,path): self.f=open(path,'x',encoding='utf8'); self.t0=time.monotonic()
    def put(self,event,**fields):
        self.f.write(json.dumps(dict(event=event,t=round(time.monotonic()-self.t0,6),utc=dt.datetime.now(dt.timezone.utc).isoformat(),**fields),ensure_ascii=False)+'\n'); self.f.flush()
    def close(self): self.f.close()

class Elm:
    def __init__(self,sock,journal): self.sock=sock;self.j=journal;self.header=None;self.last=0;self.gap=.20;self.fast=False
    def exchange(self,cmd):
        time.sleep(max(0,self.gap-(time.monotonic()-self.last)))
        start=time.monotonic(); buf=b''; error=None
        try:
            self.sock.sendall((cmd+'\r').encode('ascii'))
            deadline=start+2.5
            while b'>' not in buf:
                left=deadline-time.monotonic()
                if left<=0: raise Stop('timeout')
                self.sock.settimeout(left)
                part=self.sock.recv(4096)
                if not part: raise Stop('socket encerrado')
                buf+=part
                if len(buf)>16384: raise Stop('resposta excessiva')
            if buf.split(b'>',1)[1].strip(): raise Stop('dados após prompt')
        except Exception as e: error=repr(e)
        self.last=time.monotonic(); raw=buf.decode('ascii','replace')
        self.j.put('exchange',command=cmd,header=self.header,raw=raw,raw_hex=buf.hex(),start_t=start-self.j.t0,end_t=self.last-self.j.t0,latency_ms=(self.last-start)*1000,error=error)
        if error: raise Stop(error)
        return raw,(start+self.last)/2-self.j.t0
    def at(self,cmd,identity=False):
        raw,_=self.exchange(cmd)
        lines=[x.strip().upper() for x in raw.rstrip('>').splitlines() if x.strip() and x.strip().upper()!=cmd]
        if identity:
            if not any('ELM327' in x for x in lines): raise Stop('adaptador não identificado')
        elif lines!=['OK']: raise Stop('AT sem OK: '+cmd)
    def init(self):
        self.at('ATZ',True)
        for cmd in ('ATE0','ATL0','ATS1','ATH1','ATSP6','ATCAF1','ATST20'): self.at(cmd)
    def query(self,s,force_slow=False):
        if s not in SIGNALS: raise Stop('fora da lista de leitura')
        if self.header!=s.module:
            self.at('ATSH'+s.module);self.header=s.module
        # Sufixo de 1 resposta somente para consulta física de quadro único.
        # Não usar no funcional, que tem dois respondentes observados.
        cmd=s.cmd+('1' if self.fast and not force_slow and s.module!='7DF' else '')
        raw,t=self.exchange(cmd)
        b,replies=parse(raw,s); values=decode(s,b)
        self.j.put('sample',sample_t=t,module=s.module,command=s.cmd,signal=s.name,raw=b.hex().upper(),replies=replies,values=values,identity=s.identity,scale=s.scale)
        return values

def preflight(elm):
    active=[]
    # confirmar estacionado com grupo já comprovado; aceitar motor em marcha lenta, não movimento.
    v=elm.query(BY_NAME['engine_speed_vehicle_speed'])
    if v['speed_kmh']!=0: raise Stop('pré-validação exige veículo parado')
    for s in SIGNALS:
        try: elm.query(s); active.append(s)
        except Unsupported as e:
            elm.j.put('unsupported',signal=s.name,reason=str(e))
            if s.required: raise Stop('parâmetro essencial indisponível: '+s.name)
    # medir configuração de baixa latência com sinal estável e cabeçalho visível.
    # só aplicar se todas as respostas forem válidas e idênticas para o mesmo DID.
    s=BY_NAME['odometer']; base=elm.query(s,True)
    elm.fast=True
    try:
        for _ in range(3):
            if elm.query(s)!=base: raise Stop('comparação de hodômetro divergente')
        # testar as consultas físicas essenciais com sufixo ainda parado
        for s in active:
            if s.module!='7DF': elm.query(s)
    except Unsupported as e: raise Stop('otimização não validada: '+str(e))
    if elm.query(BY_NAME['engine_speed_vehicle_speed'])['speed_kmh']!=0: raise Stop('movimento durante pré-validação')
    elm.j.put('preflight_ok',active=[s.name for s in active],fast=elm.fast)
    return active

class Scheduler:
    def __init__(self,active):
        self.active=list(active); self.last={s.name:-1e9 for s in active};self.gear=None;self.rpm=None;self.burst_until=0;self.duration=.12
    def period(self,s,now):
        p=s.burst if now<self.burst_until else s.period
        # Reescala global para orçamento aproximado de 80% do tempo; alvos, não garantias.
        load=sum(1/(q.burst if now<self.burst_until else q.period) for q in self.active)
        return p*max(1,load*self.duration/.8)
    def next(self,now,header):
        def rank(s):
            age=now-self.last[s.name]; p=self.period(s,now)
            return age/p+(.12 if s.module==header else 0)
        return max(self.active,key=rank)
    def observe(self,s,v,now,elapsed):
        self.last[s.name]=now;self.duration=.9*self.duration+.1*max(.01,elapsed)
        if s.name=='gear':
            g=v.get('gear_candidate')
            if self.gear is not None and g!=self.gear:self.burst_until=max(self.burst_until,now+3)
            self.gear=g
        elif s.name=='engine_speed_vehicle_speed':
            rpm=v['rpm']
            if self.rpm is not None and abs(rpm-self.rpm)>=250 and v['speed_kmh']>0:self.burst_until=max(self.burst_until,now+2)
            self.rpm=rpm

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--host',required=True,help='Endereço do adaptador Wi-Fi');p.add_argument('--minutes',type=float,default=5);p.add_argument('--drive',action='store_true',help='coleta em movimento somente após pré-validação e confirmação parado');p.add_argument('--out',type=Path,default=Path('resultados'));a=p.parse_args()
    if not 0<a.minutes<=20:p.error('duração entre 0 e 20 min')
    print('Wi-Fi validado apenas; P, freio de estacionamento, veículo parado. Em local aberto, motor em marcha lenta. Nenhum outro app OBD. Não operar notebook em movimento. Se houver alerta, pare em local seguro e encerre.')
    if input('Confirme que está parado e que pode interromper com segurança (SIM): ').strip()!='SIM': return 2
    a.out.mkdir(parents=True,exist_ok=True); path=a.out/('logger_'+dt.datetime.now().strftime('%Y%m%d_%H%M%S_%f')+'.jsonl'); j=Journal(path); sock=None; status='aborted'
    try:
        j.put('start',version='0.1',drive=a.drive,minutes=a.minutes)
        sock=socket.create_connection((a.host,PORT),timeout=5); e=Elm(sock,j);e.init();active=preflight(e)
        print('Pré-validação concluída. Log:',path)
        if a.drive:
            print('Fixe o notebook, desative suspensão/fechamento de tampa previamente, mantenha ventilação. Não manipule durante o percurso. Só condução habitual, sem provocar falhas.')
            if input('Iniciar coleta autônoma agora? (SIM): ').strip()!='SIM': raise Stop('cancelado pelo operador')
            if e.query(BY_NAME['engine_speed_vehicle_speed'])['speed_kmh']!=0: raise Stop('confirmação exige veículo parado')
        e.gap=.08 # não é a cadência do FORScan; limite conservador inicial, sem auto redução
        sched=Scheduler(active);end=time.monotonic()+a.minutes*60
        while time.monotonic()<end:
            now=time.monotonic();s=sched.next(now,e.header)
            due=sched.last[s.name]+sched.period(s,now)
            if due>now: time.sleep(min(due-now,.1));continue
            v=e.query(s);finished=time.monotonic();sched.observe(s,v,finished,finished-now)
            if not a.drive and s.name=='engine_speed_vehicle_speed' and v['speed_kmh']!=0:raise Stop('movimento não autorizado nesta sessão')
        status='finished'
    except KeyboardInterrupt:status='operator_stop'
    except Exception as ex: j.put('failure',reason=repr(ex));print('INTERROMPIDO:',ex,file=sys.stderr)
    finally:
        j.put('end',status=status);j.close()
        if sock:sock.close()
        print('Arquivo:',path)
    return 0 if status in ('finished','operator_stop') else 1
if __name__=='__main__':sys.exit(main())
