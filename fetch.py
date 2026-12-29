# Finds the newest open map releases and downloads the parts for Lebanon.
import pyarrow.dataset as ds, pyarrow.fs as fs, pyarrow.compute as pc, pyarrow.parquet as pq, json, os, re, sys, time, urllib.request as u
from concurrent.futures import ThreadPoolExecutor
from shapely import wkb; from shapely.prepared import prep
OV='https://overturemaps-us-west-2.s3.us-west-2.amazonaws.com/'; OS='https://osm-planet-eu-central-1.s3.eu-central-1.amazonaws.com/'
def text(url): return u.urlopen(url,timeout=60).read().decode()
def newest():
    r=max(re.findall(r'<Prefix>release/(\d{4}-\d\d-\d\d\.\d+)/</Prefix>',text(OV+'?list-type=2&prefix=release/&delimiter=/')))
    y=max(re.findall(r'<Prefix>planet/pbf/(\d{4})/</Prefix>',text(OS+'?list-type=2&prefix=planet/pbf/&delimiter=/')))
    k=[]
    for q in (y,str(int(y)-1)):
        k=re.findall(r'<Key>(planet/pbf/\d{4}/planet-\d{6}\.osm\.pbf)</Key><LastModified>[^<]*</LastModified>.*?<Size>(\d+)</Size>',text(OS+f'?list-type=2&prefix=planet/pbf/{q}/'),re.S)
        if k: break
    k=max(k); return dict(overture=r,osm=OS+k[0],osm_size=int(k[1]))
if __name__=='__main__':
    os.makedirs('data',exist_ok=True); os.makedirs('out',exist_ok=True)
    S=newest(); json.dump(S,open('data/sources.json','w')); print(S,flush=True)
    if '--find' in sys.argv: raise SystemExit
    f=fs.S3FileSystem(anonymous=True,region='us-west-2'); b=lambda k:pc.field('bbox',k)
    P=prep(wkb.loads(open('fixed/lebanon-border.wkb','rb').read()).buffer(.003))
    def get(path,cols,out,box=(35.08,33.04,36.65,34.70),clip=False,extra=None):
        t=time.time(); d=ds.dataset(f"overturemaps-us-west-2/release/{S['overture']}/{path}",filesystem=f,format='parquet')
        gone=[c for c in cols if c not in d.schema.names]
        if gone: raise SystemExit(f'{path} no longer has {gone}')
        q=(b('xmin')<box[2])&(b('xmax')>box[0])&(b('ymin')<box[3])&(b('ymax')>box[1])
        if extra is not None: q=q&extra
        x=d.to_table(columns=cols,filter=q)
        if clip: x=x.filter([P.contains(wkb.loads(g.as_py())) for g in x['geometry']])
        pq.write_table(x,'data/'+out); print(out,x.num_rows,round(time.time()-t),'s',flush=True)
    J=[('theme=transportation/type=segment/',['id','geometry','subtype','class','subclass','names','connectors','road_flags','access_restrictions','prohibited_transitions','speed_limits','sources'],'seg.parquet'),
     ('theme=base/type=water/',['id','geometry','subtype','class','names'],'water.parquet'),
     ('theme=base/type=land_use/',['id','geometry','subtype','class','names'],'lu.parquet'),
     ('theme=divisions/type=division_area/',['id','geometry','subtype','class','names','country','region'],'div.parquet')]
    with ThreadPoolExecutor(3) as p:
        w=[p.submit(get,*j) for j in J]
        w.append(p.submit(get,'theme=places/type=place/',['geometry','names','confidence','addresses','taxonomy','basic_category','operating_status','bbox'],'poi.parquet',clip=True))
        w.append(p.submit(get,'theme=divisions/type=division/',['geometry','names','subtype','class','country'],'divpt.parquet',extra=pc.field('country')=='LB'))
        for x in w: x.result()
