import io
import json
import unittest
import zipfile
from pathlib import Path
from unittest.mock import MagicMock, patch
from tests.support import temporary_workspace
from tests.test_app import image_bytes

class TaskTests(unittest.TestCase):
    def setUp(self):
        self.ctx=temporary_workspace();self.w=self.ctx.__enter__()
        self.client=self.w.app.test_client()
        self.id=self.client.post('/api/upload',data={'files':(io.BytesIO(image_bytes()),'forest.png')}).json['items'][0]['id']
        self.out=self.w.FILES.parent/'exports'
    def tearDown(self):
        self.ctx.__exit__(None,None,None)
    def create(self,fields):
        return self.client.post('/api/tasks',json={'name':'دسته','output_dir':str(self.out),
            'item_ids':[self.id],'fields':fields,'prompt':'لحن کوتاه','download_template':'https://example.com/{stem}.zip'})
    def test_local_export_and_apply(self):
        self.client.post('/api/settings',json={'openai_key':'test'})
        task=self.create(['title','seo_title','download_url']).json
        response=MagicMock(ok=True)
        response.json.return_value={'choices':[{'message':{'content':json.dumps({
            'title':'جنگل','seo_title':'عنوان','description':'excluded','regular_price':'999','extra':{}})}}]}
        with patch.object(self.w.requests,'post',return_value=response) as post, patch.object(self.w,'wp') as wp:
            r=self.client.post('/api/tasks/'+task['id']+'/run/'+self.id)
        self.assertEqual(r.status_code,200,r.json)
        wp.assert_not_called()
        prompt=json.loads(post.call_args.kwargs['json']['messages'][1]['content'])
        self.assertEqual(prompt['task_instructions'],'لحن کوتاه')
        product=r.json['product']
        self.assertNotIn('description',product)
        self.assertNotIn('regular_price',product)
        self.assertEqual(product['download_button']['label'],'دانلود')
        folder=Path(r.json['folder'])
        self.assertTrue((folder/'preview.webp').is_file())
        self.assertEqual(json.loads((folder/'product.json').read_text(encoding='utf-8')),product)
        with zipfile.ZipFile(folder/'original.zip') as z:self.assertEqual(z.read('forest.png'),image_bytes())
        applied=self.client.post('/api/tasks/'+task['id']+'/apply/'+self.id)
        self.assertEqual(applied.json['task_fields'],task['fields'])
        self.assertEqual(applied.json['download_url'],'https://example.com/forest.zip')
    def test_invalid_path_and_field(self):
        self.assertEqual(self.create(['unknown']).status_code,400)
        r=self.client.post('/api/tasks',json={'name':'x','output_dir':'relative','item_ids':[self.id],'fields':['title']})
        self.assertEqual(r.status_code,400)
    def test_publish_button_and_exclusions(self):
        from tests.test_product_cloning import WooStore
        self.client.post('/api/settings',json={'wp_url':'https://example.com','consumer_key':'key','consumer_secret':'secret','wp_user':'user','wp_password':'pass'})
        self.client.post('/api/items/'+self.id+'/edit',json={'title':'عنوان','download_url':'https://example.com/file.zip'})
        it=self.w.item(self.id);it['task_fields']=['title','download_url']
        it['task_download_button']={'label':'دانلود','url':'https://example.com/file.zip'}
        self.w.save_item(it);woo=WooStore()
        with patch.object(self.w,'wp',woo):
            r=self.client.post('/api/items/'+self.id+'/publish')
        self.assertEqual(r.status_code,200,r.json)
        payload=next(k['json'] for m,p,k in reversed(woo.calls) if m in ('PUT','POST')
                     and p=='wc/v3/products/101' and 'description' in k.get('json',{}))
        self.assertNotIn('regular_price',payload)
        self.assertNotIn('categories',payload)
        self.assertIn('دانلود',payload['description'])
