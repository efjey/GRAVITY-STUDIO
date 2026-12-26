import io
import json
import unittest
from unittest.mock import patch
from PIL import Image
from tests.support import temporary_workspace


class Response:
    def __init__(self, value, pages=1):
        self.value = value
        self.headers = {'X-WP-TotalPages': str(pages)}
        self.ok = True
        self.status_code = 200

    def json(self):
        return self.value


def product(id, name, category=4, kind='simple'):
    return {'id':id, 'name':name, 'slug':name.lower().replace(' ','-'), 'type':kind,
            'description':'<p>Site description</p>', 'short_description':'Short text',
            'categories':[{'id':category,'name':'Nature'}], 'tags':[],
            'attributes':[{'id':1,'name':'Format','options':['PNG'],'visible':True}],
            'virtual':True, 'regular_price':'120',
            'meta_data':[{'key':'license_label','value':'Personal'},
                         {'key':'_custom_note','value':'Sample'},
                         {'key':'_download','value':'https://example.com/old.zip'}]}


class ProductExamplesTests(unittest.TestCase):
    def setUp(self):
        self.ctx = temporary_workspace()
        self.w = self.ctx.__enter__()
        self.client = self.w.app.test_client()
        self.w.save_settings({**self.w.settings(), 'wp_url':'https://example.com',
                              'openai_key':'test', 'download_meta_key':'_download'})

    def tearDown(self):
        self.ctx.__exit__(None,None,None)

    def scan(self, rows, limit=100):
        r = self.client.post('/api/product-examples/scans',
                             json={'limit':limit,'status':'publish','meta_keys':['_custom_note']})
        self.assertEqual(r.status_code,200)
        sid = r.json['id']
        with patch.object(self.w,'wp',return_value=Response(rows)) as call:
            r = self.client.post('/api/product-examples/scans/'+sid+'/next',json={})
        self.assertEqual(r.status_code,200)
        self.assertEqual(call.call_args.args[1:3],('GET','wc/v3/products'))
        return r.json

    def upload(self):
        buf = io.BytesIO()
        Image.new('RGB',(20,20)).save(buf,'PNG')
        buf.seek(0)
        return self.client.post('/api/upload',data={'files':(buf,'forest landscape.png')}).json['items'][0]['id']

    def test_scan_configure_generate_and_publish(self):
        scan = self.scan([product(1,'Forest landscape'),product(2,'Forest landscape art'),
                          product(3,'Ocean',8,'variable')])
        self.assertEqual(scan['status'],'complete')
        self.assertEqual(scan['simple_count'],2)
        self.assertIn('attributes',scan['suggested_fields'])
        self.assertIn('license_label',scan['meta_keys'])
        self.assertEqual(self.client.post('/api/product-examples/config',json={
            'enabled':True,'copy_price':True,'field_keys':['attributes','virtual'],
            'meta_keys':['license_label','_custom_note']}).status_code,200)
        id = self.upload()
        matches = self.client.get('/api/product-examples/match/'+id).json['matches']
        self.assertEqual(matches[0]['id'],1)
        result = {'title':'Forest landscape','description':'<p>New</p>','slug':'forest-landscape',
                  'tags':[], 'seo_title':'Forest','seo_description':'Description',
                  'extra':{'attributes':[{'name':'Format','options':['PNG','invented']}],
                           'virtual':False}, 'product_meta':{'license_label':'Personal','_custom_note':'Sample'}}
        with patch.object(self.w.requests,'post',return_value=Response({
            'choices':[{'message':{'content':json.dumps(result)}}]})) as ai:
            r = self.client.post('/api/items/'+id+'/generate',json={})
        self.assertEqual(r.status_code,200, r.json)
        prompt = json.loads(ai.call_args.kwargs['json']['messages'][1]['content'])
        self.assertTrue(prompt['reference_products'])
        self.assertEqual(r.json['categories'],[4])
        self.assertEqual(r.json['extra']['attributes'][0]['options'],['PNG'])
        self.assertTrue(r.json['extra']['virtual'])
        self.assertEqual(r.json['regular_price'],'120')
        self.assertNotIn('_download',r.json['product_meta'])
        sent = []
        def fake_wp(s,method,path,**kwargs):
            if path == 'wp/v2/media': return Response({'id':20})
            if path == 'wc/v3/products':
                sent.append(kwargs['json']); return Response({'id':30})
            if path == 'wc/v3/products/30': return Response(sent[0])
            return Response({})
        with patch.object(self.w,'wp',side_effect=fake_wp):
            r = self.client.post('/api/items/'+id+'/publish',json={})
        self.assertEqual(r.status_code,200,r.json)
        self.assertEqual(sent[0]['status'],'draft')
        self.assertIn({'key':'license_label','value':'Personal'},sent[0]['meta_data'])

    def test_scan_limit_cancel_and_invalid_selection(self):
        scan = self.scan([product(1,'One'),product(2,'Two')],limit=1)
        self.assertEqual(scan['count'],1)
        r = self.client.post('/api/product-examples/config',json={'field_keys':['sku']})
        self.assertEqual(r.status_code,400)
        r = self.client.post('/api/product-examples/scans',json={'limit':0})
        sid = r.json['id']
        self.assertEqual(self.client.post('/api/product-examples/scans/'+sid+'/cancel').status_code,200)
        self.assertEqual(self.client.post('/api/product-examples/scans/'+sid+'/next').status_code,400)
        self.assertEqual(self.client.get('/api/product-examples').json['scan']['id'],scan['id'])

    def test_pagination_and_site_change(self):
        r = self.client.post('/api/product-examples/scans',json={'limit':0})
        sid = r.json['id']
        with patch.object(self.w,'wp',side_effect=[Response([product(1,'One')],2),
                                                 Response([product(2,'Two')],2)]):
            first = self.client.post('/api/product-examples/scans/'+sid+'/next').json
            second = self.client.post('/api/product-examples/scans/'+sid+'/next').json
        self.assertEqual(first['status'],'running')
        self.assertEqual(second['count'],2)
        self.assertEqual(second['status'],'complete')
        self.client.post('/api/settings',json={'wp_url':'https://other.example'})
        self.assertIsNone(self.client.get('/api/product-examples').json['scan'])


if __name__ == '__main__':
    unittest.main()
