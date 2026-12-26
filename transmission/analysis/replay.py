#!/usr/bin/env python3
"""Auditoria offline do ZIP original; não acessa rede; só captura pares 22/62 conhecidos."""
import argparse,json,zipfile,re,collections
from pathlib import Path
from transmission.logger.catalog import BY_KEY,decode

def audit(path):
    counts=collections.defaultdict(collections.Counter)
    with zipfile.ZipFile(path) as z:
        for member in z.infolist():
            if 'forscan_tcp_' not in member.filename or not member.filename.endswith('.jsonl') or member.file_size>10_000_000:continue
            header=None;cmd=None
            for line in z.read(member).splitlines():
                r=json.loads(line)
                if r.get('event')!='tcp':continue
                raw=r['raw'].strip().upper()
                if r['direction']=='app_to_elm':
                    if re.fullmatch(r'ATSH[0-9A-F]{3,8}',raw):header=raw[-3:]
                    cmd=raw[:-1] if re.fullmatch(r'22[0-9A-F]{4}1',raw) else None
                elif cmd and raw.endswith('>'):
                    key=(header,cmd);s=BY_KEY.get(key);prefix='62'+cmd[2:];res=raw.rstrip('>').strip()
                    if s and res.startswith(prefix) and re.fullmatch(r'[0-9A-F]+',res) and len(res)==len(prefix)+s.size*2:counts[key][res[len(prefix):]]+=1
                    cmd=None
    return [dict(module=m,command=c,signal=BY_KEY[m,c].name,identity=BY_KEY[m,c].identity,scale=BY_KEY[m,c].scale,count=sum(v.values()),values=[dict(raw=b,count=n,decoded=decode(BY_KEY[m,c],bytes.fromhex(b))) for b,n in v.most_common()]) for (m,c),v in sorted(counts.items())]
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('zip',type=Path);p.add_argument('--out',type=Path,default=Path('auditoria.json'));a=p.parse_args();rows=audit(a.zip);a.out.write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf8');print(len(rows),'PIDs;',sum(x['count'] for x in rows),'pares positivos; saída',a.out)
