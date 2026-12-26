import unittest,tempfile,json,io,zipfile
from pathlib import Path
from transmission.logger.catalog import BY_NAME,SIGNALS,decode
from transmission.logger.logger import parse,Stop,Unsupported,Scheduler,Elm,Journal,preflight
from transmission.analysis.analyze import report,derive,events
from transmission.analysis.replay import audit

class ParserTests(unittest.TestCase):
    def test_group(self):
        b,r=parse('7E8 06 41 0C 0C 80 0D 32\r7E9 06 41 0C 0C 80 0D 32\r\r>',BY_NAME['engine_speed_vehicle_speed']);self.assertEqual(decode(BY_NAME['engine_speed_vehicle_speed'],b)['rpm'],800);self.assertEqual(len(r),2)
    def test_fuel(self): self.assertAlmostEqual(decode(BY_NAME['fuel_level'],parse('7E8 05 62 16 C1 51 C7\r>',BY_NAME['fuel_level'])[0])['fuel_pct_candidate'],63.8905,places=3)
    def test_odo(self):self.assertEqual(decode(BY_NAME['odometer'],bytes.fromhex('16DFBD'))['odometer_km'],149906.9)
    def test_tss_alternatives(self):self.assertEqual(decode(BY_NAME['tss'],bytes.fromhex('1900')),{'raw_uint':6400,'rpm_div4_candidate':1600,'rpm_div8_candidate':800})
    def test_wrong_header(self):
        with self.assertRaises(Stop):parse('7E8 05 62 11 B4 00 00\r>',BY_NAME['tss'])
    def test_wrong_did(self):
        with self.assertRaises(Stop):parse('7E9 05 62 11 B5 00 00\r>',BY_NAME['tss'])
    def test_headerless(self):
        with self.assertRaises(Stop):parse('6211B40000\r>',BY_NAME['tss'])
    def test_short(self):
        with self.assertRaises(Stop):parse('7E9 05 62 11 B4 00\r>',BY_NAME['tss'])
    def test_garbage(self):
        with self.assertRaises(Stop):parse('7E9 05 62 11 B4 00 00\rBUS ERROR\r>',BY_NAME['tss'])
    def test_nrc(self):
        with self.assertRaises(Unsupported):parse('7E9 03 7F 22 31\r>',BY_NAME['tss'])
    def test_pending(self):
        with self.assertRaises(Stop):parse('7E9 03 7F 22 78\r>',BY_NAME['tss'])
    def test_no_data(self):
        with self.assertRaises(Unsupported):parse('NO DATA\r>',BY_NAME['tss'])
    def test_duplicate(self):
        with self.assertRaises(Stop):parse('7E9 05 62 11 B4 00 00\r7E9 05 62 11 B4 00 00\r>',BY_NAME['tss'])
    def test_group_no_pcm(self):
        with self.assertRaises(Stop):parse('7E9 06 41 0C 00 00 0D 00\r>',BY_NAME['engine_speed_vehicle_speed'])
    def test_group_partial(self):
        with self.assertRaises(Stop):parse('7E8 04 41 0C 00 00\r>',BY_NAME['engine_speed_vehicle_speed'])

class FakeSocket:
    def __init__(self,fail=None):self.header='';self.buf=[];self.commands=[];self.fail=fail
    def sendall(self,b):
        c=b.decode().strip();self.commands.append(c)
        if c.startswith('ATSH'):self.header=c[4:];raw='OK'
        elif c=='ATZ':raw='ELM327 v1.5'
        elif c.startswith('AT'):raw='OK'
        else:
            cmd=c[:-1] if len(c)%2 else c
            s=next(s for s in SIGNALS if s.module==self.header and s.cmd==cmd)
            h='7E8' if self.header=='7DF' else f'{int(self.header,16)+8:X}'
            if self.fail==s.name:raw='NO DATA'
            elif cmd=='010C0D':raw='7E8 06 41 0C 00 00 0D 00\r7E9 06 41 0C 00 00 0D 00'
            else:
                p=bytes.fromhex(('41' if cmd.startswith('01') else '62')+cmd[2:])+bytes(s.size)
                raw=f'{h} {len(p):02X} '+p.hex()
        self.buf=[(raw+'\r').encode(),b'>']
    def settimeout(self,t):pass
    def recv(self,n):return self.buf.pop(0)

class SessionTests(unittest.TestCase):
    def run_session(self,fail=None):
        with tempfile.TemporaryDirectory() as d:
            j=Journal(Path(d)/'x'); f=FakeSocket(fail);e=Elm(f,j);e.gap=0
            try:e.init();active=preflight(e);return f.commands,active
            finally:j.close()
    def test_preflight(self):
        cmds,active=self.run_session();self.assertEqual(len(active),len(SIGNALS));self.assertIn('2211B41',cmds);self.assertNotIn('010C0D1',cmds)
    def test_required_absent(self):
        with self.assertRaises(Stop):self.run_session('tss')
    def test_optional_absent(self):
        _,active=self.run_session('tft2');self.assertNotIn(BY_NAME['tft2'],active)
    def test_scheduler_burst(self):
        sc=Scheduler(SIGNALS);g=BY_NAME['gear'];sc.observe(g,{'gear_candidate':1},10,.12);sc.observe(g,{'gear_candidate':2},11,.12);self.assertEqual(sc.burst_until,14)
    def test_scheduler_no_starvation(self):
        sc=Scheduler(SIGNALS); seen=set()
        for i in range(1500):
            t=i*.12;s=sc.next(t,'7E1');seen.add(s.name);sc.observe(s,{},t,.12) if s.name not in ('gear','engine_speed_vehicle_speed') else sc.observe(s,{'gear_candidate':1,'rpm':800,'speed_kmh':0},t,.12)
        self.assertEqual(len(seen),len(SIGNALS))
    def test_replay_fixture(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'a.zip';rows=[{'event':'tcp','direction':'app_to_elm','raw':'ATSH0007E1\r'},{'event':'tcp','direction':'app_to_elm','raw':'2211B41\r'},{'event':'tcp','direction':'elm_to_app','raw':'6211B40000\r\r>'}]
            with zipfile.ZipFile(p,'w') as z:z.writestr('forscan_tcp_a.jsonl','\n'.join(map(json.dumps,rows)))
            self.assertEqual(audit(p)[0]['count'],1)
    def test_report(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'x.jsonl';out=Path(d)/'out';rows=[]
            for t,name,b in [(0,'gear','02'),(.1,'engine_speed_vehicle_speed','0C8032'),(.15,'tss','1900'),(.2,'oss','0C80'),(.5,'gear','04')]:
                s=BY_NAME[name];rows.append(dict(event='sample',signal=name,module=s.module,command=s.cmd,raw=b,sample_t=t))
            p.write_text('\n'.join(map(json.dumps,rows)));self.assertEqual(report(p,out),(5,1,0));self.assertTrue((out/'relatorio.html').exists())
    def test_alignment(self):
        s={'tss.rpm_div8_candidate':[(1,800),(2,900)],'engine_speed_vehicle_speed.rpm':[(1.1,1000),(2.3,1100)]};derive(s);self.assertEqual(s['derived.converter_delta_div8_candidate'],[(1,200)])

if __name__=='__main__':unittest.main()
