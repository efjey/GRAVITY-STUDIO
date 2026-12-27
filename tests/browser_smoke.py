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
from tests.test_product_cloning import WooStore

def main():
    browser_path = os.environ.get('CHROME_PATH', r'C:\Program Files\Google\Chrome\Application\chrome.exe')
    with temporary_workspace() as workspace, sync_playwright() as p:
        app = workspace.app
        with app.test_client() as client:
            client.post('/api/settings', json={'wp_url':'https://example.com','consumer_key':'key','consumer_secret':'secret','wp_user':'user','wp_password':'pass','openai_key':'test','auto_clone':True})
        publish_fail = [True]
        mock_checks = [False]
        fail_openai = [True]
        woo=WooStore()
        def fake_wp(s, method, path, **kwargs):
            if publish_fail[0]:
                raise ValueError('خطای آزمایشی 401')
            return woo(s,method,path,**kwargs)
        ai=MagicMock(ok=True)
        ai.json.return_value={'choices':[{'message':{'content':json.dumps({
            'title':'محصول آزمایشی','description':'<p>New intro</p>','short_description':'Summary',
            'slug':'ocean','seo_title':'Ocean SEO','tags':[],
            'details_structure':{'title':'Ocean','sections':[{'heading':'Topics','paragraphs':['New content']}]}
        })}}]}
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
            from contextlib import ExitStack
            mock=ExitStack()
            if url.path.startswith('/api/clone-sources'):
                mock.enter_context(patch.object(workspace,'wp',woo))
            if url.path.endswith('/clone'):
                mock.enter_context(patch.object(workspace,'wp',woo))
            if url.path.endswith('/generate'):
                mock.enter_context(patch.object(workspace,'wp',woo))
                mock.enter_context(patch.object(workspace.requests,'post',return_value=ai))
            if url.path.endswith('/publish'):
                mock.enter_context(patch.object(workspace,'wp',fake_wp))
            with mock, app.test_client() as client:
                response = client.open(path, method=req.method, data=req.post_data_buffer,
                    content_type=req.headers.get('content-type'))
                route.fulfill(status=response.status_code, body=response.data,
                    content_type=response.content_type)
        page.route('http://gravity.local/**', dispatch)
        page.goto('http://gravity.local/')
        page.wait_for_function("document.querySelector('#navCount').textContent !== '۰' || document.querySelector('#toast').className === ''")
        for view in ['queue', 'tasks', 'fields', 'cloning', 'files', 'connections', 'diagnostics', 'settings', 'home']:
            page.locator('[data-view="'+view+'"]').click()
            assert page.locator('#'+view).is_visible(), view
        page.locator('[data-view="diagnostics"]').click()
        page.locator('[data-view="cloning"]').click()
        page.locator('#findCloneSources').click()
        page.locator('#cloneSourceResults button').first.click()
        page.locator('#cloneSourceId').fill('0')
        page.locator('#saveCloneSettings').click()
        page.wait_for_function("state.settings.clone_source_id === 0")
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
        page.on('dialog', lambda dialog: dialog.accept())
        page.locator('#siteDetailsBox').wait_for()
        assert page.locator('#siteDetailsHtml').input_value()
        assert woo.copies == 1
        page.locator('#editForm [name=download_url]').fill('https://example.com/new.zip')
        page.locator('#editForm [name=title]').fill('محصول آزمایشی')
        page.locator('#editRender').click()
        page.wait_for_function("document.querySelector('#editImage').src.includes('.webp')")
        page.locator('#editForm button[type=submit]').click()
        assert page.locator('#queueList').get_by_text('محصول آزمایشی').is_visible()
        page.locator('.edit').first.click()
        page.locator('#editPublish').click()
        page.wait_for_function("document.querySelector('#editPublishStatus').textContent.includes('401')")
        page.locator('#closeEditor').click()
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
