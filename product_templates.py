"""Build a per-product field layout from an actual WooCommerce example."""
import re
import html
from collections import Counter
from copy import deepcopy
from decimal import Decimal, InvalidOperation
from html.parser import HTMLParser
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
DETAILS_KEY = 'faraz_more_details'
MANUAL_FIELDS = {'sku','stock_quantity','global_unique_id','brands','upsell_ids','cross_sell_ids'}
CONDITIONAL_FIELDS = {'sale_price','download_limit','download_expiry','button_text'}
SEO_KEYS = SEO_META | {'rank_math_focus_keyword','rank_math_primary_product_cat',
                       '_yoast_wpseo_focuskw'}
COMPUTED = {'rank_math_seo_score','rank_math_contentai_score','rank_math_internal_links_processed',
            'wd_page_css_files','_setup-guid','_alternative-content-mode','_faraz_custom_tabs_data_count',
            'woodmart_fbt_bundles_id','_yith_wcmbs_credits'}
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
SOFTWARE_NAMES = (
    (r'فتوشاپ|photoshop', 'Adobe Photoshop'),
    (r'ایلاستریتور|illustrator', 'Adobe Illustrator'),
    (r'افتر[\s‌_-]*افکت|after[\s_-]*effects', 'Adobe After Effects'),
    (r'پریمیر|premiere(?:[\s_-]*pro)?', 'Adobe Premiere Pro'),
    (r'بلندر|\bblender\b', 'Blender'),
    (r'فیگما|\bfigma\b', 'Figma'),
)


def filename_software(filename):
    return next((name for pattern,name in SOFTWARE_NAMES if re.search(pattern,str(filename or ''),re.I)), '')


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


class HeadingOutline(HTMLParser):
    def __init__(self):
        super().__init__()
        self.headings, self.current = [], None

    def handle_starttag(self, tag, attrs):
        if tag in ('h1','h2','h3','h4'):
            self.current = [tag,'']

    def handle_data(self, data):
        if self.current: self.current[1] += data

    def handle_endtag(self, tag):
        if self.current and tag == self.current[0]:
            self.headings.append({'tag':tag,'text':self.current[1].strip()[:180]})
            self.current = None


def details_outline(value):
    parser = HeadingOutline()
    if isinstance(value,str): parser.feed(value)
    return parser.headings[:40]


def description_pattern(value):
    value = value if isinstance(value,str) else ''
    return {'tags':dict(Counter(re.findall(r'<(p|strong|ul|li|h[1-4])(?=[ >])',value,re.I))),
            'text_length':len(html.unescape(re.sub(r'<[^>]*>',' ',value)).strip())}


def render_details(structure):
    """Render the separate ACF details field from structured generated content."""
    if not isinstance(structure,dict): return ''
    title = structure.get('title')
    sections = structure.get('sections')
    if not isinstance(title,str) or not title.strip() or not isinstance(sections,list): return ''
    def text(value):
        return html.escape(str(value).strip()) if isinstance(value,str) else ''
    def lines(value):
        return value if isinstance(value,list) else [value] if isinstance(value,str) else []
    def body(part, level):
        if not isinstance(part,dict): return ''
        out = []
        heading = text(part.get('heading'))
        if heading: out.append(f'<h{level}>{heading}</h{level}>')
        for paragraph in lines(part.get('paragraphs')):
            if text(paragraph): out.append('<p>'+text(paragraph)+'</p>')
        bullets = [text(x) for x in lines(part.get('bullets')) if text(x)]
        if bullets: out.append('<ul>'+''.join('<li>'+x+'</li>' for x in bullets)+'</ul>')
        if level == 2:
            for sub in part.get('subsections',[]) if isinstance(part.get('subsections'),list) else []:
                out.append(body(sub,3))
        return ''.join(out)
    sections = [section for section in sections if isinstance(section,dict) and section.get('heading')]
    if not sections or not any(section.get('paragraphs') or section.get('bullets') or
                               section.get('subsections') for section in sections): return ''
    content = ''.join(body(section,2) for section in sections[:20])
    return '<div><h1>'+text(title)+'</h1>'+content+'</div>'


def complete_details(structure, outline):
    rendered = render_details(structure)
    if not rendered: return ''
    counts = {tag:sum(1 for row in outline if row.get('tag') == tag) for tag in ('h2','h3')}
    if rendered.count('<h2>') < min(counts['h2'],6): return ''
    if rendered.count('<h3>') < min(counts['h3'],3): return ''
    return rendered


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
    if product.get('type') == 'external' and filled(product.get('external_url')):
        fields = sorted(set(fields) | {'external_url'})
    return {'version':2,'fields':fields,'meta_keys':sorted(keys),
            'details_outline':details_outline(meta.get(DETAILS_KEY)),
            'meta':{k:(None if k == DETAILS_KEY else meta[k]) for k in keys},
            'defaults':{k:product[k] for k in CONDITIONAL_FIELDS if k in fields}}


