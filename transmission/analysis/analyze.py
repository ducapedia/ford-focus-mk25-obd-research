#!/usr/bin/env python3
"""Reprocessamento offline; HTML local, CSV e janelas de mudanças de marcha."""
import argparse,csv,html,json,statistics,math,bisect
from collections import defaultdict
from pathlib import Path
from transmission.logger.catalog import BY_NAME,decode

def read(path):
    samples=[]; meta=[]; errors=[]
    for i,line in enumerate(path.read_text(encoding='utf8').splitlines(),1):
        try:r=json.loads(line)
        except ValueError:errors.append(f'Linha {i} inválida');continue
        if r.get('event')!='sample':
            if r.get('event') in ('start','preflight_ok','end','failure'):meta.append(r)
            continue
        try:
            s=BY_NAME[r['signal']]
            if (r['module'],r['command'])!=(s.module,s.cmd):raise ValueError('módulo/PID divergente')
            t=float(r['sample_t']); v=decode(s,bytes.fromhex(r['raw']))
            if not math.isfinite(t) or t<0:raise ValueError('tempo inválido')
            samples.append(dict(t=t,name=s.name,raw=r['raw'],**v))
        except (KeyError,TypeError,ValueError) as e:errors.append(f'Linha {i}: {e}')
    return sorted(samples,key=lambda x:x['t']),meta,errors

def series(samples):
    out=defaultdict(list)
    for r in samples:
        for k,v in r.items():
            if k not in ('t','name','raw') and isinstance(v,(int,float)) and math.isfinite(v):
                out[r['name']+'.'+k].append((r['t'],v))
    return out

def derive(s):
    # Comparação por vizinho temporal mais próximo, nunca preencher lacunas.
    # Diferença temporal não é erro conhecido da rotação; é somente qualidade de alinhamento.
    for divisor in (4,8):
        tss=s.get(f'tss.rpm_div{divisor}_candidate',[])
        for source,label,fn in [('engine_speed_vehicle_speed.rpm','converter_delta',lambda n,t:n-t), (f'oss.rpm_div{divisor}_candidate','ratio',lambda n,t:t/n if n>100 else None)]:
            points=s.get(source,[]); times=[t for t,_ in points]
            result=[]; offsets=[]
            for t,v in tss:
                j=bisect.bisect_left(times,t)
                options=[k for k in (j-1,j) if 0<=k<len(times)]
                if not options:continue
                k=min(options,key=lambda k:abs(times[k]-t)); delta=abs(times[k]-t)
                if delta>.15:continue
                value=fn(points[k][1],v)
                if value is not None:
                    result.append((t,value));offsets.append((t,delta*1000))
            s[f'derived.{label}_div{divisor}_candidate']=result
            s[f'derived.{label}_div{divisor}_offset_ms']=offsets
    return s

def events(s):
    result=[]; gear=s.get('gear.gear_candidate',[]); speed=s.get('engine_speed_vehicle_speed.speed_kmh',[])
    st=[x[0] for x in speed]
    for (t0,g0),(t1,g1) in zip(gear,gear[1:]):
        if g0==g1 or g0 not in (1,2,3,4) or g1 not in (1,2,3,4):continue
        i=bisect.bisect_right(st,t1)-1
        if i<0 or t1-st[i]>1.5 or speed[i][1]<=0:continue
        result.append(dict(t=t1,previous_t=t0,from_gear=g0,to_gear=g1,command_transition_interval_s=t1-t0,classification='mudança de comando, não duração real nem diagnóstico'))
    return result

def svg(lines,lo,hi,title):
    colors=['#1565c0','#e65100','#2e7d32','#8e24aa']; width=900;height=195;left=64;right=880;top=18;bottom=150
    chosen=[(name,[(t,v) for t,v in points if lo<=t<=hi]) for name,points in lines]
    values=[v for _,points in chosen for t,v in points]
    if not values:return f'<p>{html.escape(title)}: sem dados.</p>'
    ymin=min(values); ymax=max(values); span=max(1e-6,ymax-ymin); ymin-=span*.08; ymax+=span*.08
    if ymax-ymin<.01:ymin-=.5;ymax+=.5
    x=lambda t:left+(right-left)*(t-lo)/max(hi-lo,.001)
    y=lambda v:bottom-(bottom-top)*(v-ymin)/(ymax-ymin)
    text=[f'<h3>{html.escape(title)}</h3><svg viewBox="0 0 {width} {height}" role="img" aria-label="{html.escape(title)}">']
    for i in range(5):
        v=ymin+(ymax-ymin)*i/4;yy=y(v);text.append(f'<line x1="{left}" x2="{right}" y1="{yy:.1f}" y2="{yy:.1f}" stroke="#d5dbe1"/><text x="{left-5}" y="{yy+4:.1f}" text-anchor="end" font-size="11">{v:.2f}</text>')
    for i in range(6):
        t=lo+(hi-lo)*i/5;xx=x(t);text.append(f'<text x="{xx:.1f}" y="165" text-anchor="middle" font-size="11">{t:.1f}s</text>')
    for i,(name,pts) in enumerate(chosen):
        col=colors[i%len(colors)]; gaps=[b[0]-a[0] for a,b in zip(pts,pts[1:])];gap=max(.5,3*statistics.median(gaps)) if gaps else .5
        prev=None
        for t,v in pts:
            xx=x(t);yy=y(v)
            if prev and t-prev[0]<=gap:text.append(f'<line x1="{x(prev[0]):.2f}" y1="{y(prev[1]):.2f}" x2="{xx:.2f}" y2="{yy:.2f}" stroke="{col}" stroke-width="1.3"/>')
            text.append(f'<circle cx="{xx:.2f}" cy="{yy:.2f}" r="1.5" fill="{col}"/>');prev=(t,v)
        text.append(f'<text x="{left+i*205}" y="185" font-size="11" fill="{col}">{html.escape(name)}</text>')
    return ''.join(text)+'</svg>'

