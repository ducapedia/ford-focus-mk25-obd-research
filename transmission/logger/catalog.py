"""Catálogo fixo Focus FFV 2011. Identidade e escala são independentes."""
from dataclasses import dataclass

@dataclass(frozen=True)
class Signal:
    module: str
    cmd: str
    name: str
    size: int
    identity: str
    scale: str
    period: float
    burst: float
    required: bool = False

# 21 combinações observadas na captura FORScan; 3 Mode 01 de contexto.
# A captura FORScan tinha cabeçalhos ocultos: origem inferida de ATSH.
S = Signal
SIGNALS = (
 S('7DF','010C0D','engine_speed_vehicle_speed',3,'validada','validada',.45,.30,True),
 S('7DF','0104','engine_load',1,'validada','validada',2,4),
 S('7DF','0111','throttle',1,'validada','validada',2,4),
 S('7DF','0105','coolant',1,'validada','validada',10,15),
 S('720','226180','odometer',3,'validada','validada',15,30),
 S('720','226185','ic_fuel',1,'corroborada','significado_pendente',30,45),
 S('7E0','2216C1','fuel_level',2,'corroborada','corroborada',15,30),
 S('7E0','2216A9','fli_f',1,'ordem','pendente',30,45),
 S('7E0','226180','pcm_odo_m',3,'ordem','pendente',30,45),
 S('7E0','221410','fuelpw',2,'corroborada','pendente',3,5),
 S('7E0','221120','af_ratio',2,'ordem','pendente',4,6),
 S('7E0','221124','refuelling',1,'ordem','pendente',30,45),
 S('7E1','2211B6','tr',1,'corroborada','pendente',1,1),
 S('7E1','2211B3','gear',1,'corroborada','corroborada',.55,.35,True),
 S('7E1','2211B7','gear_ratio',2,'ordem','pendente',2,1),
 S('7E1','22163B','tran_rat',2,'ordem','pendente',1.5,.8),
 S('7E1','2216B7','tc_slipact',2,'ordem','pendente',1,.6),
 S('7E1','2211B4','tss',2,'corroborada','alternativas',.45,.30,True),
 S('7E1','2211B5','oss',2,'corroborada','alternativas',.65,.40,True),
 S('7E1','2211B0','tcc',2,'ordem','pendente',1,.6),
 S('7E1','221674','tft1',2,'corroborada','candidata',10,15),
 S('7E1','22180B','tft2',1,'ordem','pendente',15,20),
 S('7E1','2211C0','epc',1,'ordem','pendente',1.5,.75),
 S('7E1','22090B','pca_amp',1,'ordem','pendente',2,1),
 S('7E1','220926','hrsh_shft',1,'ordem','pendente',3,1.5),
)
BY_KEY={(s.module,s.cmd):s for s in SIGNALS}
BY_NAME={s.name:s for s in SIGNALS}


def decode(s,b):
    if len(b)!=s.size: raise ValueError('comprimento inesperado')
    n=int.from_bytes(b,'big'); d={'raw_uint':n}
    if s.name=='engine_speed_vehicle_speed': d.update(rpm=int.from_bytes(b[:2],'big')/4, speed_kmh=b[2])
    elif s.name=='engine_load': d['load_pct']=n*100/255
    elif s.name=='throttle': d['throttle_pct']=n*100/255
    elif s.name=='coolant': d['coolant_c']=n-40
    elif s.name=='odometer': d['odometer_km']=n/10
    elif s.name=='ic_fuel': d['ic_fuel_pct_unresolved']=n*100/255
    elif s.name=='fuel_level': d['fuel_pct_candidate']=n*0.0030518509
    elif s.name=='gear': d['gear_candidate']=n/2
    elif s.name in ('tss','oss'):
        d.update(rpm_div4_candidate=n/4,rpm_div8_candidate=n/8)
    elif s.name=='tft1': d['tft_c_candidate']=(n/8-32)*5/9
    return d
