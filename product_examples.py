"""Learn product layouts from a user-selected sample of WooCommerce products."""
import json
import re
import secrets
from collections import Counter
from datetime import datetime, timezone
from difflib import SequenceMatcher
from functools import lru_cache

from flask import Blueprint, jsonify, request

EXTRA_FIELDS = {
    'attributes','default_attributes','virtual','weight','dimensions','shipping_class',
    'tax_status','tax_class','stock_status','manage_stock','sold_individually',
    'reviews_allowed','catalog_visibility','featured','purchase_note','menu_order','backorders','low_stock_amount'
}
BASE_SCAN_FIELDS = {'name','slug','description','short_description','categories','tags','images',
                    'regular_price','sale_price','sku','stock_quantity','downloadable','downloads'}
UNIQUE_FIELDS = {'sku','stock_quantity','downloads','downloadable','images','name','slug',
                 'description','short_description','regular_price','sale_price','categories',
                 'tags','status','type','meta_data'}
SEO_META = {'_yoast_wpseo_title','_yoast_wpseo_metadesc','rank_math_title','rank_math_description'}

def present(value):
    return value is not None and value != '' and value != [] and value != {}

def normalize(text):
    return str(text or '').translate(str.maketrans('يىكۀة','ییکهه')).casefold().replace('\u200c',' ')

def product_query(it):
    return re.sub(r'\.(?:jpe?g|png|webp|tiff?|bmp)$','',str(it.get('filename','')),flags=re.I)

def tokens(text):
    return set(re.findall(r'[\w]+', normalize(text), re.UNICODE))

def writable_attributes(values):
    out = []
    for a in values if isinstance(values, list) else []:
        if not isinstance(a, dict): continue
        out.append({k:a[k] for k in ('id','name','position','visible','variation','options') if k in a})
    return out

def sample_product(p, meta_keys):
    keys = EXTRA_FIELDS | {'id','name','slug','type','description','short_description','categories',
                            'tags','regular_price','sale_price','downloadable'}
    result = {k:p[k] for k in keys if k in p}
    result['attributes'] = writable_attributes(result.get('attributes', []))
    result['categories'] = [{k:c[k] for k in ('id','name','slug') if k in c}
                            for c in result.get('categories',[]) if isinstance(c,dict)]
    result['tags'] = [{k:t[k] for k in ('id','name','slug') if k in t}
                      for t in result.get('tags',[]) if isinstance(t,dict)]
    result['meta'] = {m['key']:m.get('value') for m in p.get('meta_data',[])
                      if isinstance(m,dict) and m.get('key') in meta_keys}
    return result

def similarity(query, product, preferred_categories=()):
    q = normalize(query)
    title = normalize(product.get('name',''))
    slug = normalize(product.get('slug','')).replace('-',' ')
    qt, tt = tokens(q), tokens(title+' '+slug)
    overlap = len(qt & tt) / max(1, len(qt | tt))
    ratio = max(SequenceMatcher(None,q,title).ratio(), SequenceMatcher(None,q,slug).ratio())
    cats = {c.get('id') for c in product.get('categories',[])}
    category_bonus = .12 if cats & set(preferred_categories) else 0
    return min(1.0, .65*overlap + .35*ratio + category_bonus)

def nearest(products, query, categories=(), limit=5):
    ranked = [(similarity(query,p,categories),p) for p in products if p.get('type') == 'simple']
    return sorted(ranked,key=lambda pair:(-pair[0],pair[1].get('id',0)))[:limit]

def reference_context(matches, meta_keys):
    examples = []
    for score,p in matches[:3]:
        data = {k:p[k] for k in ('name','slug','description','short_description','categories','tags',
                                 'attributes','virtual','downloadable','dimensions','weight','shipping_class',
                                 'tax_status','tax_class','catalog_visibility') if k in p}
        for key in ('description','short_description'):
            if isinstance(data.get(key),str): data[key] = data[key][:3500]
        data['meta'] = {k:v for k,v in p.get('meta',{}).items() if k in meta_keys}
        examples.append(data)
    return examples

def consistent(matches, key, meta=False, minimum=1):
    values = []
    for score,p in matches:
        v = (p.get('meta',{}) if meta else p).get(key)
        if present(v): values.append(v)
    if len(values) < minimum: return None
    first = json.dumps(values[0],sort_keys=True,ensure_ascii=False)
    return values[0] if all(json.dumps(v,sort_keys=True,ensure_ascii=False)==first for v in values) else None

def match_categories(matches, fallback):
    votes = Counter()
    for score,p in matches:
        if score < .24: continue
        for cat in p.get('categories',[]):
            if cat.get('id'): votes[cat['id']] += score
    if not votes: return list(fallback)
    best = votes.most_common(3)
    return [id for id,weight in best if weight >= best[0][1]*.65]

