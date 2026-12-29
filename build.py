import pyarrow.parquet as pq, math, json, collections, warnings
from shapely import wkb
from shapely.geometry import box, LineString
from shapely.ops import substring, unary_union
warnings.filterwarnings('ignore')
X0,Y0=35.51,33.88; KX=111320*math.cos(math.radians(Y0)); KY=110900
from shapely.prepared import prep
import os; os.makedirs('out',exist_ok=True)
BB=wkb.loads(open('fixed/lebanon-border.wkb','rb').read()).buffer(.004); PB=prep(BB)
SP=dict(motorway=70,trunk=55,primary=45,secondary=38,tertiary=30,unclassified=25,residential=20,living_street=12)
xy=lambda c:(round((c[0]-X0)*KX,1),round((c[1]-Y0)*KY,1))
def names(n):
    if not n: return None
    c=dict(n.get('common') or []); p=n.get('primary') or ''
    isar=any('\u0600'<=ch<='\u06ff' for ch in p)
    return (c.get('en') or c.get('fr') or ('' if isar else p), c.get('ar') or (p if isar else ''))
def nm_at(s,m):
    for r in (s['names'] or {}).get('rules') or []:
        pass
    return names(s['names'])
S=[s for s in pq.read_table('data/seg.parquet').to_pylist() if s['subtype']=='road' and s['class'] in SP]
TAG=json.load(open('data/osm_tags.json')); LIM=[]; import re
def tags(s,m):
    for x in s['sources'] or []:
        b=x.get('between') or [0,1]
        k=re.match(r'w(\d+)',x['record_id'] or '')
        if k and b[0]<=m<=b[1] and k[1] in TAG: return TAG[k[1]]
    return {}
FIX=[0];SH=[0,0,0];nodes={};NP=[];NM={};NL=[];E=[];bysegcon=collections.defaultdict(list)
def node(cid,p):
    if cid not in nodes: nodes[cid]=len(NP); NP.append(p)
    return nodes[cid]
for s in S:
    g=wkb.loads(s['geometry'])
    if not PB.contains(g): continue
    # Which way cars may go at point m. Later rules win, so "no access, cars allowed" stays open.
    RU=[(a['access_type'],a.get('when') or {},a.get('between') or [0,1]) for a in s['access_restrictions'] or []]
    def ways(m):
        shut=False; f=b=True
        for ty,w,bt in RU:
            if not bt[0]<=m<=bt[1]: continue
            if w.get('mode') and not set(w['mode'])&{'vehicle','motor_vehicle','car'}: continue
            if w.get('vehicle') or w.get('during'): continue
            if ty=='denied':
                if w.get('using') or w.get('recognized'): continue
                if w.get('heading')=='backward': b=False
                elif w.get('heading')=='forward': f=False
                else: shut=True
            elif not w.get('heading') and set(w.get('recognized') or ['as_permitted'])<={'as_permitted'} and set(w.get('using') or ['at_destination'])<={'at_destination'}: shut=False
        return (False,False) if shut else (f,b)
    n=names(s['names']); ni=-1
    if n and any(n):
        if n not in NM: NM[n]=len(NL); NL.append(n)
        ni=NM[n]
    cs=sorted(s['connectors'],key=lambda c:c['at'])
    fl=[(x['values'],x['between'] or [0,1]) for x in s['road_flags'] or []]
    link=s['subclass']=='link' or any('is_link' in v for v,_ in fl)
    NO=('is_under_construction','is_abandoned')
    cuts=sorted({t for v,bt in fl if set(v)&{'is_tunnel','is_bridge',*NO} for t in bt}|{t for _,_,bt in RU for t in bt})
    pts=[(c['at'],c['connector_id']) for c in cs]
    for t in cuts:
        if all(abs(t-a)>.004 for a,_ in pts): pts.append((t,s['id']+str(t)))
    pts.sort()
    for (a,ca),(z,cz) in zip(pts,pts[1:]):
        if z-a<1e-6: continue
        mid=(a+z)/2
        has=lambda k:any(k in v and bt[0]<=mid<=bt[1] for v,bt in fl)
        f,b=ways(mid)
        if not(f or b): SH[1]+=1; continue
        if any(has(k) for k in NO): SH[0]+=z-a; SH[2]+=LineString([xy(c) for c in substring(g,a,z,True).coords]).length; continue
        q=[xy(c) for c in substring(g,a,z,True).coords]
        L=LineString(q)
        if L.length<.2: continue
        q=list(LineString(q).simplify(.7 if SP[s['class']]>25 else 1.2).coords)
        u,v=node(ca,q[0]),node(cz,q[-1])
        tg=tags(s,mid); ln=tg.get('lanes',''); ln=int(ln) if ln.isdigit() and 0<int(ln)<9 else 0
        ob=b and not(f and tg.get('junction')=='roundabout' and tg.get('oneway')!='no')   # a roundabout is one-way even when nobody tagged it
        FIX[0]+=b and not ob
        E.append([u,v,s['class'],ni,(32 if tg.get('junction') in('roundabout','circular') else 0)|(1 if link else 0)|(2 if has('is_tunnel') else 0)|(4 if has('is_bridge') else 0)|(8 if f else 0)|(16 if ob else 0),q,ln,tg.get('turn:lanes','')])
        v=[0,0]
        for x in s['speed_limits'] or []:
            w=x.get('when') or {}; bt=x.get('between') or [0,1]; ms=x.get('max_speed')
            if not ms or not bt[0]<=mid<=bt[1] or w.get('mode') or w.get('vehicle') or w.get('during') or w.get('using') or w.get('recognized'): continue
            k=ms['value'] if ms['unit']=='km/h' else round(ms['value']*1.609)
            if w.get('heading')!='backward': v[0]=k
            if w.get('heading')!='forward': v[1]=k
        if any(v): LIM.append([len(E)-1]+v)
        bysegcon[(s['id'],ca)].append(len(E)-1); bysegcon[(s['id'],cz)].append(len(E)-1)
