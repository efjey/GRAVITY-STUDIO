"""Build a per-product field layout from an actual WooCommerce example."""
import re
from copy import deepcopy
from urllib.parse import urlparse

EXTRA_FIELDS = {
    'attributes','default_attributes','virtual','weight','dimensions','shipping_class',
    'tax_status','tax_class','stock_status','manage_stock','sold_individually',
    'reviews_allowed','catalog_visibility','featured','purchase_note','menu_order','backorders','low_stock_amount'
}
SEO_META = {'_yoast_wpseo_title','_yoast_wpseo_metadesc','rank_math_title','rank_math_description'}

BASE_MAP = {'name':'title','description':'description','short_description':'short_description',
            'slug':'slug','categories':'categories','tags':'tags','regular_price':'regular_price'}
STRUCTURED = {'_faraz_custom_tabs_data','woodmart_wc_video_gallery'}
MANUAL_FIELDS = {'sku','stock_quantity','global_unique_id','brands','upsell_ids','cross_sell_ids'}
CONDITIONAL_FIELDS = {'sale_price','download_limit','download_expiry'}
SEO_KEYS = SEO_META | {'rank_math_focus_keyword','rank_math_primary_product_cat',
                       '_yoast_wpseo_focuskw'}
COMPUTED = {'rank_math_seo_score','rank_math_contentai_score','rank_math_internal_links_processed',
            'wd_page_css_files','_setup-guid','_alternative-content-mode','_faraz_custom_tabs_data_count'}
THEME_DEFAULTS = {'_woodmart_main_layout','_woodmart_product_design','_woodmart_sidebar_width',
                  '_woodmart_custom_sidebar','_woodmart_single_product_style','_woodmart_thums_position',
                  '_woodmart_extra_position','_woodmart_product_custom_tab_content_type',
                  '_woodmart_product_custom_tab_content_type_2','_woodmart_whb_header',
                  'woodmart_sguide_select','woodmart_price_unit_of_measure'}
EVIDENCE_FIELDS = {
    'file-size-faraz': r'\d[\d.]*\s*(?:gb|mb|kb|گیگابایت|مگابایت|کیلوبایت)',
    'video-time-faraz': r'\d+\s*(?:hours?|hrs?|minutes?|mins?|ساعت|دقیقه)',
    'نسخه_پلاگین': r'(?:نسخه|version|\bv)\s*[\d.]+',
    'تاریخ_انتشار_پلاگین': r'\d{4}[/.-]\d{1,2}[/.-]\d{1,2}',
    'آخرین_آپدیت_پلاگین': r'\d{4}[/.-]\d{1,2}[/.-]\d{1,2}',
    'orginal-language-faraz': r'(?:انگلیسی|فارسی|english|persian|farsi)',
    'subtitle-faraz': r'(?:زیرنویس|subtitle)',
}


def filled(value):
    if isinstance(value, str): return bool(value.strip())
    if isinstance(value, dict): return any(filled(v) for v in value.values())
    if isinstance(value, (list, tuple)): return any(filled(v) for v in value)
    if isinstance(value, bool): return value
    return value is not None


def companion(key, value):
    return key.startswith('_') and isinstance(value,str) and bool(re.fullmatch(r'field_[A-Za-z0-9]+',value))


def usable_meta(key, value, all_meta):
    if key in COMPUTED or key.startswith(('_wp_', '_edit_', '_transient_')): return False
    if companion(key,value): return key[1:] in all_meta and filled(all_meta[key[1:]])
    if key.startswith('_') and companion('_'+key, all_meta.get('_'+key)): return filled(value)
    return filled(value)


def meta_map(product):
    return {str(m['key']):m.get('value') for m in product.get('meta_data',[])
            if isinstance(m,dict) and m.get('key')}


def template_snapshot(product):
    meta = meta_map(product)
    keys = [k for k,v in meta.items() if usable_meta(k,v,meta)]
    fields = [k for k in set(BASE_MAP) | EXTRA_FIELDS | {'images','downloadable','downloads'}
              if filled(product.get(k))]
    # Boolean settings are meaningful even when false.
    flags = ('virtual','downloadable','manage_stock','sold_individually','reviews_allowed','featured')
    fields = sorted(set(fields) | {k for k in flags if isinstance(product.get(k),bool)})
    fields = sorted(set(fields) | {k for k in MANUAL_FIELDS | CONDITIONAL_FIELDS
                    if filled(product.get(k)) and (k not in ('download_limit','download_expiry') or product.get('downloadable'))})
    return {'version':2,'fields':fields,'meta_keys':sorted(keys),
            'meta':{k:meta[k] for k in keys},
            'defaults':{k:product[k] for k in CONDITIONAL_FIELDS if k in fields}}


