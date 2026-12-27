import io
import json
import unittest
import zipfile
from unittest.mock import MagicMock, patch
from PIL import Image
from tests.support import temporary_workspace

def image_bytes():
    data = io.BytesIO()
    Image.new('RGB', (480, 320), '#b580d4').save(data, 'PNG')
    return data.getvalue()

class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.ctx = temporary_workspace()
        self.w = self.ctx.__enter__()
        self.client = self.w.app.test_client()
    def tearDown(self):
        self.ctx.__exit__(None, None, None)
    def upload(self):
        response = self.client.post('/api/upload', data={'files': (io.BytesIO(image_bytes()), 'sample.png')})
        self.assertEqual(response.status_code, 200)
        return response.json['items'][0]['id']
    def test_upload_render_edit_delete(self):
        id = self.upload()
        self.assertEqual(self.client.post('/api/items/'+id+'/render').status_code, 200)
        with Image.open(self.w.FILES / (id+'.webp')) as im:
            self.assertEqual(im.format, 'WEBP')
            self.assertEqual(im.size, (480,320))
        response = self.client.post('/api/items/'+id+'/edit', json={'title':'محصول نمونه','categories':[3]})
        self.assertEqual(response.json['title'], 'محصول نمونه')
        self.assertEqual(self.client.delete('/api/items/'+id).status_code, 200)
        self.assertEqual(self.w.items(), [])
    def test_settings_hide_credentials_and_watermark(self):
        r = self.client.post('/api/settings', json={'openai_key':'secret','watermark_count':99,'watermark_opacity':-3})
        self.assertNotIn('openai_key', r.json['settings'])
        self.assertEqual(r.json['settings']['watermark_count'], 36)
        self.assertEqual(r.json['settings']['watermark_opacity'], 0)
        self.assertTrue(r.json['configured']['ai'])
        self.client.post('/api/settings', json={'watermark_count':9,'watermark_opacity':24})
        stamp = self.client.post('/api/watermark', data={'file':(io.BytesIO(image_bytes()),'stamp.png')})
        self.assertEqual(stamp.status_code, 200)
        id = self.upload()
        self.assertEqual(self.client.post('/api/items/'+id+'/render').status_code, 200)
    def test_generation_requires_woocommerce_connection(self):
        id = self.upload()
        self.client.post('/api/settings', json={'openai_key':'test'})
        response = MagicMock(ok=True)
        response.json.return_value = {'choices':[{'message':{'content':json.dumps({'title':'محصول','description':'<p>متن</p>','tags':['نمونه'],'extra':{}})}}]}
        with patch.object(self.w.requests, 'post', return_value=response) as post:
            r = self.client.post('/api/items/'+id+'/generate')
        self.assertEqual(r.status_code, 400)
        post.assert_not_called()
    def test_transfer_preserves_original(self):
        id = self.upload()
        self.client.post('/api/settings', json={'ftp_path':'/downloads','download_base':'https://gravitydl.ir'})
        ftp = MagicMock()
        from contextlib import contextmanager
        @contextmanager
        def connection(_):
            yield ftp
        with patch.object(self.w,'ftp_connection',connection):
            r = self.client.post('/api/items/'+id+'/transfer')
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.json['download_url'].startswith('https://gravitydl.ir/downloads/'))
        with zipfile.ZipFile(self.w.FILES / (id+'.zip')) as z:
            self.assertEqual(z.read('sample.png'), image_bytes())
        ftp.storbinary.assert_called_once()
    def test_public_download_path_and_copy_fallback(self):
        self.assertEqual(self.w.public_download_url('https://gravitydl.ir',
            '/public_html/packages/downloads/Laerning/test','example.zip'),
            'https://gravitydl.ir/packages/downloads/Laerning/test/example.zip')
        self.assertEqual(self.w.public_download_url('https://gravitydl.ir/packages',
            '/public_html/packages/downloads','example.zip'),
            'https://gravitydl.ir/packages/downloads/example.zip')
        data=self.w.complete_copy_fields({'title':'محصول','description':'<p>توضیح محصول</p>'})
        self.assertIn('توضیح محصول',data['short_description'])
        self.assertEqual(data['seo_title'],'محصول')
        self.assertEqual(data['tags'],['محصول'])
    def test_publish_requires_a_clone(self):
        id = self.upload()
        self.client.post('/api/settings', json={'wp_url':'https://example.com'})
        self.client.post('/api/items/'+id+'/edit', json={'title':'نمونه','download_url':'https://gravitydl.ir/a.zip'})
        calls = []
        def wp(s, method, path, **kwargs):
            calls.append((method,path,kwargs))
            r = MagicMock()
            r.json.return_value = {'id':17, 'permalink':'https://example.com/product/17'}
            return r
        with patch.object(self.w,'wp',wp):
            r = self.client.post('/api/items/'+id+'/publish')
        self.assertEqual(r.status_code, 400)
        self.assertEqual(calls, [])
    def test_scan_and_required_field(self):
        self.client.post('/api/settings', json={'wp_url':'https://example.com/wp-admin/'})
        def wp(s, method, path, **kwargs):
            r = MagicMock()
            r.headers = {'X-WP-TotalPages':'1'}
            if method == 'OPTIONS':
                r.json.return_value = {'endpoints':[{'methods':['POST'],'args':{
                    'name':{'type':'string'}, 'custom_field':{'type':'string','required':True}}}]}
            else:
                r.json.return_value = [{'id':4,'name':'دسته'}]
            return r
        with patch.object(self.w,'wp',wp):
            r = self.client.post('/api/wp/scan')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(r.json['fields']), 2)
        self.assertEqual(self.w.settings()['wp_url'], 'https://example.com')
        self.client.post('/api/settings', json={'field_keys':['custom_field']})
        id = self.upload()
        self.assertEqual(self.client.post('/api/items/'+id+'/publish').status_code, 400)

if __name__ == '__main__':
    unittest.main()
