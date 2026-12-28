"""Create a WooCommerce draft from one live product and prepare its replacement."""
import re
import unicodedata
import html
import time
from pathlib import Path

from product_templates import (template_snapshot, companion, safe_static_key, usable_meta, filled)
from product_preview import product_links


def read_product(wp, s, path):
    # Read-after-write checks must receive the current edit representation.
    return wp(s,'GET',path,params={'context':'edit','_':str(time.time_ns())}).json()


def words(value):
    value = unicodedata.normalize('NFKC', html.unescape(str(value or '')))
    value = value.translate(str.maketrans('يىك', 'ییک')).casefold()
    return set(re.findall(r'\w+', value.replace('_', ' ').replace('-', ' ')))


def candidates(s, wp, query='', preferred=0):
    """Read a small live result set, without building a catalog index."""
    if preferred:
        p = read_product(wp,s,f'wc/v3/products/{int(preferred)}')
        if p.get('type') not in ('simple', 'external') or p.get('status') != 'publish':
            raise ValueError('محصول الگو باید منتشرشده و از نوع ساده یا خارجی باشد.')
        return [p]
    query = str(query or '').strip()
    params = {'status':'publish', 'per_page':30, 'orderby':'date', 'order':'desc'}
    rows = wp(s, 'GET', 'wc/v3/products', params={**params, **({'search':query} if query else {})}).json()
    if not any(p.get('type') in ('simple','external') for p in rows) and query:
        rows = wp(s, 'GET', 'wc/v3/products', params=params).json()
    rows = [p for p in rows if p.get('type') in ('simple','external') and p.get('status') == 'publish']
    wanted = words(query)
    cats = set(map(int,s.get('category_ids') or []))
    def score(p):
        names = words(p.get('name')) | words(p.get('slug'))
        return (len(wanted & names) / max(1,len(wanted | names)),
                bool(cats & {int(c['id']) for c in p.get('categories',[]) if c.get('id')}), p.get('id',0))
    return sorted(rows, key=score, reverse=True)


def snapshot(product):
    keys = ('id','name','slug','type','description','short_description','categories','tags',
            'attributes','default_attributes','virtual','downloadable','regular_price','sale_price',
            'weight','dimensions','shipping_class','tax_status','tax_class','stock_status',
            'manage_stock','sold_individually','reviews_allowed','catalog_visibility','featured',
            'purchase_note','menu_order','backorders','low_stock_amount',
            'external_url','button_text','sku','stock_quantity','global_unique_id',
            'brands','upsell_ids','cross_sell_ids','download_limit','download_expiry')
    ref = {k:product[k] for k in keys if k in product}
    ref['layout'] = template_snapshot(product)
    return ref


def clear_payload(product, title, media_id):
    """Remove inherited content from the copy while retaining presentation and ACF keys."""
    meta = []
    all_meta = {entry.get('key'):entry.get('value') for entry in product.get('meta_data') or []
                if isinstance(entry,dict) and entry.get('key')}
    for entry in product.get('meta_data') or []:
        if not isinstance(entry,dict): continue
        key, value = entry.get('key',''), entry.get('value')
        if not key or companion(key,value) or safe_static_key(key) or not usable_meta(key,value,all_meta):
            continue
        # WooCommerce can ignore null values. Empty values are writable, and
        # the copy's own metadata ID distinguishes repeated keys.
        empty = [] if isinstance(value,list) else {} if isinstance(value,dict) else ''
        update = {'key':key,'value':empty}
        if entry.get('id'): update['id'] = entry['id']
        meta.append(update)
    payload = {'status':'draft','name':title,'slug':'','description':'','short_description':'',
               'images':[{'id':media_id}],'categories':[],'tags':[],'attributes':[],'default_attributes':[],
               'regular_price':'','sale_price':'','sku':'','downloads':[],
               'virtual':False,'downloadable':False,'manage_stock':False,'stock_quantity':None,
               'upsell_ids':[],'cross_sell_ids':[],'purchase_note':''}
    if product.get('type') == 'external':
        payload.update(external_url='',button_text='دانلود')
    if meta: payload['meta_data'] = meta
    return payload