def report(path,out):
    samples,meta,errors=read(path); out.mkdir(parents=True,exist_ok=True);s=derive(series(samples)); ev=events(s)
    cols=sorted({k for r in samples for k in r});
    with (out/'amostras.csv').open('w',newline='',encoding='utf8') as f:
        w=csv.DictWriter(f,fieldnames=cols or ['t','name','raw']);w.writeheader();w.writerows(samples)
    quality={}
    for name,pts in s.items():
        if name.endswith('.raw_uint'):continue
        gaps=[b[0]-a[0] for a,b in zip(pts,pts[1:])];quality[name]={'n':len(pts),'median_gap_s':statistics.median(gaps) if gaps else None,'max_gap_s':max(gaps) if gaps else None}
    (out/'resumo.json').write_text(json.dumps(dict(source=path.name,samples=len(samples),events=ev,quality=quality,meta=meta,errors=errors),ensure_ascii=False,indent=2),encoding='utf8')
    parts=['<!doctype html><html lang="pt-BR"><meta charset="utf-8"><title>Focus — análise de coleta</title><style>body{font:15px system-ui;max-width:1000px;margin:24px auto;padding:12px;color:#17212c}svg{width:100%;border:1px solid #d5dbe1}h2{border-top:1px solid #aaa;padding-top:16px}td,th{padding:5px 12px;text-align:left}table{border-collapse:collapse}tr{border-bottom:1px solid #ddd}</style><h1>Focus — análise de coleta</h1>',f'<p>{html.escape(path.name)} | {len(samples)} amostras | {len(ev)} mudanças de marcha candidatas em movimento | {len(errors)} erros de reprocessamento.</p>','<p>Escalas não homologadas permanecem candidatas; pontos são assíncronos. Não calcular deslizamento ou duração de troca como fato sem validar escalas, sincronização e lock-up. Linhas são apenas guias entre pontos.</p>']
    def graph(title,keys,lo,hi):return svg([(label,s.get(key,[])) for label,key in keys],lo,hi,title)
    def window(lo,hi):
        charts=[('RPM — hipótese divisor 4',[('Motor','engine_speed_vehicle_speed.rpm'),('Turbina /4','tss.rpm_div4_candidate'),('Saída /4','oss.rpm_div4_candidate')]),('RPM — hipótese divisor 8',[('Motor','engine_speed_vehicle_speed.rpm'),('Turbina /8','tss.rpm_div8_candidate'),('Saída /8','oss.rpm_div8_candidate')]),('Diferença motor–turbina — hipóteses (rpm; pares até 150 ms)',[('/4','derived.converter_delta_div4_candidate'),('/8','derived.converter_delta_div8_candidate')]),('Relação TSS/OSS — hipóteses com mesma escala (pares até 150 ms)',[('TSS/OSS','derived.ratio_div4_candidate')]),('Marcha comandada candidata',[('Marcha','gear.gear_candidate')]),('Velocidade (km/h)',[('Velocidade','engine_speed_vehicle_speed.speed_kmh')]),('Controle do conversor — bruto',[('TCC','tcc.raw_uint'),('TC_SLIPACT','tc_slipact.raw_uint')]),('Pressão — EPC bruto',[('EPC','epc.raw_uint')]),('Carga e borboleta (%)',[('Carga','engine_load.load_pct'),('Borboleta','throttle.throttle_pct')]),('Temperatura ATF — candidata (°C)',[('TFT1','tft1.tft_c_candidate')]),('Nível PCM — candidato (%)',[('Combustível','fuel_level.fuel_pct_candidate')])]
        return ''.join(graph(n,k,lo,hi) for n,k in charts)
    if samples:
        lo=samples[0]['t'];hi=max(lo+.1,samples[-1]['t']);parts.append('<h2>Percurso completo</h2>'+window(lo,hi))
        for e in ev:
            t=e['t'];parts.append(f"<h2>Comando {e['from_gear']:g} → {e['to_gear']:g} aos {t:.2f}s</h2>"+window(max(lo,t-3),min(hi,t+4)))
    parts.append('<h2>Qualidade da aquisição</h2><table><tr><th>Sinal</th><th>Amostras</th><th>Mediana Δt (s)</th><th>Máximo Δt (s)</th></tr>')
    for name,q in quality.items():
        fmt=lambda n:'—' if n is None else f'{n:.3f}'
        parts.append(f"<tr><td>{html.escape(name)}</td><td>{q['n']}</td><td>{fmt(q['median_gap_s'])}</td><td>{fmt(q['max_gap_s'])}</td></tr>")
    parts.append('</table></html>');(out/'relatorio.html').write_text(''.join(parts),encoding='utf8')
    return len(samples),len(ev),len(errors)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('log',type=Path);p.add_argument('--out',type=Path);a=p.parse_args();out=a.out or a.log.with_suffix('');print(report(a.log,out),out)
