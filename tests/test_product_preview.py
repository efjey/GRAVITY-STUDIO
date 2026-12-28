import io
import unittest
from unittest.mock import patch

from product_preview import product_links, preview_blocks, remember_draft, check_draft_version
from product_templates import verify_descriptions
from tests.support import temporary_workspace
from tests.test_app import image_bytes
from tests.test_product_cloning import WooStore


class PreviewTests(unittest.TestCase):
    def test_links_preserve_permalink_query_and_install_directory(self):
        links = product_links('https://example.com/shop/', {
            'id':42, 'permalink':'https://example.com/shop/?post_type=product&p=42&preview=false'})
        self.assertEqual(links['wp_editor_url'], 'https://example.com/shop/wp-admin/post.php?post=42&action=edit')
        self.assertEqual(links['site_preview_url'], 'https://example.com/shop/?post_type=product&p=42&preview=true')
        self.assertEqual(product_links('https://example.com', {'id':42})['site_preview_url'], '')

    def test_preview_text_and_version(self):
        blocks = preview_blocks('<h2>عنوان</h2><p>متن <b>محصول</b></p><script>hidden</script>')
        self.assertEqual(blocks, [{'tag':'h2','text':'عنوان'}, {'tag':'p','text':'متن محصول'}])
        product = {'name':'A','meta_data':[{'key':'custom','value':'one'}]}
        item = {'template_plan':{'meta_keys':['custom']}}
        remember_draft(item, product)
        check_draft_version(item, {**product, 'date_modified':'later'})
        with self.assertRaises(ValueError):
            check_draft_version(item, {**product,'name':'B'})

    def test_verification_checks_downloads_and_flags(self):
        issues = verify_descriptions({'downloads':[{'file':'https://example.com/a.zip'}],
                                      'downloadable':True, 'status':'draft'},
                                     {'downloads':[], 'downloadable':False, 'status':'draft'})
        self.assertEqual(set(issues), {'downloads','downloadable'})

    def test_live_preview_pull_and_conflict(self):
        with temporary_workspace() as w:
            client = w.app.test_client(); woo = WooStore()
            client.post('/api/settings', json={'wp_url':'https://example.com','consumer_key':'key',
                'consumer_secret':'secret','wp_user':'user','wp_password':'pass'})
            id = client.post('/api/upload', data={'files':(io.BytesIO(image_bytes()),'Ocean.png')}).json['items'][0]['id']
            with patch.object(w, 'wp', woo):
                self.assertEqual(client.post('/api/items/'+id+'/clone').status_code, 200)
                woo.products[101].update(name='عنوان تازه', description='<p>متن واقعی</p>',
                    permalink='https://example.com/product/sea/', images=[{'id':88,'src':'https://example.com/a.webp'}])
                response = client.get('/preview/'+id)
                self.assertEqual(response.status_code, 200)
                self.assertIn('متن واقعی', response.get_data(as_text=True))
                self.assertIn('https://example.com/product/sea/?preview=true', response.get_data(as_text=True))
                result = client.post('/api/items/'+id+'/pull-draft')
                self.assertEqual(result.status_code, 200, result.json)
                self.assertEqual(result.json['title'], 'عنوان تازه')
                woo.products[101]['name'] = 'تغییر بیرونی'
                result = client.post('/api/items/'+id+'/publish')
                self.assertEqual(result.status_code, 400)
                self.assertEqual(woo.products[101]['name'], 'تغییر بیرونی')
