import json
import unittest
from unittest.mock import patch
from product_templates import (template_snapshot, make_plan, build_metadata, refresh_reference,
                               seo_values, description_pattern, complete_details)
from tests import test_product_examples as examples


def site_product():
    p = examples.product(11,'Forest landscape')
    p.update({'images':[{'id':44}], 'short_description':'', 'regular_price':'',
              'dimensions':{'length':'','width':'','height':''}, 'downloadable':False})
    p['meta_data'] = [
        {'key':'نرم_افزار','value':'Blender'},
        {'key':'_نرم_افزار','value':'field_123abc'},
        {'key':'نام_تیم_شخص','value':'Site team'},
        {'key':'_نام_تیم_شخص','value':'field_456def'},
        {'key':'file-size-faraz','value':'2 GB'},
        {'key':'rank_math_title','value':'Old title'},
        {'key':'rank_math_description','value':'Old description'},
        {'key':'rank_math_seo_score','value':85},
        {'key':'_woodmart_main_layout','value':'default'},
        {'key':'_faraz_custom_tabs_data','value':[{'title':'دانلود فایل','content':'',
          'buttons':[{'text':'پارت1','type':'url','value':'https://old.example/file.zip'}]}]},
        {'key':'woodmart_wc_video_gallery','value':{'123':{'video_type':'mp4',
          'upload_video_url':'https://old.example/video.mp4','product_video_url':'https://old.example/video.mp4',
          'نرم_افزار':'Blender','نام_تیم_شخص':'Site team'}}}]
    return p


class TemplateTests(unittest.TestCase):
    def test_description_patterns_and_outline_requirements(self):
        self.assertEqual(description_pattern('<p><strong>Title</strong> text</p>')['tags'],
                         {'p':1,'strong':1})
        outline = [{'tag':'h2','text':'Section'}]*3
        self.assertFalse(complete_details({'title':'Title','sections':[
            {'heading':'One','paragraphs':['Text']}]},outline))

    def test_exact_shape_and_refresh(self):
        p = site_product()
        p['layout'] = template_snapshot(p)
        plan = make_plan(p)
        self.assertNotIn('short_description',plan['fields'])
        self.assertNotIn('dimensions',plan['fields'])
        self.assertFalse(plan['flags']['downloadable'])
        self.assertNotIn('rank_math_seo_score',plan['meta_keys'])
        item = {'title':'New title','seo_title':'New SEO','seo_description':'New description',
                'download_url':'https://new.example/file.zip','video_url':'https://new.example/video.mp4',
                'template_values':{'file-size-faraz':'3 GB'}}
        values = {'نرم_افزار':'Cinema 4D'}
        meta, missing = build_metadata(plan,p,values,item,seo_values(item,[4]))
        self.assertEqual(missing,[])
        self.assertEqual(meta['_نرم_افزار'],'field_123abc')
        self.assertEqual(meta['rank_math_title'],'New SEO')
        self.assertEqual(meta['_faraz_custom_tabs_data'][0]['buttons'][0]['text'],'دانلود')
        self.assertEqual(meta['_faraz_custom_tabs_data'][0]['buttons'][0]['value'],item['download_url'])
        self.assertEqual(meta['woodmart_wc_video_gallery']['0']['نرم_افزار'],'Cinema 4D')
        saved = refresh_reference(p)
        self.assertNotIn('old.example',json.dumps(saved))
        refreshed, missing = build_metadata(plan,saved,{},{
            **item,'template_values':{'file-size-faraz':'3 GB',**meta}},seo_values(item,[4]))
        self.assertEqual(missing,[])
        self.assertEqual(refreshed['_faraz_custom_tabs_data'][0]['buttons'][0]['value'],item['download_url'])
        _, missing = build_metadata(plan,p,{}, {}, {})
        self.assertIn('file-size-faraz',missing)
        self.assertIn('_faraz_custom_tabs_data',missing)
        self.assertIn('woodmart_wc_video_gallery',missing)


