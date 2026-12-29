import pyarrow.parquet as pq, json, re, math, collections, unicodedata
from shapely import wkb
X0,Y0=35.51,33.88; KX=111320*math.cos(math.radians(Y0)); KY=110900
# group: [English, Arabic, icon, keywords]
G=[('petrol','Petrol station','محطة بنزين'),('pharmacy','Pharmacy','صيدلية'),('hospital','Hospital','مستشفى'),('clinic','Clinic','عيادة'),('dentist','Dentist','طبيب أسنان'),('bank','Bank','بنك'),('super','Supermarket','سوبرماركت'),('bakery','Bakery','فرن'),('restaurant','Restaurant','مطعم'),('cafe','Café','قهوة'),('bar','Bar','بار'),('hotel','Hotel','أوتيل'),('parking','Parking','موقف'),('mall','Mall','مول'),('garage','Car service','كاراج'),('school','School','مدرسة'),('uni','University','جامعة'),('mosque','Mosque','جامع'),('church','Church','كنيسة'),('gym','Gym','جيم'),('beauty','Beauty and hair','صالون'),('gov','Government','دائرة رسمية'),('embassy','Embassy','سفارة'),('park','Park','حديقة'),('beach','Beach','بحر'),('culture','Museum or arts','متحف'),('shop','Shop','محل'),('office','Business','شركة'),('place','Place','مكان'),('area','Area','منطقة')]
ix={g[0]:i for i,g in enumerate(G)}
R=[('petrol',r'gas_station|fuel'),('pharmacy',r'pharmac|drug_store'),('dentist',r'dent(al|ist)|orthodon'),('hospital',r'hospital|emergency_room'),('clinic',r'clinic|doctor|medic|health|surgery|outpatient|diagnos|laborator|physical_medicine|womens_care|therap'),('bank',r'^bank|bank_|atm|credit_union|money_transfer'),('super',r'supermarket|grocery|convenience_store|warehouse_club|minimarket'),('bakery',r'baker|patisserie|dessert|pastry'),('cafe',r'cafe|coffee|tea_room|juice'),('restaurant',r'restaurant|eatery|food_service|pizza|sandwich|food_and_drink'),('bar',r'\bbar\b|pub$|lounge|dance_club|nightclub'),('hotel',r'hotel|lodging|hostel|resort|guest'),('parking',r'parking'),('mall',r'shopping_mall|department_store'),('garage',r'automotive|auto_|vehicle|car_|tire|motorcycle'),('uni',r'college|university|campus'),('school',r'school|preschool|kindergarten|education|tutoring|place_of_learning'),('mosque',r'muslim|mosque'),('church',r'christian|church|cathedral'),('gym',r'gym|fitness|sport|stadium|yoga|pilates|swimming'),('embassy',r'embassy|consulate'),('gov',r'government|police|post_office|courthouse|town_hall|fire_station|civic'),('beach',r'beach'),('park',r'\bpark\b|garden$|plaza'),('culture',r'museum|gallery|theat|library|cultural|historic|arts_and|music_venue'),('beauty',r'beauty|salon|barber|spa\b|personal_or'),('shop',r'store|shop|retail|market'),('office',r'service|office|business|b2b|firm|agency|manufactur|supplier|organization|contractor|dealer|company|estate')]
isar=lambda s:any('\u0600'<=c<='\u06ff' for c in s)
def grp(ks):
    for k in ks:
        for g,p in R:
            if k and re.search(p,k): return g
    return 'place'
clean=lambda s:re.sub(r'\s+',' ',re.sub(r'[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F\u200b-\u200f*•™®]','',s or '')).strip(' -,.|')
def norm(s): return re.sub(r'[^a-z0-9\u0600-\u06ff]','',''.join(c for c in unicodedata.normalize('NFD',s.lower()) if not unicodedata.combining(c)))
from shapely.prepared import prep
from shapely.geometry import Point
LB=prep(wkb.loads(open('fixed/lebanon-border.wkb','rb').read()).buffer(.003))
O=[]
for r in pq.read_table('data/poi.parquet').to_pylist():
    if r['confidence']<.4 or r['operating_status'] in('permanently_closed','temporarily_closed'): continue
    n=clean(r['names']['primary']); 
    if len(n)<2 or len(n)>70 or re.search(r'https?:|www\.|@|\+?961|contract signed|test page',n,re.I): continue
    tx=r['taxonomy'] or {}; g=grp([tx.get('primary'),r['basic_category']])
    if re.search(r'pharmac|صيدلي',n,re.I) and g in('clinic','shop','place','office','hospital','beauty'): g='pharmacy'
    a=clean(((r['addresses'] or [{}])[0] or {}).get('freeform'))[:44]
    if re.fullmatch(r'[\d\s,/-]*|beirut|بيروت|lebanon',a.lower()): a=''
    c=dict(r['names']['common'] or []); alt=next((v for v in (c.get('ar'),c.get('en')) if v and v!=n),'')
    O.append([n,ix[g],round((r['bbox']['xmin']-X0)*KX),round((r['bbox']['ymin']-Y0)*KY),round(r['confidence']*100),alt,a])