# simple turn bans: [fromEdge,node,toEdge]
B=[]
for s in S:
    for p in s['prohibited_transitions'] or []:
        q=p['sequence']
        if len(q)!=1: continue
        w=p.get('when') or {}
        if w.get('mode') or w.get('using') or w.get('during') or w.get('recognized') or w.get('vehicle'): continue
        c=q[0]['connector_id']
        for a in bysegcon.get((s['id'],c),[]):
            if w.get('heading')=='forward' and E[a][1]!=nodes[c]: continue
            if w.get('heading')=='backward' and E[a][0]!=nodes[c]: continue
            for z in bysegcon.get((q[0]['segment_id'],c),[]):
                if p['final_heading']=='forward' and E[z][0]!=nodes[c]: continue
                if p['final_heading']=='backward' and E[z][1]!=nodes[c]: continue
                B.append([a,nodes[c],z])
cls=list(SP)
def rings(tab,filt):
    o=[]
    for r in pq.read_table('data/'+tab).to_pylist():
        if not filt(r): continue
        g=wkb.loads(r['geometry'])
        if 'Poly' not in g.geom_type: continue
        g=g.intersection(BB.buffer(.02) if tab=='lu.parquet' else box(35.0,33.0,36.7,34.75))
        for p in getattr(g,'geoms',[g]):
            if p.geom_type=='Polygon' and p.area>(1e-6 if tab=='lu.parquet' else 2e-7):
                p=p.simplify(.0001); o.append([[int(v) for v in xy(c)] for c in p.exterior.coords])
    return o
print(collections.Counter((r['subtype'],r['class']) for r in pq.read_table('data/water.parquet').to_pylist()).most_common(9))
print(collections.Counter((r['subtype'],r['class']) for r in pq.read_table('data/lu.parquet').to_pylist()).most_common(25))
water=rings('water.parquet',lambda r:r['subtype'] in('ocean','river','lake','reservoir','physical'))
park=rings('lu.parquet',lambda r:r['subtype'] in('park','golf','recreation','cemetery') )
D=dict(origin=[X0,Y0,KX,KY],classes=cls,speeds=list(SP.values()),names=NL,nodes=len(NP),
 edges=[[e[0],e[1],cls.index(e[2]),e[3],e[4],[int(round(v*2)) for c in e[5] for v in c],e[6]]+([e[7]] if e[7] else []) for e in E],bans=B,water=water,parks=park,limits=LIM)
json.dump(D,open('out/lebanon.json','w'),ensure_ascii=False,separators=(',',':'))
print('made one-way',FIX[0]);print(len(NP),len(E),len(B),len(NL),len(water),len(park))

print('unfinished road left out, km',round(SH[2]/1000,1),'closed or private pieces',SH[1])
json.dump(dict(unfinished_km=round(SH[2]/1000,1),closed=SH[1]),open('out/stats.json','w'))
