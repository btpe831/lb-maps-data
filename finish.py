# Adds roundabouts, tests the finished map, and packs it for the app. Stops with an error if anything looks wrong.
import json, math, heapq, gzip, hashlib, os, sys, time
REV=int(open('fixed/revision').read()); FORMAT=1
D=json.load(open('out/lebanon.json')); P=json.load(open('out/places.json')); ST=json.load(open('out/stats.json')); S=json.load(open('data/sources.json'))
E=D['edges']; geo=[[(q[i]/2,q[i+1]/2) for i in range(0,len(q),2)] for q in (e[5] for e in E)]
ln=[max(sum(math.dist(a,b) for a,b in zip(p,p[1:])),.5) for p in geo]
head=lambda d:E[d>>1][0] if d&1 else E[d>>1][1]
out=[[] for _ in range(D['nodes'])]
for i,e in enumerate(E):
    if e[4]&8: out[e[0]].append(i*2)
    if e[4]&16: out[e[1]].append(i*2+1)
bans={tuple(b) for b in D['bans']}
nexts=lambda a:[b for b in out[head(a)] if b^1!=a and (a>>1,head(a),b>>1) not in bans]
one=lambda d:E[d>>1][4]&24!=24
tun=lambda d:E[d>>1][4]&2
pts=lambda d:geo[d>>1][::-1] if d&1 else geo[d>>1]
# roundabouts: round, one-way loops driven anticlockwise
seen=set(); R=[]
for i,e in enumerate(E):
    if ln[i]>420: continue
    for s in [i*2]*bool(e[4]&8)+[i*2+1]*bool(e[4]&16):
        if not one(s) or tun(s): continue
        st=[(s,[s],ln[i])]; n=0
        while st and n<3000:
            n+=1; d,p,m=st.pop()
            for b in nexts(d):
                if not one(b) or tun(b): continue
                if b==s:
                    pl=[q for x in p for q in pts(x)]; A=sum(a[0]*q[1]-q[0]*a[1] for a,q in zip(pl,pl[1:]+pl[:1]))/2
                    if A>0 and (4*math.pi*A/(m*m)>.92 and m>60 or all(E[x>>1][4]&32 for x in p) and m>25):
                        k=tuple(sorted(x>>1 for x in p))
                        if k not in seen: seen.add(k); R.append(p)
                    continue
                if b in p or m+ln[b>>1]>420 or len(p)>16: continue
                st.append((b,p+[b],m+ln[b>>1]))
D['rings']=R
# ---- tests
bad=[]; X0,Y0,KX,KY=D['origin']
def ok(c,m): print('ok  ' if c else 'FAIL',m,flush=True); c or bad.append(m)
N=dict(roads=len(E),places=len(P['p']),lanes=sum(1 for e in E if e[2]<5 and e[6]),roundabouts=len(R),limits=len(D['limits']),tunnels=sum(1 for e in E if e[4]&2),km=round(sum(ln)/1000))
low=dict(roads=200000,places=35000,lanes=9000,roundabouts=200,limits=3000,tunnels=100,km=20000)
old=json.load(open('latest.json'))['counts'] if os.path.exists('latest.json') else None
for k,v in N.items():
    ok(v>=low[k],f'{k}: {v}')
    if old: ok(.88*old[k]<=v<=1.3*old[k]+20,f'{k}: was {old[k]}, now {v}')
ok(ST['closed']>50,f"closed roads left out: {ST['closed']}, unfinished km: {ST['unfinished_km']}")
T=[t[0] for t in P['types']].index('area'); A={p[0].split(' (')[0]:p for p in P['p'] if p[1]==T}
for t in 'Beirut,Tripoli,Sidon,Tyre,Zahle,Jounieh,Jbeil,Baalbek,Nabatieh,Aley,Baabda'.split(','): ok(t in A,'town '+t)
def near(lon,lat):
    x,y=(lon-X0)*KX,(lat-Y0)*KY; best=(1e9,0)
    for i,p in enumerate(geo):
        if E[i][4]&2 or abs(p[0][0]-x)>1500 or abs(p[0][1]-y)>1500: continue
        for a,b in zip(p,p[1:]):
            dx,dy=b[0]-a[0],b[1]-a[1]; u=max(0,min(1,((x-a[0])*dx+(y-a[1])*dy)/(dx*dx+dy*dy or 1))); d=math.hypot(a[0]+dx*u-x,a[1]+dy*u-y)
            if d<best[0]: best=(d,i)
    return best[1]
def route(a,b):
    W=D['speeds']; H=[]; g={}
    for d in [a*2]*bool(E[a][4]&8)+[a*2+1]*bool(E[a][4]&16): g[d]=(ln[a]/W[E[a][2]],ln[a]); heapq.heappush(H,(g[d][0],d))
    done=set()
    while H:
        c,d=heapq.heappop(H)
        if d in done: continue
        done.add(d)
        if d>>1==b: return g[d][1]/1000
        for n in nexts(d):
            v=c+ln[n>>1]/W[E[n>>1][2]]
            if n not in g or v<g[n][0]: g[n]=(v,g[d][1]+ln[n>>1]); heapq.heappush(H,(v,n))
Q=dict(beirut=(35.5055,33.8960),tripoli=(35.8497,34.4367),tyre=(35.2038,33.2705),zahle=(35.9020,33.8463),airport=(35.4930,33.8250),aley=(35.5990,33.8060),baalbek=(36.2110,34.0060),nabatieh=(35.4840,33.3780))
at={k:near(*v) for k,v in Q.items()}
for a,b,lo,hi in [('beirut','tripoli',76,95),('tripoli','beirut',76,95),('tyre','beirut',72,95),('beirut','tyre',72,95),('airport','zahle',42,64),('zahle','beirut',44,64),('aley','beirut',13,26),('beirut','aley',13,26),('beirut','baalbek',75,100),('nabatieh','beirut',58,85)]:
    k=route(at[a],at[b]); ok(k and lo<=k<=hi,f'{a} to {b}: {k and round(k,1)} km')
if bad: sys.exit(f'{len(bad)} checks failed, nothing released')
# ---- pack
json.dump(D,open('out/lebanon.json','w'),ensure_ascii=False,separators=(',',':'))
F={}
for n in ('lebanon.json','places.json'):
    raw=open('out/'+n,'rb').read(); z=gzip.compress(raw,9,mtime=0); open(f'out/{n}.gz','wb').write(z); F[n]=dict(file=n+'.gz',size=len(z),raw=len(raw),sha256=hashlib.sha256(z).hexdigest())
date=S['overture'].split('.')[0]; M=dict(format=FORMAT,code=int(date.replace('-',''))*100+REV,date=date,files=F,counts=N)
json.dump(M,open('out/map.json','w'),indent=1); print(M['code'],{k:v['size'] for k,v in F.items()})
