# Reads the tags (lanes and so on) of Lebanon's larger roads out of the official OpenStreetMap planet file, fetching only the parts it needs.
import pyarrow.parquet as pq, urllib3, zlib, struct, re, json, bisect, time, sys, os
from concurrent.futures import ThreadPoolExecutor
from shapely import wkb
from shapely.geometry import box
S=json.load(open('data/sources.json')); U=S['osm']; SIZE=S['osm_size']
from shapely.prepared import prep
P=prep(wkb.loads(open('fixed/lebanon-border.wkb','rb').read()).buffer(.002)); T=set()
for r in pq.read_table('data/seg.parquet',columns=['geometry','subtype','class','sources']).to_pylist():
    if r['subtype']!='road' or r['class'] not in ('motorway','trunk','primary','secondary','tertiary','unclassified') or not P.intersects(wkb.loads(r['geometry'])): continue
    for q in r['sources'] or []:
        m=re.match(r'w(\d+)',q['record_id'] or '')
        if m: T.add(int(m[1]))
T=sorted(T); print('ways',len(T),flush=True)
http=urllib3.ProxyManager(os.environ['HTTPS_PROXY'],ca_certs='/root/.ccr/ca-bundle.crt',maxsize=48,block=True) if os.environ.get('HTTPS_PROXY') else urllib3.PoolManager(maxsize=48)
bytes_=[0,0]
def rng(a,n):
    for k in range(5):
        try:
            r=http.request('GET',U,headers={'Range':f'bytes={a}-{min(a+n,SIZE)-1}'},timeout=60)
            if r.status==206: bytes_[0]+=len(r.data);bytes_[1]+=1; return r.data
        except Exception as e: err=e
        time.sleep(1+k)
    raise RuntimeError('range failed')
def vi(b,i):
    r=s=0
    while 1:
        c=b[i];i+=1;r|=(c&127)<<s;s+=7
        if c<128: return r,i
def fields(b,i=0,e=None):
    e=len(b) if e is None else e
    while i<e:
        t,i=vi(b,i);w=t&7
        if w==0: v,i=vi(b,i)
        elif w==2: n,i=vi(b,i);v=(i,i+n);i+=n
        elif w==1: v=None;i+=8
        else: v=None;i+=4
        yield t>>3,v
def packed(b,r):
    i,e=r;o=[]
    while i<e: v,i=vi(b,i);o.append(v)
    return o
def blob_at(off):
    n=1_200_000; d=rng(off,n)
    m=-1
    while 1:
        m=d.find(b'\x0a\x07OSMData',m+1)
        if m<0: off+=len(d)-20; d=rng(off,n*3); m=-1; continue
        if m>=4 and struct.unpack('>I',d[m-4:m])[0]<64: break
    hl=struct.unpack('>I',d[m-4:m])[0]; size=[v for f,v in fields(d,m,m+hl) if f==3][0]
    a=m+hl
    if a+size>len(d): d=d+rng(off+len(d),a+size-len(d)+1)
    z=[v for f,v in fields(d,a,a+size) if f==3][0]
    return off+m-4,off+a+size,zlib.decompress(d[z[0]:z[1]])
def ways(b):
    st=None;W=[];kind=None
    for f,v in fields(b):
        if f==1: st=v
        elif f==2:
            for g,w in fields(b,*v):
                if g==3: kind='w';W.append(w)
                elif g in(1,2): kind='n'
                elif g==4: kind='r'
    return kind,st,W
wid=lambda b,w:next(v for f,v in fields(b,*w) if f==1)
OUT={}
def take(b,st,W,want):
    ids={}
    want=set(want)
    for w in W:
        i=wid(b,w)
        if i in want: ids[i]=w
    if not ids: return
    S=[b[v[0]:v[1]].decode('utf8','replace') for f,v in fields(b,*st) if f==1]
    for i,w in ids.items():
        k=v=()
        for f,x in fields(b,*w):
            if f==2:k=packed(b,x)
            elif f==3:v=packed(b,x)
        OUT[i]={S[a]:S[c] for a,c in zip(k,v)}
def probe(off):
    a,e,b=blob_at(int(off)); kind,st,W=ways(b)
    if kind=='n': return a,e,-1,-1,None
    if kind=='r': return a,e,1<<60,1<<60,None
    return a,e,wid(b,W[0]),wid(b,W[-1]),(b,st,W)
# lo/hi brackets: (byte end, last id) .. (byte start, first id)
def job(lo,hi,want,depth=0):
    """returns list of follow-up jobs"""
    if not want or lo[0]>=hi[0]: return []
    mid=want[len(want)//2]
    if lo[1]<0 or hi[1]>=1<<59: x=(lo[0]+hi[0])/2
    else:
        x=lo[0]+(hi[0]-lo[0])*(mid-lo[1])/max(1,hi[1]-lo[1])-900_000
        if depth%4==3: x=(lo[0]+hi[0])/2
    x=min(max(x,lo[0]),max(lo[0],hi[0]-10))
    a,e,i0,i1,p=probe(x)
    if a>=hi[0]:
        if x<=lo[0]+1: return []
        a,e,i0,i1,p=probe(lo[0])
        if a>=hi[0]: return []
    in_=[w for w in want if i0<=w<=i1]
    if p and in_: take(*p,in_)
    return [(lo,(a,i0),[w for w in want if w<i0],depth+1),((e,i1),hi,[w for w in want if w>i1],depth+1)]
t=time.time(); Q=[((SIZE*.3,-1),(SIZE,1<<60),T,0)]
from concurrent.futures import wait,FIRST_COMPLETED
with ThreadPoolExecutor(40) as ex:
    run={ex.submit(job,*q) for q in Q}; last=0
    while run:
        done,run=wait(run,return_when=FIRST_COMPLETED)
        for d in done:
            for j in d.result():
                if j[2]: run.add(ex.submit(job,*j))
        if time.time()-last>15: last=time.time(); print(round(last-t),'s found',len(OUT),'jobs',len(run),'MB',bytes_[0]>>20,'req',bytes_[1],flush=True)
json.dump(OUT,open('data/osm_tags.json','w'),ensure_ascii=False)
import collections
print('done',len(OUT),'of',len(T),round(time.time()-t),'s')
if len(OUT)<len(T)*.97: raise SystemExit('too many roads missing from the lane source')
H=[o for o in OUT.values() if 'highway' in o]
for c in sorted({o['highway'] for o in H}): 
    q=[o for o in H if o['highway']==c]; print(c,len(q),'lanes',sum('lanes' in o for o in q),'turn',sum(any(k.startswith('turn:lanes') for k in o) for o in q),'round',sum(o.get('junction') in('roundabout','circular') for o in q))

