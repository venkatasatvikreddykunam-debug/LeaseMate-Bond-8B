"""Bounded, source-linked housing discovery and HTML evidence extraction."""
import json
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from urllib.parse import urljoin, urlparse, urlunparse
from bs4 import BeautifulSoup


def canonical(url):
    p = urlparse(url)
    return urlunparse((p.scheme, p.netloc.lower(), p.path.rstrip('/') or '/', '', p.query, ''))


def walk(value):
    if isinstance(value, list):
        for item in value:
            yield from walk(item)
    elif isinstance(value, dict):
        yield value
        for item in value.values():
            yield from walk(item)


def parse_page(data, url):
    soup = BeautifulSoup(data, 'html.parser')
    title = (soup.title.get_text(' ', strip=True) if soup.title else url)[:300]
    objects = []
    for script in soup.select('script[type="application/ld+json"]')[:12]:
        try:
            objects.extend(walk(json.loads(script.get_text())))
        except (ValueError, TypeError, RecursionError):
            continue
    photos, pdfs, children = [], [], []
    rent, city = None, None
    rental_types = {'apartment','house','singlefamilyresidence','residence','accommodation','realestatelisting','apartmentcomplex','product'}
    def asset(value, label, origin):
        values = value if isinstance(value, list) else [value]
        for entry in values:
            src = entry.get('contentUrl', entry.get('url','')) if isinstance(entry,dict) else entry
            if not isinstance(src,str) or not src.strip(): continue
            src = urljoin(url, src)
            if not src.startswith('https://') or re.search(r'logo|favicon|sprite|tracking|avatar|icon|floor.?plan',src+' '+label,re.I): continue
            if src not in [x['url'] for x in photos]:
                photos.append({'url':src,'label':label[:160] or 'Property image; room identity unverified','provenance':origin})
    for obj in objects:
        kind = obj.get('@type', [])
        kinds = {str(x).lower() for x in (kind if isinstance(kind,list) else [kind])}
        if kinds & rental_types:
            asset(obj.get('image',[]),obj.get('name',''), 'property JSON-LD image')
        if isinstance(obj.get('addressLocality'),str): city=obj['addressLocality'][:100]
        period=str(obj.get('unitText',obj.get('unitCode',''))).lower()
        if period in {'month','monthly','mon','per month'} and obj.get('priceCurrency','USD')=='USD':
            try:
                value=float(str(obj.get('price','')).replace(',',''))
                if 0<value<1000000:rent=value
            except (ValueError,TypeError):pass
    for tag in soup.select('main img, article img, [class*="gallery"] img, [class*="photo"] img')[:80]:
        label=tag.get('alt','')
        try:
            if int(tag.get('width',500))<250 or int(tag.get('height',300))<150:continue
        except (ValueError,TypeError):pass
        asset(tag.get('data-src') or tag.get('src') or '',label,'page image; property association unverified')
    for a in soup.select('a[href]')[:400]:
        target=urljoin(url,a['href']);label=a.get_text(' ',strip=True)[:200]
        if not target.startswith('https://'):continue
        if re.search(r'\.pdf(?:[?#]|$)',target,re.I) and re.search(r'lease|rental agreement|tenancy|resident agreement',label+' '+target,re.I) and not re.search(r'application|brochure|privacy',label+' '+target,re.I):
            pdfs.append({'url':target,'label':label or 'Public lease-related PDF','relationship':'Linked public document; applicability and signature not established'})
        elif urlparse(target).hostname==urlparse(url).hostname and re.search(r'apartment|rental|property|listing|floorplan|available',label+' '+urlparse(target).path,re.I):
            children.append(target)
    for tag in soup(['script','style','nav','footer','header']):tag.decompose()
    lines=[x.strip() for x in soup.get_text('\n',strip=True).splitlines() if x.strip()]
    terms=[x[:500] for x in lines if re.search(r'lease|deposit|utilit|pet policy|sublet|consent|minimum term',x,re.I)][:12]
    availability=[x[:300] for x in lines if re.search(r'available now|availability|available from|fully leased|no availability|sold out',x,re.I)][:4]
    # A page is only a candidate when its source identifies a concrete property.
    property_objects=[o for o in objects if set(str(x).lower() for x in (o.get('@type') if isinstance(o.get('@type'),list) else [o.get('@type','')])) & (rental_types-{'product'})]
    address=next((o.get('address') for o in property_objects if o.get('address')),None)
    candidate=bool(address or (property_objects and rent is not None))
    return {'title':title,'city':city,'monthly_rent':rent,'source_url':url,
            'is_property_candidate':candidate,'address':address,
            'photo_urls':[x['url'] for x in photos[:6]],'photo_sources':photos[:6],
            'lease_pdf_sources':list({x['url']:x for x in pdfs}.values())[:2],
            'lease_web_terms':[{'quote':x,'source_url':url,'kind':'advertised terms, not a lease'} for x in terms],
            'availability':{'status':'source text only; not independently confirmed' if availability else 'unknown','quotes':availability,'checked_at':datetime.now(timezone.utc).isoformat()},
            'listing_links':list(dict.fromkeys(children))[:4], 'excerpt':' '.join(lines)[:4000],
            'warning':'Confirm availability, location, currency and applicable lease with the property. Nearby distance is not measured; images may show shared amenities or exterior areas.'}


def discover(query):
    import services
    searches=[query+' Return 9 distinct property listing URLs, with property names. No image URLs or social-media group pages. Current rental listings official availability photos',
              query+' apartments rooms sublets property management',
]
    def one(q):
        try:return {'query':q,'sources':services.discover_listings(q)}
        except Exception as exc:return {'query':q,'sources':[],'error_type':type(exc).__name__}
    with ThreadPoolExecutor(max_workers=3) as pool: attempts=list(pool.map(one,searches))
    # Round robin across strategies; avoid one website filling every result slot.
    leads=[];seen=set();hosts={}
    for i in range(12):
        for attempt in attempts:
            sources=attempt['sources']
            if i>=len(sources):continue
            item=sources[i];url=canonical(item['url']);host=urlparse(url).hostname
            if url not in seen and hosts.get(host,0)<3:
                leads.append(item);seen.add(url);hosts[host]=hosts.get(host,0)+1
    return leads[:12],attempts
