"""Optional UI smoke test. Requires Playwright and a local Chrome executable."""
import os
import json
from contextlib import nullcontext
from unittest.mock import MagicMock, patch
from pathlib import Path
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright
from tests.support import temporary_workspace
from tests.test_app import image_bytes

def main():
    browser_path = os.environ.get('CHROME_PATH', r'C:\Program Files\Google\Chrome\Application\chrome.exe')
    with temporary_workspace() as workspace, sync_playwright() as p:
        app = workspace.app
        with app.test_client() as client:
            client.post('/api/settings', json={'wp_url':'https://example.com'})
        publish_fail = [True]
        mock_checks = [False]
        fail_openai = [True]
        def fake_wp(s, method, path, **kwargs):
            if publish_fail[0]:
                raise ValueError('خطای آزمایشی 401')
            response = MagicMock()
            response.json.return_value = {'id':123}
            return response
        browser = p.chromium.launch(executable_path=browser_path)
        page = browser.new_page(viewport={'width': 1440, 'height': 900})
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        def dispatch(route):
            req = route.request
            url = urlparse(req.url)
            path = url.path + ('?' + url.query if url.query else '')
            if mock_checks[0] and url.path.startswith('/api/diagnostics/'):
                stage = url.path.rsplit('/',1)[-1]
                if stage == 'openai' and fail_openai[0]:
                    route.abort()
                    return
                route.fulfill(status=200, content_type='application/json',
                    body=json.dumps({'status':'pass','detail':'آزمون محلی','milliseconds':1}))
                return
            def example_wp(*args, **kwargs):
                response = MagicMock()
                response.headers = {'X-WP-TotalPages':'1'}
                response.json.return_value = [
                    {'id':1,'name':'Forest landscape','slug':'forest-landscape','type':'simple',
                     'categories':[{'id':4,'name':'Nature'}], 'virtual':True,
                     'attributes':[{'name':'Format','options':['PNG']}],
                     'meta_data':[{'key':'license_label','value':'Personal'},
                                  {'key':'faraz_more_details','value':'<h1>Forest</h1><h2>Introduction</h2><p>Text</p>'}]}]
                return response
            mock = (patch.object(workspace, 'wp', fake_wp) if path.endswith('/publish') else
                    patch.object(workspace, 'wp', example_wp) if '/api/product-examples/scans/' in path
                    else nullcontext())
            with mock, app.test_client() as client:
                response = client.open(path, method=req.method, data=req.post_data_buffer,
                    content_type=req.headers.get('content-type'))
                route.fulfill(status=response.status_code, body=response.data,
                    content_type=response.content_type)
        page.route('http://gravity.local/**', dispatch)
        page.goto('http://gravity.local/')
        page.wait_for_function("document.querySelector('#navCount').textContent !== '۰' || document.querySelector('#toast').className === ''")
        for view in ['queue', 'tasks', 'fields', 'examples', 'files', 'connections', 'diagnostics', 'settings', 'home']:
            page.locator('[data-view="'+view+'"]').click()
            assert page.locator('#'+view).is_visible(), view
        page.locator('[data-view="diagnostics"]').click()
        page.locator('#scanAllProducts').click()
        page.locator('#exampleConfigPanel').wait_for()
        assert page.locator('.exampleField[value=attributes]').is_checked()
        page.locator('#saveExamples').click()
        page.wait_for_function("document.querySelector('#toast').textContent.includes('الگوی محصولات ذخیره')")
        page.locator('[data-view="diagnostics"]').click()
        page.locator('[data-stage="local"]').click()
        page.wait_for_function("document.querySelector('[data-stage=local]').parentElement.querySelector('.check-badge').classList.contains('pass')")
        mock_checks[0] = True
        page.evaluate("busy=true")
        page.locator('#runChecks').click()
        page.wait_for_function("document.querySelector('#checkSummary').textContent.includes('۶ از ۶')")
        assert page.locator('[data-stage=openai]').locator('..').locator('.check-badge.error').is_visible()
        fail_openai[0] = False
        page.locator('[data-stage=openai]').click()
        page.wait_for_function("document.querySelector('[data-stage=openai]').parentElement.querySelector('.check-badge').classList.contains('pass')")
        page.evaluate("busy=false")
        mock_checks[0] = False
        page.locator('#fileInput').set_input_files({'name':'sample.png','mimeType':'image/png','buffer':image_bytes()})
        page.locator('.edit').first.click()
        assert page.locator('#editor').is_visible()
        page.wait_for_function("document.querySelector('#templateLayout').textContent.includes('Forest landscape')")
        assert page.locator('#referenceChoice option').count() >= 2
        assert page.locator('#siteDetailsBox').is_visible()
        page.locator('#editForm [name=title]').fill('محصول آزمایشی')
        page.locator('#editRender').click()
        page.wait_for_function("document.querySelector('#editImage').src.includes('.webp')")
        page.locator('#editForm button[type=submit]').click()
        assert page.locator('#queueList').get_by_text('محصول آزمایشی').is_visible()
        page.on('dialog', lambda dialog: dialog.accept())
        page.locator('.edit').first.click()
        page.locator('#editPublish').click()
        page.wait_for_function("document.querySelector('#editPublishStatus').textContent.includes('دوباره تولید')")
        page.locator('#closeEditor').click()
        page.locator('[data-view="examples"]').click()
        page.locator('#exampleEnabled').uncheck()
        page.locator('#saveExamples').click()
        page.wait_for_function("state.settings.use_product_examples === false")
        page.locator('[data-view="queue"]').click()
        page.locator('.edit').first.click()
        page.locator('#editPublish').click()
        page.wait_for_function("document.querySelector('#editPublishStatus').textContent.includes('401')")
        assert page.locator('#editor').is_visible()
        publish_fail[0] = False
        page.locator('#editPublish').click()
        page.locator('.preview-link').wait_for()
        page.locator('.pick').first.check()
        page.locator('#createTaskFromQueue').click()
        page.locator('#taskForm [name=name]').fill('تسک آزمایشی')
        page.locator('#taskForm [name=output_dir]').fill(str(workspace.FILES.parent/'exports'))
        page.locator('#taskForm [name=download_template]').fill('https://example.com/{stem}.zip')
        for field in page.locator('.task-field').all():
            field.uncheck()
        page.locator('.task-field[value=download_url]').check()
        page.locator('#taskForm button[type=submit]').click()
        page.locator('.task-run').wait_for()
        page.locator('.task-run').click()
        page.locator('.task-result').wait_for()
        page.locator('.task-result').first.click()
        assert 'دانلود' in page.locator('#taskJson').text_content()
        assert not errors, errors
        browser.close()
        print('Browser smoke test passed.')

if __name__ == '__main__':
    main()