def make_plan(product, selected_meta=None):
    snap = product.get('layout') or {}
    keys = set(snap.get('meta_keys',[]))
    if selected_meta is not None: keys &= set(selected_meta)
    gallery = snap.get('meta',{}).get('woodmart_wc_video_gallery') or {}
    entries = gallery.values() if isinstance(gallery,dict) else []
    gallery_required = sorted({k for entry in entries if isinstance(entry,dict)
                               for k,v in entry.items() if filled(v) and k not in
                               ('video_type','upload_video_url','youtube_url','vimeo_url','product_video_url')})
    return {'version':2,'reference_id':product.get('id'),'reference_name':product.get('name',''),
            'fields':snap.get('fields',[]),'meta_keys':sorted(keys),
            'gallery_required':gallery_required if 'woodmart_wc_video_gallery' in keys else [],
            'defaults':snap.get('defaults',{}),
            'flags':{k:product[k] for k in ('virtual','downloadable') if isinstance(product.get(k),bool)}}


def product_field_values(plan, item):
    values, missing = {}, []
    overrides = item.get('template_values') or {}
    for key in set(plan['fields']) & MANUAL_FIELDS:
        value = overrides.get(key)
        if key in ('brands','upsell_ids','cross_sell_ids') and isinstance(value,str):
            try: value = [int(x.strip()) for x in value.split(',') if x.strip()]
            except ValueError: value = None
        if key == 'stock_quantity' and value is not None:
            try: value = int(value)
            except (TypeError,ValueError): value = None
        if not filled(value): missing.append(key); continue
        values[key] = [{'id':x} for x in value] if key == 'brands' and isinstance(value,list) else value
    for key,value in plan.get('defaults',{}).items():
        if key != 'sale_price' or plan.get('copy_price'): values[key] = value
    return values, sorted(missing)


def safe_static_key(key):
    return key in THEME_DEFAULTS


def scalar_for_prompt(value):
    return isinstance(value,(str,int,float,bool)) and len(str(value)) < 1000 and not re.search(
        r'https?://',str(value),re.I)


def prompt_fields(plan, reference):
    meta = (reference.get('layout') or {}).get('meta',{})
    out = {}
    for k,v in meta.items():
        if k not in plan['meta_keys'] or companion(k,v) or k in STRUCTURED or k in SEO_KEYS: continue
        if safe_static_key(k) or k in ('نام_تیم_شخص','رمز_فایل'): continue
        if k == 'faraz_more_details' and isinstance(v,str): out[k] = v[:1800]
        elif scalar_for_prompt(v): out[k] = v
    return out


def valid_url(value):
    try:
        p = urlparse(str(value or ''))
        return p.scheme in ('http','https') and bool(p.netloc) and not p.username and not p.password
    except ValueError: return False


def download_tabs(template, urls):
    """Keep the site's tab and button structure, replacing every old URL."""
    if not isinstance(template,list) or not urls: return None
    result = []
    remaining = list(urls)
    for tab in template:
        if not isinstance(tab,dict): continue
        out = {k:deepcopy(v) for k,v in tab.items() if k in ('title','content')}
        if isinstance(out.get('content'),str) and 'http' in out['content']: out['content'] = ''
        buttons = []
        for button in tab.get('buttons',[]) if isinstance(tab.get('buttons'),list) else []:
            if not isinstance(button,dict) or not remaining: continue
            url = remaining.pop(0)
            buttons.append({**{k:deepcopy(v) for k,v in button.items() if k in ('text','type')},
                            'type':'url','value':url})
        if buttons: out['buttons'] = buttons
        if out: result.append(out)
    # Extra provided links follow the first button's layout.
    if remaining and result:
        first = result[0].setdefault('buttons',[])
        for url in remaining:
            first.append({'text':'دانلود','type':'url','value':url})
    if len(urls) == 1 and result:
        buttons = result[0].get('buttons',[])
        if buttons: buttons[0]['text'] = 'دانلود'
    return result or None


def video_gallery(template, url, values=None):
    if not isinstance(template,dict) or not valid_url(url): return None
    entry = next((v for v in template.values() if isinstance(v,dict)),None)
    if not entry: return None
    item = {}; values = values or {}
    for k,v in entry.items():
        if k in ('upload_video_url','youtube_url','vimeo_url','product_video_url'): item[k] = ''
        elif k in values: item[k] = values[k]
        elif k == 'video_type': item[k] = 'mp4'
        elif isinstance(v,(str,int,float,bool)): item[k] = '' if filled(v) else v
    host = urlparse(url).hostname or ''
    if host in ('youtube.com','www.youtube.com','youtu.be','m.youtube.com'):
        item['video_type'] = 'youtube'; item['youtube_url'] = url
    elif host in ('vimeo.com','www.vimeo.com','player.vimeo.com'):
        item['video_type'] = 'vimeo'; item['vimeo_url'] = url
    else: item['upload_video_url'] = url
    if 'product_video_url' in item: item['product_video_url'] = url
    return {'0':item}


