import copy
import io
import json
import unittest
from unittest.mock import MagicMock, patch

from tests.support import temporary_workspace
from tests.test_app import image_bytes


class WooStore:
    def __init__(self):
        self.source = {
            'id':10,'name':'Forest course','slug':'forest-course','type':'simple','status':'publish',
            'description':'<p>Old introduction</p>','short_description':'Old summary',
            'categories':[{'id':4,'name':'Courses'}],'tags':[],
            'images':[{'id':9}],'attributes':[],'virtual':True,'downloadable':True,
            'downloads':[{'file':'https://example.com/old.zip'}],
            'meta_data':[
                {'key':'faraz_more_details','value':'<h1>Old</h1><h2>Topic</h2><p>Old text</p>'},
                {'key':'_faraz_more_details','value':'field_123'},
                {'key':'_faraz_custom_tabs_data','value':[{'title':'دانلود','buttons':[{'text':'دانلود','value':'https://example.com/old.zip'}]}]},
                {'key':'rank_math_title','value':'Old SEO'},
                {'key':'_woodmart_main_layout','value':'default'}]}
        self.products = {10:copy.deepcopy(self.source)}
        self.calls = []
        self.copies = 0
        self.fail_reset = False

    def __call__(self, s, method, path, **kwargs):
        self.calls.append((method,path,kwargs))
        def response(value):
            r=MagicMock(); r.json.return_value=copy.deepcopy(value); return r
        if path == 'wc/v3/products' and method == 'GET':
            return response([self.products[10]])
        if path.endswith('/duplicate') and method == 'POST':
            self.copies += 1
            p=copy.deepcopy(self.products[10]); p.update(id=100+self.copies,status='draft',name='Copy')
            self.products[p['id']]=p
            return response(p)
        if path == 'wp/v2/media' or path.startswith('wp/v2/media/'):
            return response({'id':88})
        if path == 'wc/v3/products/tags':
            return response([] if method=='GET' else {'id':7,'name':kwargs['json']['name']})
        if path.startswith('wc/v3/products/'):
            p=self.products[int(path.rsplit('/',1)[1])]
            if method == 'PUT':
                if self.fail_reset: raise ValueError('خطای آزمایشی')
                data=copy.deepcopy(kwargs['json'])
                meta={m['key']:m['value'] for m in p.get('meta_data',[])}
                for entry in data.pop('meta_data',[]):
                    if entry['value'] is None: meta.pop(entry['key'],None)
                    else: meta[entry['key']]=entry['value']
                p.update(data); p['meta_data']=[{'key':k,'value':v} for k,v in meta.items()]
            return response(p)
        raise AssertionError((method,path))


class CloneTests(unittest.TestCase):
    def setUp(self):
        self.ctx=temporary_workspace();self.w=self.ctx.__enter__()
        self.client=self.w.app.test_client(); self.woo=WooStore()
        self.client.post('/api/settings',json={'wp_url':'https://example.com','consumer_key':'key',
            'consumer_secret':'secret','wp_user':'user','wp_password':'pass','openai_key':'test'})
        self.id=self.client.post('/api/upload',data={'files':(io.BytesIO(image_bytes()),'Ocean.png')}).json['items'][0]['id']
    def tearDown(self):
        self.ctx.__exit__(None,None,None)
    def test_clone_generate_and_update_without_touching_source(self):
        ai=MagicMock(ok=True)
        ai.json.return_value={'choices':[{'message':{'content':json.dumps({
            'title':'آموزش اقیانوس','description':'<p>New intro</p>','short_description':'New summary',
            'slug':'ocean','seo_title':'Ocean SEO','seo_description':'Ocean description','tags':['Ocean'],
            'product_meta':{'rank_math_title':'Ocean SEO'},
            'details_structure':{'title':'Ocean','sections':[{'heading':'Topics','paragraphs':['New content']}]}
        })}}]}
        with patch.object(self.w,'wp',self.woo),patch.object(self.w.requests,'post',return_value=ai):
            r=self.client.post('/api/items/'+self.id+'/clone')
            self.assertEqual(r.status_code,200,r.json)
            self.assertEqual(self.woo.products[101]['description'],'')
            self.assertEqual(self.woo.products[101]['name'],'Ocean')
            self.assertEqual(self.client.post('/api/items/'+self.id+'/clone').status_code,200)
            r=self.client.post('/api/items/'+self.id+'/generate')
            self.assertEqual(r.status_code,200,r.json)
            self.client.post('/api/items/'+self.id+'/edit',json={'download_url':'https://example.com/new.zip'})
            r=self.client.post('/api/items/'+self.id+'/publish')
            self.assertEqual(r.status_code,200,r.json)
        p=self.woo.products[101]
        self.assertEqual(p['name'],'آموزش اقیانوس')
        self.assertEqual(p['description'],'<p>New intro</p>')
        self.assertEqual(p['images'],[{'id':88}])
        self.assertEqual(p['downloads'][0]['file'],'https://example.com/new.zip')
        self.assertEqual(p['status'],'draft')
        self.assertIn('faraz_more_details',{m['key'] for m in p['meta_data']})
        self.assertEqual(self.woo.products[10],self.woo.source)
        self.assertEqual(self.woo.copies,1)
    def test_retry_reset_reuses_copy(self):
        self.woo.fail_reset=True
        with patch.object(self.w,'wp',self.woo):
            self.assertEqual(self.client.post('/api/items/'+self.id+'/clone').status_code,400)
            self.woo.fail_reset=False
            self.assertEqual(self.client.post('/api/items/'+self.id+'/clone').status_code,200)
        self.assertEqual(self.woo.copies,1)
    def test_uncertain_duplicate_is_not_repeated(self):
        def failing(s,method,path,**kwargs):
            if path.endswith('/duplicate'):
                self.woo(s,method,path,**kwargs)
                raise ValueError('پاسخ دریافت نشد')
            return self.woo(s,method,path,**kwargs)
        with patch.object(self.w,'wp',failing):
            self.assertEqual(self.client.post('/api/items/'+self.id+'/clone').status_code,400)
            self.assertEqual(self.client.post('/api/items/'+self.id+'/clone').status_code,400)
        self.assertEqual(self.woo.copies,1)
    def test_explicit_rejection_can_retry(self):
        def failing(s,method,path,**kwargs):
            if path.endswith('/duplicate'): raise self.w.WooResponseError(400,'درخواست رد شد')
            return self.woo(s,method,path,**kwargs)
        with patch.object(self.w,'wp',failing):
            self.assertEqual(self.client.post('/api/items/'+self.id+'/clone').status_code,400)
        with patch.object(self.w,'wp',self.woo):
            self.assertEqual(self.client.post('/api/items/'+self.id+'/clone').status_code,200)


if __name__ == '__main__':
    unittest.main()
