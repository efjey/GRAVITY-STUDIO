import io
import unittest
from unittest.mock import MagicMock, patch
from tests.support import temporary_workspace
from tests.test_app import image_bytes

class DraftGuardTests(unittest.TestCase):
    def test_existing_live_product_is_not_changed(self):
        with temporary_workspace() as w, w.app.test_client() as client:
            client.post('/api/settings', json={'wp_url':'https://example.com'})
            r=client.post('/api/upload',data={'files':(io.BytesIO(image_bytes()),'sample.png')})
            id=r.json['items'][0]['id'];it=w.item(id);it['product_id']=42;w.save_item(it)
            response=MagicMock()
            response.json.return_value={'status':'publish'}
            with patch.object(w,'wp',return_value=response) as wp:
                r=client.post('/api/items/'+id+'/publish')
            self.assertEqual(r.status_code,400)
            self.assertEqual(wp.call_count,1)
            self.assertEqual(wp.call_args.args[1],'GET')