def write_draft(wp, s, path, payload):
    """Save core fields and metadata separately, checking Woo's returned values."""
    current = read_product(wp,s,path)
    if current.get('status') != 'draft':
        raise ValueError('نسخه تکثیرشده دیگر پیش‌نویس نیست.')
    core = {k:v for k,v in payload.items() if k != 'meta_data'}
    essential_keys = {'name','status','description','short_description','slug','images'}
    essential = {k:v for k,v in core.items() if k in essential_keys}
    rest = {k:v for k,v in core.items() if k not in essential_keys}
    if essential: wp(s,'POST',path,json=essential)
    if rest: wp(s,'POST',path,json=rest)
    entries = payload.get('meta_data') or []
    known = {m.get('key'):m.get('id') for m in current.get('meta_data',[]) if isinstance(m,dict)}
    entries = [{**entry, **({'id':known[entry['key']]} if not entry.get('id') and known.get(entry['key']) else {})}
               for entry in entries if isinstance(entry,dict) and entry.get('key')]
    def matches(product, entry):
        rows = product.get('meta_data') or []
        found = next((m for m in reversed(rows) if isinstance(m,dict) and
                     (m.get('id') == entry['id'] if entry.get('id') else m.get('key') == entry['key'])),None)
        if not found: return False
        actual, expected = found.get('value'), entry.get('value')
        return actual == expected or (not filled(actual) and not filled(expected))
    for offset in range(0,len(entries),5):
        batch = entries[offset:offset+5]
        result = wp(s,'POST',path,json={'meta_data':batch}).json()
        for entry in batch:
            if not matches(result,entry):
                result = wp(s,'POST',path,json={'meta_data':[entry]}).json()
    return read_product(wp,s,path)


def image_query(it):
    return Path(str(it.get('filename') or '')).stem.replace('_',' ').replace('-',' ').strip()


def clone_context(it, s):
    reference = it.get('clone_reference')
    if not reference: return None
    fields = set((reference.get('layout') or {}).get('fields', []))
    categories = {int(c['id']):c for c in s.get('wp_categories',[]) if c.get('id')}
    for c in reference.get('categories',[]):
        if c.get('id'): categories[int(c['id'])] = c
    return {'matches':[(1.0,reference)], 'related':[(1.0,reference)],
            'reference':reference, 'fields':fields,
            'meta_keys':set((reference.get('layout') or {}).get('meta_keys',[])),
            'categories':categories}


def reference_context(matches, unused):
    result = []
    for _,p in matches[:1]:
        row = {k:bool(p.get(k)) for k in ('description','short_description','categories','tags') if k in p}
        row['attribute_names'] = [a.get('name') for a in p.get('attributes',[]) if isinstance(a,dict)]
        result.append(row)
    return result


def restrict_attributes(values, matches):
    """Keep generated options only for attribute names present in the template."""
    known = {str(a.get('name') or a.get('id')) for _,p in matches
             for a in p.get('attributes',[]) if isinstance(a,dict)}
    return [{k:a[k] for k in ('id','name','position','visible','variation','options') if k in a}
            for a in values if isinstance(a,dict) and str(a.get('name') or a.get('id')) in known
            and a.get('options')] if isinstance(values,list) else []


