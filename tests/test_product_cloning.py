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
            if method in ('PUT','POST'):
                if self.fail_reset: raise ValueError('خطای آزمایشی')
                data=copy.deepcopy(kwargs['json'])
                meta=p.setdefault('meta_data',[])
                for entry in data.pop('meta_data',[]):
                    if entry['value'] is None: continue
                    match=next((m for m in meta if (m.get('id') == entry['id'] if entry.get('id')
                               else m['key'] == entry['key'])),None)
                    if match is None: meta.append(copy.deepcopy(entry))
                    else: match['value']=entry['value']
                p.update(data)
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
            self.client.post('/api/items/'+self.id+'/edit',json={'description':'<p>Edited intro</p>'})
            r=self.client.post('/api/items/'+self.id+'/publish')
            self.assertEqual(r.status_code,200,r.json)
            self.assertEqual(self.woo.products[101]['description'],'<p>Edited intro</p>')
            self.woo.products[101]['description']='<p>Edited in WordPress</p>'
            r=self.client.post('/api/items/'+self.id+'/publish')
            self.assertEqual(r.status_code,400,r.json)
            self.assertIn('دریافت از وردپرس',r.json['error'])
            self.assertEqual(self.woo.products[101]['description'],'<p>Edited in WordPress</p>')
        p=self.woo.products[101]
        self.assertEqual(p['name'],'آموزش اقیانوس')
        self.assertEqual(p['description'],'<p>Edited in WordPress</p>')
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
    def test_incomplete_fields_allow_draft_but_strict_mode_blocks(self):
        from product_templates import make_plan, build_metadata
        with patch.object(self.w,'wp',self.woo):
            r=self.client.post('/api/items/'+self.id+'/clone')
            self.assertEqual(r.status_code,200)
            it=self.w.item(self.id)
            it['filename']='لیوان برای فتوشاپ.png'
            plan=make_plan(it['clone_reference'])
            plan['generation_revision']=4
            plan['meta_keys']=sorted(set(plan['meta_keys']) | {
                'file-size-faraz','product_video_url','woodmart_wc_video_gallery',
                'نسخه_پلاگین','رمز_فایل','نرم_افزار','file_format'})
            it.update(template_plan=plan,template_reference={'layout':{'meta':{}}},
                      title='لیوان فتوشاپ',description='<p>New description</p>',
                      product_meta={'faraz_more_details':'<p>New details</p>'})
            self.w.save_item(it)
            strict=self.client.post('/api/items/'+self.id+'/edit',json={'require_complete_template':True})
            self.assertEqual(strict.status_code,200)
            self.assertEqual(self.client.post('/api/items/'+self.id+'/publish').status_code,400)
            self.client.post('/api/items/'+self.id+'/edit',json={'require_complete_template':False})
            r=self.client.post('/api/items/'+self.id+'/publish')
            self.assertEqual(r.status_code,200,r.json)
            self.assertIn('product_video_url',r.json['template_missing'])
            self.assertIn('downloads',r.json['template_missing'])
            self.assertFalse(self.woo.products[101]['downloadable'])
        meta,missing=build_metadata({'meta_keys':['نرم_افزار','file_format','رمز_فایل']},
            {},{}, {'filename':'لیوان برای فتوشاپ.png','transferred':True}, {})
        self.assertEqual(meta['نرم_افزار'],'Adobe Photoshop')
        self.assertEqual(meta['file_format'],'zip')
        self.assertEqual(missing,['رمز_فایل'])
    def test_trashed_copy_requires_explicit_restore(self):
        from product_templates import make_plan
        with patch.object(self.w,'wp',self.woo):
            self.assertEqual(self.client.post('/api/items/'+self.id+'/clone').status_code,200)
            it=self.w.item(self.id)
            plan=make_plan(it['clone_reference']);plan['generation_revision']=4
            it.update(template_plan=plan,product_meta={'faraz_more_details':'<p>New</p>'})
            self.w.save_item(it)
            self.woo.products[101]['status']='trash'
            self.assertEqual(self.client.post('/api/items/'+self.id+'/publish').status_code,400)
            self.assertEqual(self.w.item(self.id)['remote_status'],'trash')
            self.assertEqual(self.woo.products[101]['status'],'trash')
            r=self.client.post('/api/items/'+self.id+'/restore-draft')
            self.assertEqual(r.status_code,200,r.json)
            self.assertEqual(self.woo.products[101]['status'],'draft')
            self.assertEqual(self.woo.copies,1)
    def test_existing_copy_preserves_plugin_values_and_clears_duplicate_content(self):
        self.woo.fail_reset=True
        with patch.object(self.w,'wp',self.woo):
            self.assertEqual(self.client.post('/api/items/'+self.id+'/clone').status_code,400)
            copy_product=self.woo.products[101]
            copy_product['meta_data'] += [
                {'id':1000+i,'key':'rank_math_internal_links_processed','value':'1'} for i in range(25)]
            copy_product['meta_data'] += [
                {'id':2001,'key':'custom_content','value':'old first'},
                {'id':2002,'key':'custom_content','value':'old second'},
                {'id':2003,'key':'_wp_old_date','value':'2024-01-01'}]
            self.woo.fail_reset=False
            r=self.client.post('/api/items/'+self.id+'/clone')
            self.assertEqual(r.status_code,200,r.json)
        meta=self.woo.products[101]['meta_data']
        self.assertEqual(sum(m['key']=='rank_math_internal_links_processed' for m in meta),25)
        self.assertEqual([m['value'] for m in meta if m['key']=='custom_content'],['',''])
        self.assertEqual(next(m['value'] for m in meta if m['key']=='_wp_old_date'),'2024-01-01')
        self.assertEqual(self.woo.copies,1)
        self.assertEqual(self.woo.products[10],self.woo.source)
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
    def test_readback_requests_current_edit_view(self):
        from product_cloning import read_product
        calls=[]
        def cached(s,method,path,**kwargs):
            calls.append(kwargs.get('params',{}))
            r=MagicMock()
            r.json.return_value={'id':101,'name':'fresh' if calls[-1].get('_') else 'old'}
            return r
        self.assertEqual(read_product(cached,{},'wc/v3/products/101')['name'],'fresh')
        self.assertEqual(read_product(cached,{},'wc/v3/products/101')['name'],'fresh')
        self.assertEqual(calls[0]['context'],'edit')
        self.assertNotEqual(calls[0]['_'],calls[1]['_'])
    def test_reference_content_is_not_in_generation_context(self):
        from product_cloning import reference_context
        from product_templates import prompt_fields
        ref={'name':'Unrelated course','description':'Nuke source text',
             'layout':{'meta':{'software':'Nuke','faraz_more_details':'Nuke article'},
                       'meta_keys':['software','faraz_more_details']}}
        context=reference_context([(1,ref)],set())
        fields=prompt_fields({'meta_keys':ref['layout']['meta_keys']},ref)
        self.assertNotIn('Nuke',json.dumps([context,fields]))
    def test_metadata_batch_falls_back_to_individual_updates(self):
        from product_cloning import write_draft
        self.woo.products[101]=copy.deepcopy(self.woo.products[10])
        self.woo.products[101].update(id=101,status='draft')
        def partial(s,method,path,**kwargs):
            entries=kwargs.get('json',{}).get('meta_data',[])
            if method=='POST' and len(entries)>1:
                return self.woo(s,'GET',path)
            return self.woo(s,method,path,**kwargs)
        result=write_draft(partial,{},'wc/v3/products/101',{'name':'New','meta_data':[
            {'key':'rank_math_title','value':'New title'},
            {'key':'rank_math_description','value':'New description'}]})
        meta={m['key']:m['value'] for m in result['meta_data']}
        self.assertEqual(meta['rank_math_title'],'New title')
        self.assertEqual(meta['rank_math_description'],'New description')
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
