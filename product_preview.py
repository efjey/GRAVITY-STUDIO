"""Links and readable previews for saved WooCommerce drafts."""
from html.parser import HTMLParser
import hashlib
import json
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit


def product_links(site, product):
    """Use Woo's permalink for a site preview and WordPress's editor for login."""
    product_id = int(product.get('id') or 0)
    if not site or not product_id:
        return {'wp_editor_url': '', 'site_preview_url': ''}
    editor = site.rstrip('/') + '/wp-admin/post.php?' + urlencode(
        {'post': product_id, 'action': 'edit'})
    preview = ''
    permalink = product.get('permalink') or ''
    parts = urlsplit(permalink)
    if parts.scheme in ('http', 'https') and parts.netloc:
        query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if k != 'preview']
        query.append(('preview', 'true'))
        preview = urlunsplit(parts._replace(query=urlencode(query)))
    return {'wp_editor_url': editor, 'site_preview_url': preview}


class PreviewText(HTMLParser):
    """Extract readable blocks from product HTML for the local preview."""
    block_tags = {'p', 'h1', 'h2', 'h3', 'h4', 'li', 'blockquote', 'div'}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.blocks = []
        self.parts = []
        self.tag = 'p'
        self.hidden = 0

    def flush(self):
        text = ' '.join(''.join(self.parts).split())
        if text:
            self.blocks.append({'tag': self.tag if self.tag in {'h1','h2','h3','h4'} else 'p',
                                'text': text})
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag in ('script', 'style'):
            self.hidden += 1
        if self.hidden:
            return
        if tag in self.block_tags:
            self.flush()
            self.tag = tag
        elif tag == 'br':
            self.parts.append(' ')

    def handle_endtag(self, tag):
        if tag in ('script', 'style') and self.hidden:
            self.hidden -= 1
            return
        if not self.hidden and tag in self.block_tags:
            self.flush()
            self.tag = 'p'

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


def preview_blocks(value):
    parser = PreviewText()
    parser.feed(str(value or ''))
    parser.close()
    parser.flush()
    return parser.blocks


def draft_fingerprint(product, plan):
    """Track editable content without volatile WooCommerce response fields."""
    fields = ('name','status','type','slug','description','short_description','regular_price',
              'sale_price','virtual','downloadable','external_url','button_text',
              'attributes','default_attributes')
    data = {k:product[k] for k in fields if k in product}
    for key in ('images','categories','tags'):
        data[key] = [x.get('id') for x in product.get(key, []) if isinstance(x,dict)]
    data['downloads'] = [(x.get('name'),x.get('file')) for x in product.get('downloads', [])
                         if isinstance(x,dict)]
    keys = set((plan or {}).get('meta_keys') or [])
    data['meta'] = {x['key']:x.get('value') for x in product.get('meta_data', [])
                    if isinstance(x,dict) and x.get('key') in keys}
    encoded = json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(',',':')).encode('utf-8')
    return hashlib.sha256(encoded).hexdigest()


def check_draft_version(item, product):
    previous = item.get('draft_fingerprint')
    plan = item.get('template_plan') or {}
    if 'draft_fingerprint_keys' in item:
        plan = {'meta_keys':item['draft_fingerprint_keys']}
    if previous and previous != draft_fingerprint(product, plan):
        raise ValueError('پیش‌نویس در وردپرس تغییر کرده است. ابتدا «دریافت از وردپرس» را بزنید و تغییرات را بررسی کنید.')


def remember_draft(item, product):
    keys = sorted((item.get('template_plan') or {}).get('meta_keys') or [])
    item['draft_fingerprint_keys'] = keys
    item['draft_fingerprint'] = draft_fingerprint(product, {'meta_keys':keys})