def restrict_attributes(generated, matches):
    """Keep only attribute names/options observed in reference products."""
    known = {}
    for _,p in matches:
        for a in p.get('attributes',[]):
            key = normalize(a.get('name') or str(a.get('id','')))
            known.setdefault(key, {'sample':a,'options':set()})['options'].update(
                normalize(x) for x in a.get('options',[]))
    result = []
    for a in writable_attributes(generated):
        key = normalize(a.get('name') or str(a.get('id','')))
        if key not in known: continue
        original = known[key]['sample']
        options = [x for x in a.get('options',[]) if normalize(x) in known[key]['options']]
        if options:
            result.append({**original, 'options':options})
    return result

def register_examples(app, db, settings, save_settings, wp, item):
    bp = Blueprint('product_examples', __name__)

    def get_scan(id):
        with db() as c:
            row = c.execute('SELECT value FROM example_scans WHERE id=?',(id,)).fetchone()
        if not row: raise ValueError('اسکن پیدا نشد.')
        return json.loads(row[0])

    def save_scan(scan):
        with db() as c:
            c.execute('INSERT INTO example_scans VALUES (?,?) ON CONFLICT(id) DO UPDATE SET value=excluded.value',
                      (scan['id'],json.dumps(scan,ensure_ascii=False)))

    @lru_cache(maxsize=2)
    def products(scan_id):
        with db() as c:
            rows = c.execute('SELECT value FROM example_products WHERE scan_id=?',(scan_id,)).fetchall()
        return [json.loads(row[0]) for row in rows]

    @lru_cache(maxsize=256)
    def ranked(scan_id, query, categories):
        return nearest(products(scan_id),query,categories)

    def active(s):
        id = s.get('active_example_scan')
        if not id: return None
        scan = get_scan(id)
        return scan if scan['site'] == s.get('wp_url') and scan['status'] == 'complete' else None

    @bp.get('/api/product-examples')
    def overview():
        s = settings(); scan = active(s)
        return jsonify(scan=scan, enabled=bool(s.get('use_product_examples')),
                       configured=bool(s.get('profile_configured')),
                       field_keys=s.get('profile_field_keys',[]), meta_keys=s.get('profile_meta_keys',[]),
                       copy_price=bool(s.get('profile_copy_price')),
                       default_meta_keys=sorted(SEO_META | ({s['download_meta_key']} if s.get('download_meta_key') else set())))

    @bp.post('/api/product-examples/scans')
    def start_scan():
        s = settings(); body = request.get_json() or {}
        limit = int(body.get('limit',100))
        if limit < 0: raise ValueError('تعداد نمونه معتبر نیست.')
        status = body.get('status','publish')
        if status not in ('publish','draft','any'): raise ValueError('وضعیت معتبر نیست.')
        meta = {str(k).strip() for k in body.get('meta_keys',[]) if str(k).strip()} | SEO_META
        if s.get('download_meta_key'): meta.add(s['download_meta_key'])
        scan = {'id':secrets.token_hex(12),'site':s.get('wp_url'), 'status':'running',
                'product_status':status,'limit':limit,'page':1,'count':0,'simple_count':0,
                'field_counts':{},'meta_counts':{},'meta_keys':sorted(meta),'type_counts':{},
                'sample_titles':[],'started_at':datetime.now(timezone.utc).isoformat()}
        if not scan['site']: raise ValueError('ابتدا سایت ووکامرس را تنظیم کنید.')
        save_scan(scan)
        return jsonify(scan)

    @bp.post('/api/product-examples/scans/<id>/next')
    def next_page(id):
        scan = get_scan(id); s = settings()
        if scan['status'] != 'running': raise ValueError('این اسکن در حال اجرا نیست.')
        if scan['site'] != s.get('wp_url'): raise ValueError('سایت تنظیم‌شده تغییر کرده است.')
        params = {'per_page':50,'page':scan['page'],'orderby':'date','order':'desc',
                  'status':scan['product_status']}
        response = wp(s,'GET','wc/v3/products',params=params,timeout=60)
        rows = response.json()
        if not isinstance(rows,list): raise ValueError('پاسخ فهرست محصولات معتبر نیست.')
        if scan['limit']: rows = rows[:max(0,scan['limit']-scan['count'])]
        stored = []
        for raw in rows:
            # Public custom fields are useful as examples without a second scan.
            public_keys = {m['key'] for m in raw.get('meta_data',[])
                           if isinstance(m,dict) and isinstance(m.get('key'),str)
                           and not m['key'].startswith('_')}
            p = sample_product(raw,set(scan['meta_keys']) | public_keys)
            scan['meta_keys'] = sorted(set(scan['meta_keys']) | public_keys)
            stored.append(p)
            kind = p.get('type') or 'unknown'
            scan['type_counts'][kind] = scan['type_counts'].get(kind,0)+1
            scan['count'] += 1
            for m in raw.get('meta_data',[]):
                if isinstance(m,dict) and m.get('key') and present(m.get('value')):
                    k = str(m['key'])
                    scan['meta_counts'][k] = scan['meta_counts'].get(k,0)+1
            if kind == 'simple':
                scan['simple_count'] += 1
                if len(scan['sample_titles']) < 10: scan['sample_titles'].append(p.get('name',''))
                for k in EXTRA_FIELDS | BASE_SCAN_FIELDS:
                    if present(raw.get(k)): scan['field_counts'][k] = scan['field_counts'].get(k,0)+1
        with db() as c:
            c.executemany('INSERT OR REPLACE INTO example_products VALUES (?,?,?)',
                          [(id,int(p['id']),json.dumps(p,ensure_ascii=False)) for p in stored])
        total_pages = response.headers.get('X-WP-TotalPages')
        done = not rows or (scan['limit'] and scan['count'] >= scan['limit'])
        if total_pages is not None: done = done or scan['page'] >= int(total_pages)
        else: done = done or len(rows) < 50
        if done:
            scan['status'] = 'complete'
            scan['completed_at'] = datetime.now(timezone.utc).isoformat()
            scan['suggested_fields'] = sorted(k for k in scan['field_counts'] if k in EXTRA_FIELDS
                                             and (not s.get('wp_schema') or k in {f['key'] for f in s['wp_schema']}))
            save_scan(scan)
            s['active_example_scan'] = id
            save_settings(s)
        else:
            scan['page'] += 1; save_scan(scan)
        return jsonify(scan)

    @bp.post('/api/product-examples/scans/<id>/cancel')
    def cancel_scan(id):
        scan = get_scan(id)
        if scan['status'] == 'running':
            scan['status'] = 'cancelled'; save_scan(scan)
            with db() as c: c.execute('DELETE FROM example_products WHERE scan_id=?',(id,))
        return jsonify(ok=True)

    @bp.post('/api/product-examples/config')
    def configure():
        s = settings(); scan = active(s); body = request.get_json() or {}
        if not scan: raise ValueError('ابتدا محصولات سایت را اسکن کنید.')
        fields = set(body.get('field_keys',[]))
        meta = set(body.get('meta_keys',[]))
        if not fields <= set(scan.get('suggested_fields',[])):
            raise ValueError('فیلد انتخاب‌شده در نمونه‌ها موجود نیست.')
        if not meta <= set(scan.get('meta_keys',[])):
            raise ValueError('برای این متاها اسکن را با نام کلیدها تکرار کنید.')
        s['use_product_examples'] = bool(body.get('enabled',True))
        s['profile_configured'] = True
        s['profile_copy_price'] = bool(body.get('copy_price',False))
        s['profile_field_keys'] = sorted(fields); s['profile_meta_keys'] = sorted(meta)
        previous = set(s.get('profile_added_fields',[]))
        existing = set(s.get('field_keys',[]))
        added = fields - (existing - previous)
        s['field_keys'] = sorted((existing - previous) | fields)
        s['profile_added_fields'] = sorted(added)
        save_settings(s)
        return jsonify(ok=True)

    @bp.get('/api/product-examples/match/<id>')
    def match(id):
        s = settings(); scan = active(s)
        if not scan: raise ValueError('ابتدا محصولات سایت را اسکن کنید.')
        it = item(id)
        matches = ranked(scan['id'],product_query(it),tuple(s.get('category_ids',[])))
        return jsonify(matches=[{'id':p['id'],'name':p.get('name',''),'score':round(score,3)}
                                for score,p in matches])

    def context(s, it):
        scan = active(s)
        if not scan or not s.get('use_product_examples') or not scan.get('simple_count'): return None
        catalog = products(scan['id'])
        categories = {}
        for product in catalog:
            if product.get('type') != 'simple': continue
            for category in product.get('categories',[]):
                if category.get('id') and category.get('name'):
                    categories[category['id']] = category
        matches = ranked(scan['id'],product_query(it),tuple(s.get('category_ids',[])))
        related = [(score,p) for score,p in matches if score >= max(.24,matches[0][0]*.65)] if matches else []
        return {'matches':matches,'related':related,'fields':set(s.get('profile_field_keys',[])),
                'meta_keys':set(s.get('profile_meta_keys',[])), 'categories':categories}

    app.register_blueprint(bp)
    return context