def make_plan(product, selected_meta=None):
    snap = product.get('layout') or {}
    keys = {k for k in snap.get('meta_keys',[]) if k not in COMPUTED
            and not k.startswith(('_wp_', '_edit_', '_transient_'))}
    if selected_meta is not None: keys &= set(selected_meta)
    gallery = snap.get('meta',{}).get('woodmart_wc_video_gallery') or {}
    entries = gallery.values() if isinstance(gallery,dict) else []
    gallery_required = sorted({k for entry in entries if isinstance(entry,dict)
                               for k,v in entry.items() if filled(v) and k not in
                               ('video_type','upload_video_url','youtube_url','vimeo_url','product_video_url')})
    return {'version':2,'product_type':product.get('type') or 'simple',
            'reference_id':product.get('id'),'reference_name':product.get('name',''),
            'fields':sorted(set(snap.get('fields',[])) | {'images'}),'meta_keys':sorted(keys),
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
    if plan.get('product_type') == 'external':
        url = item.get('external_url') or item.get('download_url') or overrides.get('external_url')
        if valid_url(url): values['external_url'] = url
        else: missing.append('external_url')
        values['button_text'] = item.get('button_text') or values.get('button_text') or 'دانلود'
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
        if k not in plan['meta_keys'] or companion(k,v) or k in STRUCTURED or k in SEO_KEYS or k == DETAILS_KEY: continue
        if safe_static_key(k) or k in ('نام_تیم_شخص','رمز_فایل'): continue
        if scalar_for_prompt(v): out[k] = type(v).__name__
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
        out = {'title':'دانلود','content':''}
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
        elif key in ('file_format','_file_format') and item.get('transferred'):
            out[key] = 'zip'
        elif key in ('file_format','_file_format') and urls and urlparse(urls[0]).path.lower().rsplit('.',1)[-1] in ('zip','rar','7z'):
            out[key] = urlparse(urls[0]).path.lower().rsplit('.',1)[-1]
        elif key in overrides and overrides[key] is not None and filled(overrides[key]):
            out[key] = deepcopy(overrides[key])
        elif key == 'نرم_افزار' and filename_software(item.get('filename')):
            out[key] = filename_software(item.get('filename'))
        elif safe_static_key(key):
            out[key] = deepcopy(value)
        elif key == 'رمز_فایل':
            missing.append(key)
        elif key in EVIDENCE_FIELDS and not re.search(EVIDENCE_FIELDS[key],str(item.get('filename','')),re.I):
            missing.append(key)
        elif key == 'faraz_more_details' and isinstance(generated.get(key),str) and filled(generated[key]) and not re.search(r'https?://',generated[key],re.I):
            out[key] = generated[key]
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


def verify_descriptions(payload, product):
    """Check the persisted descriptions and the fields sent to WooCommerce."""
    def plain(value):
        return ' '.join(html.unescape(re.sub(r'<[^>]*>',' ',str(value or ''))).split())
    def links(value):
        return [html.unescape(x) for x in re.findall(
            r"""<a\b[^>]*?\bhref\s*=\s*["']([^"']+)["']""", str(value or ''), re.I)]
    issues = []
    expected = plain(payload.get('description'))
    actual = plain(product.get('description'))
    if expected and expected != actual:
        issues.append('description')
    if 'description' in payload and links(payload['description']) != links(product.get('description')):
        issues.append('description')
    expected = plain(next((m.get('value') for m in payload.get('meta_data',[])
                           if m.get('key') == DETAILS_KEY),''))
    actual = plain(meta_map(product).get(DETAILS_KEY))
    if expected and expected != actual:
        issues.append(DETAILS_KEY)
    actual_meta = meta_map(product)
    for entry in payload.get('meta_data',[]):
        key, value = entry.get('key'), entry.get('value')
        if key == DETAILS_KEY: continue
        if key not in actual_meta:
            issues.append(key)
        elif isinstance(value,(str,int,float,bool)) and str(actual_meta[key]) != str(value):
            issues.append(key)
        elif isinstance(value,(list,dict)) and actual_meta[key] != value:
            issues.append(key)
    for key in ('name','short_description','slug','external_url','button_text'):
        if key in payload and payload[key] and plain(payload[key]) != plain(product.get(key)):
            issues.append(key)
    for key in ('categories','tags'):
        if key in payload:
            expected_ids = {str(x.get('id')) for x in payload[key] if isinstance(x,dict)}
            actual_ids = {str(x.get('id')) for x in product.get(key,[]) if isinstance(x,dict)}
            if expected_ids != actual_ids: issues.append(key)
    if payload.get('images'):
        expected = [str(x.get('id')) for x in payload['images'] if isinstance(x,dict)]
        actual = [str(x.get('id')) for x in product.get('images',[]) if isinstance(x,dict)]
        if expected != actual: issues.append('images')
    for key in ('status','type','virtual','downloadable'):
        if key in payload and payload[key] != product.get(key):
            issues.append(key)
    if 'downloads' in payload:
        expected = [str(d.get('file') or '') for d in payload['downloads'] if isinstance(d,dict)]
        actual = [str(d.get('file') or '') for d in product.get('downloads',[]) if isinstance(d,dict)]
        if expected != actual: issues.append('downloads')
    if 'regular_price' in payload:
        expected, actual = str(payload['regular_price'] or ''), str(product.get('regular_price') or '')
        try:
            same = Decimal(expected) == Decimal(actual) if expected and actual else expected == actual
        except InvalidOperation:
            same = expected == actual
        if not same: issues.append('regular_price')
    for key in ('description','short_description'):
        if key in payload and not plain(payload[key]) and plain(product.get(key)):
            issues.append(key)
    return list(dict.fromkeys(issues))


def reference_by_id(products, id):
    return next((p for p in products if str(p.get('id')) == str(id)),None)