LU={'park':'park','garden':'park','school':'school','university':'uni','college':'uni','hospital':'hospital','plaza':'park','beach_resort':'beach','beach':'beach','resort':'beach','stadium':'gym','pitch':'gym','cemetery':'place'}
for r in pq.read_table('data/lu.parquet').to_pylist():
    nm=r['names']
    if not nm or not nm['primary']: continue
    c=dict(nm['common'] or []); p=wkb.loads(r['geometry']).representative_point()
    if not LB.contains(p): continue
    en=c.get('en') or c.get('fr') or ('' if isar(nm['primary']) else nm['primary']); ar=c.get('ar') or (nm['primary'] if isar(nm['primary']) else '')
    O.append([en or ar,ix[LU.get(r['class'],'place')],round((p.x-X0)*KX),round((p.y-Y0)*KY),97,ar if en else '',''])
for r in pq.read_table('data/div.parquet').to_pylist():
    nm=r['names']; c=dict(nm['common'] or []); p=nm['primary']; pt=wkb.loads(r['geometry']).representative_point()
    if not p or not LB.contains(pt) or r['country']!='LB': continue
    if r['subtype'] in('country','region','county'): continue
    en=c.get('en') or c.get('fr') or ('' if isar(p) else p); ar=c.get('ar') or (p if isar(p) else ''); fr=c.get('fr') or ''
    en=clean(re.sub(r'^(El|Al) Hamra$','Hamra',en)); ar=clean(re.sub('[\u200e\u200f]','',ar))
    O.append([en or ar,ix['area'],round((pt.x-X0)*KX),round((pt.y-Y0)*KY),100 if r['subtype'] in('neighborhood','macrohood','microhood') else 98,ar if en else '',fr if norm(fr)!=norm(en) else ''])
for r in pq.read_table('data/divpt.parquet').to_pylist():
    nm=r['names']; c=dict(nm['common'] or []); p=nm['primary']; g=wkb.loads(r['geometry'])
    if r['class'] not in('city','town','village','hamlet') and r['subtype'] not in('neighborhood','macrohood'): continue
    if not LB.contains(g): continue
    en=clean(c.get('en') or c.get('fr') or ('' if isar(p) else p)); ar=clean(re.sub('[\u200e\u200f]','',c.get('ar') or (p if isar(p) else '')))
    x=round((g.x-X0)*KX); y=round((g.y-Y0)*KY)
    # already there under the same Arabic name from the outline list: skip unless it is a city or town
    if r['class'] not in('city','town') and any(o[1]==ix['area'] and math.hypot(o[2]-x,o[3]-y)<1500 and (norm(o[5])==norm(ar) or norm(o[0])==norm(en)) for o in O): continue
    if r['class'] in('city','town'): O[:]=[o for o in O if not(o[1]==ix['area'] and math.hypot(o[2]-x,o[3]-y)<2500 and ar and norm(o[5])==norm(ar))]
    O.append([en or ar,ix['area'],x,y,100,ar if en else '',''])
AL={'Jbeil':'Jbeil (Byblos)','Sidon':'Sidon (Saida)','Tyre':'Tyre (Sour)'}
for o in O:
    if o[1]==ix['area'] and o[0] in AL: o[0]=AL[o[0]]
O.sort(key=lambda o:-o[4]); seen=collections.defaultdict(list); K=[]
for o in O:
    k=norm(o[0]); 
    if not k or any(math.hypot(o[2]-q[2],o[3]-q[3])<(1500 if o[1]==ix['area'] else 400) and (o[1]==q[1] or o[1]!=ix['area']) for q in seen[k]): continue
    seen[k].append(o); K.append(o)
json.dump(dict(types=[list(g) for g in G],p=K),open('out/places.json','w'),ensure_ascii=False,separators=(',',':'))
print('cities',[r['names'] and dict(r['names']['common'] or []).get('en') for r in pq.read_table('data/divpt.parquet').to_pylist() if r['class']=='city']); print(len(O),len(K)); print(collections.Counter(G[o[1]][0] for o in K).most_common())