def build_metadata(plan, reference, generated, item, seo_values):
    source = (reference.get('layout') or {}).get('meta',{})
    out, missing = {}, []
    generated = generated if isinstance(generated,dict) else {}
    overrides = item.get('template_values') or {}
    if not isinstance(overrides,dict): overrides = {}
    generated = {**generated, **overrides}
    urls = item.get('download_urls') or [item.get('download_url','')]
    urls = [str(u) for u in urls if valid_url(u)] if isinstance(urls,list) else []
    for key in plan['meta_keys']:
        value = source.get(key)
        if companion(key,value):
            out[key] = value
        elif key == '_faraz_custom_tabs_data':
            result = download_tabs(value,urls)
            if result is not None: out[key] = result
            else: missing.append(key)
        elif key == 'woodmart_wc_video_gallery':
            continue
        elif key == item.get('download_meta_key'):
            if urls: out[key] = urls[0]
            else: missing.append(key)
        elif key == 'product_video_url':
            if valid_url(item.get('video_url')): out[key] = item['video_url']
            else: missing.append(key)
        elif key in seo_values:
            if filled(seo_values[key]): out[key] = seo_values[key]
            else: missing.append(key)
        elif key in SEO_KEYS:
            missing.append(key)
        elif key in overrides and overrides[key] is not None and filled(overrides[key]):
            out[key] = deepcopy(overrides[key])
        elif safe_static_key(key):
            out[key] = deepcopy(value)
        elif key == 'نام_تیم_شخص':
            out[key] = deepcopy(value)
        elif key == 'رمز_فایل':
            missing.append(key)
        elif key == 'file_format' and urls and urlparse(urls[0]).path.lower().rsplit('.',1)[-1] in ('zip','rar','7z'):
            out[key] = urlparse(urls[0]).path.lower().rsplit('.',1)[-1]
        elif key in EVIDENCE_FIELDS and not re.search(EVIDENCE_FIELDS[key],str(item.get('filename','')),re.I):
            missing.append(key)
        elif key == 'faraz_more_details' and isinstance(generated.get(key),str) and filled(generated[key]) and not re.search(r'https?://',generated[key],re.I):
            out[key] = generated[key][:16000]
        elif key in generated and scalar_for_prompt(generated[key]) and filled(generated[key]):
            out[key] = generated[key]
        elif key in ('file_format','_file_format') and urls and urlparse(urls[0]).path.lower().endswith('.zip'):
            out[key] = 'zip'
        else:
            missing.append(key)
    # ACF reference keys belong with their populated value.
    for key in list(out):
        if companion(key,out[key]) and key[1:] not in out: out.pop(key)
    if 'woodmart_wc_video_gallery' in plan['meta_keys']:
        values = {**overrides, **out}
        result = video_gallery(source.get('woodmart_wc_video_gallery'),item.get('video_url'),values)
        if result is None: missing.append('woodmart_wc_video_gallery')
        else:
            out['woodmart_wc_video_gallery'] = result
            missing.extend('woodmart_wc_video_gallery.'+k for k in plan.get('gallery_required',[])
                           if not filled(values.get(k)))
    return out, sorted(set(missing))


def refresh_reference(reference):
    """Keep only the template information needed when links are supplied later."""
    meta = (reference.get('layout') or {}).get('meta',{})
    saved = {}
    for key,value in meta.items():
        if key == '_faraz_custom_tabs_data' and isinstance(value,list):
            saved[key] = [{'title':t.get('title',''),'content':'',
                           'buttons':[{'text':b.get('text',''),'type':'url','value':''}
                                      for b in t.get('buttons',[]) if isinstance(b,dict)]}
                          for t in value if isinstance(t,dict)]
        elif key == 'woodmart_wc_video_gallery' and isinstance(value,dict):
            saved[key] = {str(i):{k:('mp4' if k=='video_type' else '') for k in v}
                          for i,v in enumerate(value.values()) if isinstance(v,dict)}
        elif companion(key,value) or safe_static_key(key) or key == 'نام_تیم_شخص':
            saved[key] = deepcopy(value)
        else:
            saved[key] = None
    return {'layout':{'meta':saved}}


def seo_values(item, categories):
    title = item.get('seo_title') or item.get('title','')
    desc = item.get('seo_description','')
    primary = str(categories[0]) if categories else ''
    return {'rank_math_title':title,'rank_math_description':desc,'rank_math_focus_keyword':title,
            'rank_math_primary_product_cat':primary,'_yoast_wpseo_title':title,
            '_yoast_wpseo_metadesc':desc,'_yoast_wpseo_focuskw':title}


def reference_by_id(products, id):
    return next((p for p in products if str(p.get('id')) == str(id)),None)