def prepare_clone(s, it, wp, save_item, claim_clone, media, source_id=None):
    """Persist the new ID before clearing the copy so retries reuse the same draft."""
    if not s.get('wp_url') or not s.get('consumer_key') or not s.get('consumer_secret'):
        raise ValueError('ابتدا اتصال ووکامرس را تنظیم کنید.')
    if not s.get('wp_user') or not s.get('wp_password'):
        raise ValueError('برای جایگزینی تصویر، اتصال رسانه وردپرس را نیز تنظیم کنید.')
    if it.get('wp_site') and it['wp_site'] != s['wp_url']:
        raise ValueError('این محصول به سایت دیگری متصل است. تصویر را برای سایت جدید دوباره وارد کنید.')
    if it.get('clone_ready') and it.get('product_id'):
        return it
    if it.get('product_id') and not it.get('clone_id'):
        raise ValueError('این مورد قبلاً در وردپرس ساخته شده است. برای تکثیر تازه تصویر را دوباره وارد کنید.')
    if it.get('clone_state') == 'duplicating' and not it.get('clone_id'):
        raise ValueError('نتیجه تکثیر قبلی نامشخص است. پیش‌نویس‌های وردپرس را بررسی کنید و تصویر را دوباره وارد کنید.')
    if not it.get('clone_id'):
        preferred = source_id or s.get('clone_source_id') or 0
        try: preferred = int(preferred)
        except (ValueError,TypeError): raise ValueError('شناسه محصول الگو معتبر نیست.')
        if preferred < 0: raise ValueError('شناسه محصول الگو معتبر نیست.')
        rows = candidates(s,wp,image_query(it),preferred)
        if not rows: raise ValueError('محصول منتشرشده ساده یا خارجی برای تکثیر پیدا نشد.')
        source = rows[0]
        # Fetch the complete product, including its currently exposed metadata.
        source = read_product(wp,s,f'wc/v3/products/{int(source["id"])}')
        if source.get('type') not in ('simple','external') or source.get('status') != 'publish':
            raise ValueError('محصول الگو باید منتشرشده و از نوع ساده یا خارجی باشد.')
        for key in ('template_plan','template_reference','template_values','template_missing',
                    'product_meta','verification_issues','example_matches','example_warning'):
            it.pop(key,None)
        it['clone_reference'] = snapshot(source)
        it['clone_state'] = 'duplicating'
        it['wp_site'] = s['wp_url']
        claim_clone(it)
        try:
            media_id = media(s,it)
        except Exception:
            it.pop('clone_state',None); save_item(it)
            raise
        # A failed response may still have created a draft. Do not retry blindly.
        try:
            copy = wp(s,'POST',f'wc/v3/products/{int(source["id"])}/duplicate',json={}).json()
        except ValueError as exc:
            if 400 <= getattr(exc, 'status_code', 0) < 500:
                it.pop('clone_state', None)
                save_item(it)
            raise
        copy_id = int(copy.get('id') or 0)
        if not copy_id or copy_id == int(source['id']):
            raise ValueError('شناسه نسخه تکثیرشده معتبر نیست. پیش‌نویس‌های وردپرس را بررسی کنید.')
        it.update(clone_id=copy_id,product_id=copy_id,clone_state='resetting')
        save_item(it)
    copy_id = int(it['clone_id'])
    current = read_product(wp,s,f'wc/v3/products/{copy_id}')
    if current.get('status') != 'draft':
        raise ValueError('نسخه تکثیرشده دیگر پیش‌نویس نیست. وضعیت آن را در وردپرس بررسی کنید.')
    title = image_query(it) or 'محصول جدید'
    media_id = media(s,it)
    reset = clear_payload(current,title,media_id)
    stored = write_draft(wp,s,f'wc/v3/products/{copy_id}',reset)
    cleared = {m['key'] for m in reset.get('meta_data',[])}
    remaining = sorted({m.get('key') for m in stored.get('meta_data',[])
                        if isinstance(m,dict) and m.get('key') in cleared and filled(m.get('value'))})
    image_ids = [x.get('id') for x in stored.get('images',[])]
    if stored.get('status') != 'draft' or stored.get('description') or stored.get('short_description') or image_ids != [media_id] or remaining:
        raise ValueError(f'پاک‌سازی نسخه {copy_id} تأیید نشد. فیلدهای باقی‌مانده: '+', '.join(remaining))
    it.update(clone_ready=True,clone_state='ready',status='review')
    it.update(product_links(s['wp_url'], stored))
    it['preview_url'] = it['site_preview_url']
    save_item(it)
    return it
