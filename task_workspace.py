"""Local, independently configured batches and their exported results."""
import json
import re
import secrets
import shutil
import tempfile
import zipfile
from pathlib import Path
from urllib.parse import quote

from flask import Blueprint, jsonify, request, render_template, send_file, url_for
from product_preview import preview_blocks
from product_templates import DETAILS_KEY, valid_url

BASE_FIELDS = ('title','description','short_description','slug','seo_title','seo_description',
               'tags','regular_price','categories','download_url')

def register_tasks(app, db, item, save_item, settings, generate_content, render_webp, files, data_dir,
                   validate_url, create_image_item, generate_local_product):
    bp = Blueprint('task_workspace', __name__)

    def get_task(id):
        with db() as c:
            row = c.execute('SELECT value FROM tasks WHERE id=?',(id,)).fetchone()
        if not row: raise ValueError('تسک پیدا نشد.')
        return json.loads(row[0])

    def save(task):
        with db() as c:
            c.execute('INSERT INTO tasks VALUES (?,?) ON CONFLICT(id) DO UPDATE SET value=excluded.value',
                      (task['id'],json.dumps(task,ensure_ascii=False)))

    def allowed_fields():
        s = settings()
        return set(BASE_FIELDS) | {'site_details'} | {'extra:'+f['key'] for f in s.get('wp_schema',[])
                                   if f['key'] in s.get('field_keys',[])}

    def safe_name(value):
        return re.sub(r'[^\w.-]+','-',str(value),flags=re.UNICODE).strip('.-')[:70] or 'item'

    @bp.get('/api/tasks')
    def list_tasks():
        with db() as c:
            tasks = [json.loads(row[0]) for row in c.execute('SELECT value FROM tasks ORDER BY rowid DESC')]
        return jsonify(tasks=tasks, default_dir=str(data_dir/'exports'), fields=sorted(allowed_fields()))

    @bp.post('/api/tasks')
    def create_task():
        body = request.get_json() or {}
        name = str(body.get('name','')).strip()
        folder = Path(str(body.get('output_dir','')).strip()).expanduser()
        ids = list(dict.fromkeys(body.get('item_ids') or []))
        names = {str(k):str(v).strip()[:250] for k,v in (body.get('product_names') or {}).items() if str(k) in ids}
        manual = {}
        for value in (body.get('manual_names') or []):
            name_value = str(value).strip()[:250]
            if name_value:
                entry_id = 'name-'+secrets.token_hex(10)
                manual[entry_id] = name_value
        image_ids = ids[:]
        ids.extend(manual)
        fields = list(dict.fromkeys(body.get('fields') or []))
        if not name or not ids or not fields: raise ValueError('نام تسک، نام یا تصویر محصول و فیلدها را انتخاب کنید.')
        if not folder.is_absolute(): raise ValueError('مسیر ذخیره باید مطلق باشد.')
        if not set(fields) <= allowed_fields(): raise ValueError('فیلد انتخاب‌شده معتبر نیست.')
        for id in image_ids: item(id)
        site_style = bool(body.get('site_style'))
        if 'site_details' in fields and not site_style:
            raise ValueError('توضیحات تکمیلی به الگوی سایت نیاز دارد.')
        task = {'id':secrets.token_hex(10),'name':name,'output_dir':str(folder),'item_ids':ids,
                'fields':fields,'prompt':str(body.get('prompt',''))[:12000],
                'manual_names':manual,'product_names':names,'site_style':site_style,'attached_items':{},
                'download_template':str(body.get('download_template','')).strip(),
                'download_label':'دانلود','results':{}}
        save(task)
        return jsonify(task), 201

    @bp.delete('/api/tasks/<task_id>')
    def delete_task(task_id):
        get_task(task_id)
        with db() as c: c.execute('DELETE FROM tasks WHERE id=?',(task_id,))
        # Exported files and queue products remain available.
        return jsonify(ok=True)

    @bp.post('/api/tasks/<task_id>/attach/<id>')
    def attach_image(task_id,id):
        task = get_task(task_id)
        if id not in task.get('manual_names', {}): raise ValueError('این مورد نام‌محور نیست.')
        if id in task.get('attached_items', {}): raise ValueError('قبلاً تصویری به این مورد پیوست شده است.')
        f = request.files.get('file')
        image_item = create_image_item(f) if f else None
        if not image_item: raise ValueError('تصویر معتبر انتخاب کنید.')
        image_item['title'] = task['manual_names'][id]
        save_item(image_item)
        task.setdefault('attached_items', {})[id] = image_item['id']
        save(task)
        return jsonify(item_id=image_item['id'])

    @bp.post('/api/tasks/<task_id>/run/<id>')
    def run_item(task_id,id):
        task = get_task(task_id)
        if id not in task['item_ids']: raise ValueError('تصویر در این تسک نیست.')
        manual_name = task.get('manual_names', {}).get(id)
        source = None if manual_name else item(id)
        s = settings(); fields = set(task['fields']); file_dir = files()
        name = manual_name or task.get('product_names', {}).get(id) or Path(source['filename']).stem
        filename = name + '.png' if manual_name or task.get('product_names', {}).get(id) else source['filename']
        # Keep each task's generated content separate from the main queue.
        work = {'id':id,'filename':filename,'title':name,'download_url':(source or {}).get('download_url','')}
        ai_fields = fields - {'download_url','categories'}
        if ai_fields or (task.get('site_style') and 'categories' in fields):
            work = generate_local_product(s, work, task) if task.get('site_style') else generate_content(s, work, task)
        result = {k:work.get(k,'') for k in BASE_FIELDS if k in fields}
        if 'title' in fields and (manual_name or task.get('product_names', {}).get(id)):
            result['title'] = name
        if 'categories' in fields: result['categories'] = work.get('categories',s.get('category_ids',[]))
        extras = {k:v for k,v in (work.get('extra') or {}).items() if 'extra:'+k in fields}
        if extras: result['extra'] = extras
        if 'site_details' in fields:
            details = (work.get('product_meta') or {}).get(DETAILS_KEY)
            if not details:
                raise ValueError('محصول الگو توضیحات تکمیلی قابل تولید ندارد. الگوی دیگری انتخاب کنید یا این فیلد را بردارید.')
            result['product_meta'] = {DETAILS_KEY:details}
        url = ''
        if 'download_url' in fields:
            template = task.get('download_template') or ''
            if template:
                try:
                    url = template.format(stem=quote(Path(filename).stem,safe=''),
                                          filename=quote(filename,safe=''), id=id)
                except (KeyError, ValueError):
                    raise ValueError('الگوی لینک فقط از stem، filename و id پشتیبانی می‌کند.')
            else: url = work.get('download_url') or source.get('download_url','')
            if url: url = validate_url(url)
            result['download_url'] = url
            if url: result['download_button'] = {'label':task['download_label'],'url':url}
        root = Path(task['output_dir']) / (safe_name(task['name'])+'-'+task['id'][:8])
        dest = root / (safe_name(name)+'-'+id[-8:])
        dest.mkdir(parents=True,exist_ok=True)
        if source:
            with tempfile.TemporaryDirectory() as temp:
                temp = Path(temp)
                shutil.copyfile(file_dir/source['original'],temp/source['original'])
                webp = render_webp(source,s,temp)
                shutil.copyfile(webp,dest/'preview.webp')
            with zipfile.ZipFile(dest/'original.zip','w',zipfile.ZIP_DEFLATED) as z:
                z.write(file_dir/source['original'],Path(source['filename']).name)
        (dest/'product.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
        reference = work.get('clone_reference') or {}
        task['results'][id] = {'product':result,'folder':str(dest),'name':name,
            'reference':{'id':reference.get('id'),'name':reference.get('name'),
                         'categories':reference.get('categories',[])} if task.get('site_style') else {}}
        save(task)
        return jsonify(task['results'][id])

    @bp.get('/tasks/<task_id>/preview/<id>')
    def task_preview(task_id,id):
        task = get_task(task_id)
        result = task.get('results', {}).get(id)
        if not result: raise ValueError('ابتدا تسک را اجرا کنید.')
        data = result['product']; s = settings()
        cats = {int(c['id']):c for c in s.get('wp_categories', [])}
        cats.update({int(c['id']):c for c in (result.get('reference') or {}).get('categories', [])
                     if c.get('id')})
        product = {'name':data.get('title') or result.get('name') or '', 'status':'محلی',
                   'categories':[cats[int(c)] for c in data.get('categories', []) if str(c).isdigit() and int(c) in cats],
                   'tags':[{'name':t} for t in (data.get('tags') or [])],
                   'regular_price':data.get('regular_price','')}
        meta = {**(data.get('product_meta') or {}), 'rank_math_title':data.get('seo_title'),
                'rank_math_description':data.get('seo_description')}
        images = [url_for('task_workspace.task_image',task_id=task_id,id=id)] if id not in task.get('manual_names',{}) else []
        if not images and task.get('attached_items',{}).get(id):
            attached = item(task['attached_items'][id])
            images = [url_for('get_file',name=attached['original'])]
        url = data.get('download_url')
        downloads = [{'name':'دانلود','file':url}] if valid_url(url) else []
        return render_template('preview.html', product=product, images=images, downloads=downloads,
            description=preview_blocks(data.get('description')), summary=preview_blocks(data.get('short_description')),
            details=preview_blocks(meta.get(DETAILS_KEY)), meta=meta, local_preview=True,
            reference=result.get('reference') or {}, links={}, back_url=url_for('index'))

    @bp.get('/tasks/<task_id>/image/<id>')
    def task_image(task_id,id):
        task = get_task(task_id)
        result = task.get('results', {}).get(id)
        if not result or id in task.get('manual_names', {}): raise ValueError('تصویر خروجی پیدا نشد.')
        return send_file(Path(result['folder'])/'preview.webp', mimetype='image/webp')

    @bp.post('/api/tasks/<task_id>/apply/<id>')
    def apply_item(task_id,id):
        task = get_task(task_id)
        if id not in task['results']: raise ValueError('ابتدا تسک را اجرا کنید.')
        result = task['results'][id]['product']
        queue_id = task.get('attached_items', {}).get(id) if id in task.get('manual_names', {}) else id
        if not queue_id: raise ValueError('برای انتقال این محصول ابتدا تصویر آن را پیوست کنید.')
        title = result.get('title') or task.get('manual_names', {}).get(id) or task.get('product_names', {}).get(id)
        if not title: raise ValueError('برای انتقال به صف، فیلد عنوان باید انتخاب و تکمیل شده باشد.')
        it = item(queue_id)
        for k in BASE_FIELDS:
            it[k] = result.get(k, [] if k in ('tags','categories') else '')
        it['extra'] = result.get('extra',{})
        it['title'] = title
        it['task_product_meta'] = result.get('product_meta', {})
        for key in ('product_meta','example_matches','example_warning','template_plan','template_reference','template_missing'):
            it.pop(key, None)
        it['task_fields'] = task['fields']
        it['task_download_button'] = result.get('download_button')
        it['status'] = 'review'; it['generated'] = True
        save_item(it)
        return jsonify(it)

    app.register_blueprint(bp)
