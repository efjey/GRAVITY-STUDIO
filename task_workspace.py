"""Local, independently configured batches and their exported results."""
import json
import re
import secrets
import shutil
import tempfile
import zipfile
from pathlib import Path
from urllib.parse import quote

from flask import Blueprint, jsonify, request

BASE_FIELDS = ('title','description','short_description','slug','seo_title','seo_description',
               'tags','regular_price','categories','download_url')

def register_tasks(app, db, item, save_item, settings, generate_content, render_webp, files, data_dir, validate_url):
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
        return set(BASE_FIELDS) | {'extra:'+f['key'] for f in s.get('wp_schema',[])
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
        fields = list(dict.fromkeys(body.get('fields') or []))
        if not name or not ids or not fields: raise ValueError('نام، تصاویر و فیلدهای تسک را انتخاب کنید.')
        if not folder.is_absolute(): raise ValueError('مسیر ذخیره باید مطلق باشد.')
        if not set(fields) <= allowed_fields(): raise ValueError('فیلد انتخاب‌شده معتبر نیست.')
        for id in ids: item(id)
        task = {'id':secrets.token_hex(10),'name':name,'output_dir':str(folder),'item_ids':ids,
                'fields':fields,'prompt':str(body.get('prompt',''))[:12000],
                'download_template':str(body.get('download_template','')).strip(),
                'download_label':'دانلود','results':{}}
        save(task)
        return jsonify(task), 201

    @bp.post('/api/tasks/<task_id>/run/<id>')
    def run_item(task_id,id):
        task = get_task(task_id)
        if id not in task['item_ids']: raise ValueError('تصویر در این تسک نیست.')
        source = item(id); s = settings(); fields = set(task['fields']); file_dir = files()
        # Keep each task's generated content separate from the main queue.
        work = {'id':id,'filename':source['filename'],'original':source['original'],
                'title':Path(source['filename']).stem,'download_url':source.get('download_url','')}
        ai_fields = fields - {'download_url','categories'}
        if ai_fields:
            work = generate_content(s, work, task)
        result = {k:work.get(k,'') for k in BASE_FIELDS if k in fields}
        if 'categories' in fields: result['categories'] = work.get('categories',s.get('category_ids',[]))
        extras = {k:v for k,v in (work.get('extra') or {}).items() if 'extra:'+k in fields}
        if extras: result['extra'] = extras
        url = ''
        if 'download_url' in fields:
            template = task.get('download_template') or ''
            if template:
                try:
                    url = template.format(stem=quote(Path(source['filename']).stem,safe=''),
                                          filename=quote(source['filename'],safe=''), id=id)
                except (KeyError, ValueError):
                    raise ValueError('الگوی لینک فقط از stem، filename و id پشتیبانی می‌کند.')
            else: url = work.get('download_url') or source.get('download_url','')
            if url: url = validate_url(url)
            result['download_url'] = url
            if url: result['download_button'] = {'label':task['download_label'],'url':url}
        root = Path(task['output_dir']) / (safe_name(task['name'])+'-'+task['id'][:8])
        dest = root / (safe_name(Path(source['filename']).stem)+'-'+id[:8])
        dest.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory() as temp:
            temp = Path(temp)
            shutil.copyfile(file_dir/source['original'],temp/source['original'])
            webp = render_webp(source,s,temp)
            shutil.copyfile(webp,dest/'preview.webp')
        with zipfile.ZipFile(dest/'original.zip','w',zipfile.ZIP_DEFLATED) as z:
            z.write(file_dir/source['original'],Path(source['filename']).name)
        (dest/'product.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
        task['results'][id] = {'product':result,'folder':str(dest)}
        save(task)
        return jsonify(task['results'][id])

    @bp.post('/api/tasks/<task_id>/apply/<id>')
    def apply_item(task_id,id):
        task = get_task(task_id)
        if id not in task['results']: raise ValueError('ابتدا تسک را اجرا کنید.')
        result = task['results'][id]['product']
        if not result.get('title'): raise ValueError('برای انتقال به صف، فیلد عنوان باید انتخاب و تکمیل شده باشد.')
        it = item(id)
        for k in BASE_FIELDS:
            it[k] = result.get(k, [] if k in ('tags','categories') else '')
        it['extra'] = result.get('extra',{})
        for key in ('product_meta','example_matches','example_warning','template_plan','template_reference','template_missing'):
            it.pop(key, None)
        it['task_fields'] = task['fields']
        it['task_download_button'] = result.get('download_button')
        it['status'] = 'review'; it['generated'] = True
        save_item(it)
        return jsonify(it)

    app.register_blueprint(bp)