class TemplateIntegrationTests(unittest.TestCase):
    setUp = examples.ProductExamplesTests.setUp
    tearDown = examples.ProductExamplesTests.tearDown
    scan = examples.ProductExamplesTests.scan
    upload = examples.ProductExamplesTests.upload

    def test_realistic_template_publishes_only_matching_fields(self):
        self.scan([site_product()])
        id = self.upload()
        answer = {'title':'New title','description':'<p>New</p>','short_description':'Do not send',
                  'slug':'new-title','seo_title':'New SEO','seo_description':'New description',
                  'tags':['unexpected'],'product_meta':{'نرم_افزار':'Blender'}}
        with patch.object(self.w.requests,'post',return_value=examples.Response({
            'choices':[{'message':{'content':json.dumps(answer)}}]})):
            r = self.client.post('/api/items/'+id+'/generate')
        self.assertEqual(r.status_code,200,r.json)
        self.assertIn('_faraz_custom_tabs_data',r.json['template_missing'])
        self.assertEqual(self.client.post('/api/items/'+id+'/publish').status_code,400)
        self.client.post('/api/items/'+id+'/edit',json={
            'download_url':'https://new.example/file.zip','video_url':'https://new.example/video.mp4',
            'template_values':{'file-size-faraz':'3 GB'}})
        payloads = []
        def fake_wp(s,method,path,**kwargs):
            if path == 'wp/v2/media': return examples.Response({'id':20})
            if path == 'wc/v3/products':
                payloads.append(kwargs['json']); return examples.Response({'id':30})
            if path == 'wc/v3/products/30': return examples.Response(payloads[0])
            return examples.Response({})
        with patch.object(self.w,'wp',side_effect=fake_wp):
            r = self.client.post('/api/items/'+id+'/publish')
        self.assertEqual(r.status_code,200,r.json)
        payload = payloads[0]
        self.assertNotIn('short_description',payload)
        self.assertNotIn('tags',payload)
        self.assertFalse(payload['downloadable'])
        self.assertNotIn('downloads',payload)
        meta = {m['key']:m['value'] for m in payload['meta_data']}
        self.assertEqual(meta['rank_math_title'],'New SEO')
        self.assertEqual(meta['file-size-faraz'],'3 GB')
        self.assertNotIn('old.example',json.dumps(payload))

    def test_details_are_generated_in_acf_and_verified_after_save(self):
        p = examples.product(15,'Forest landscape')
        p['meta_data'] = [
            {'key':'faraz_more_details','value':'<h1>Old</h1><h2>Introduction</h2><p>Old text</p>'},
            {'key':'_faraz_more_details','value':'field_123abc'}]
        self.scan([p])
        id = self.upload()
        structure = {'title':'عنوان تازه','sections':[
            {'heading':'معرفی','paragraphs':['متن معرفی تازه']},
            {'heading':'موضوعات','subsections':[{'heading':'موضوع اول','bullets':['تمرین'] }]}]}
        responses = [
            examples.Response({'choices':[{'message':{'content':json.dumps(
                {'title':'Forest landscape','description':'<p>Intro</p>'})}}]}),
            examples.Response({'choices':[{'message':{'content':json.dumps(
                {'details_structure':structure})}}]})]
        with patch.object(self.w.requests,'post',side_effect=responses) as ai:
            r = self.client.post('/api/items/'+id+'/generate')
        self.assertEqual(r.status_code,200,r.json)
        self.assertEqual(ai.call_count,2)
        self.assertEqual(r.json['description'],'<p>Intro</p>')
        self.assertIn('<h1>عنوان تازه</h1>',r.json['product_meta']['faraz_more_details'])
        self.assertEqual(r.json['product_meta']['_faraz_more_details'],'field_123abc')
        sent = []; stored = {}
        def fake_wp(s,method,path,**kwargs):
            if method in ('POST','PUT') and path.startswith('wc/v3/products'):
                sent.append(method); stored.update(kwargs['json']); return examples.Response({'id':30})
            if method == 'GET' and path == 'wc/v3/products/30':
                if len(sent) == 1: return examples.Response({'status':'draft','description':'','meta_data':[]})
                return examples.Response({**stored,'status':'draft'})
            return examples.Response({})
        with patch.object(self.w,'wp',side_effect=fake_wp):
            first = self.client.post('/api/items/'+id+'/publish')
            self.assertEqual(first.status_code,400)
            self.assertEqual(self.w.item(id)['product_id'],30)
            second = self.client.post('/api/items/'+id+'/publish')
        self.assertEqual(second.status_code,200,second.json)
        self.assertEqual(sent,['POST','PUT'])

    def test_external_reference_uses_new_link(self):
        p = examples.product(20,'Forest landscape',kind='external')
        p.update({'external_url':'https://old.example/file','button_text':'دانلود','meta_data':[]})
        self.scan([p])
        id = self.upload()
        answer = {'title':'Forest landscape','description':'<p>New text</p>'}
        with patch.object(self.w.requests,'post',return_value=examples.Response({
            'choices':[{'message':{'content':json.dumps(answer)}}]})):
            r = self.client.post('/api/items/'+id+'/generate')
        self.assertEqual(r.status_code,200,r.json)
        self.assertIn('external_url',r.json['template_missing'])
        self.client.post('/api/items/'+id+'/edit',json={'download_url':'https://new.example/file'})
        sent = []; stored = {}
        def fake_wp(s,method,path,**kwargs):
            if method == 'POST' and path == 'wc/v3/products':
                stored.update(kwargs['json']); sent.append(stored.copy())
                return examples.Response({'id':30})
            if method == 'GET' and path == 'wc/v3/products/30': return examples.Response(stored)
            return examples.Response({})
        with patch.object(self.w,'wp',side_effect=fake_wp):
            r = self.client.post('/api/items/'+id+'/publish')
        self.assertEqual(r.status_code,200,r.json)
        self.assertEqual(sent[0]['type'],'external')
        self.assertEqual(sent[0]['external_url'],'https://new.example/file')
        self.assertEqual(sent[0]['button_text'],'دانلود')
