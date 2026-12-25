"""Read-only connection checks and isolated local processing checks."""
import io
import tempfile
import time
import zipfile
from pathlib import Path
from urllib.parse import quote

import requests
from PIL import Image

CHECKS = ('wordpress', 'media', 'openai', 'ftp', 'download', 'local')

def check(stage, s, wp, ftp_connection, render_webp, validate_url):
    started = time.monotonic()
    status, detail = 'pass', ''
    try:
        if stage == 'wordpress':
            if not all(s.get(k) for k in ('wp_url','consumer_key','consumer_secret')):
                raise ValueError('نشانی و کلیدهای ووکامرس را ذخیره کنید.')
            wp(s, 'GET', 'wc/v3/products', params={'per_page':1}, timeout=20)
            wp(s, 'OPTIONS', 'wc/v3/products', timeout=20)
            detail = 'خواندن محصولات و دریافت ساختار API موفق بود. ایجاد محصول آزمایش نشد.'
        elif stage == 'media':
            if not all(s.get(k) for k in ('wp_url','wp_user','wp_password')):
                raise ValueError('نام کاربری و رمز برنامه وردپرس را ذخیره کنید.')
            user = wp(s, 'GET', 'wp/v2/users/me', params={'context':'edit'}, timeout=20).json()
            wp(s, 'OPTIONS', 'wp/v2/media', timeout=20)
            caps = user.get('capabilities')
            if caps is None:
                status, detail = 'warn', 'ورود موفق بود، اما مجوز بارگذاری از پاسخ قابل تشخیص نیست.'
            elif not caps.get('upload_files'):
                status, detail = 'error', 'حساب وردپرس مجوز بارگذاری رسانه ندارد.'
            else:
                detail = 'ورود و مجوز رسانه تأیید شد. فایلی بارگذاری نشد.'
        elif stage in ('openai', 'ai_generate'):
            if not s.get('openai_key'): raise ValueError('کلید OpenAI را ذخیره کنید.')
            headers = {'Authorization':'Bearer ' + s['openai_key']}
            model = s.get('openai_model') or 'gpt-4o-mini'
            res = requests.get('https://api.openai.com/v1/models/' + quote(model, safe=''), headers=headers, timeout=20)
            if not res.ok: raise ValueError(f'OpenAI مدل را نپذیرفت ({res.status_code}).')
            if stage == 'ai_generate':
                res = requests.post('https://api.openai.com/v1/chat/completions', headers=headers, timeout=60,
                    json={'model':model,'max_completion_tokens':32,'messages':[{'role':'user','content':'Reply OK.'}]})
                if not res.ok: raise ValueError(f'آزمون تولید پذیرفته نشد ({res.status_code}).')
                detail = 'درخواست تولید واقعی پذیرفته شد. ممکن است هزینه اندکی ثبت شود.'
            else:
                detail = 'کلید و دسترسی به مدل تأیید شد. برای آزمون تولید از دکمه جداگانه استفاده کنید.'
        elif stage == 'ftp':
            if not all(s.get(k) for k in ('ftp_host','ftp_user','ftp_password')):
                raise ValueError('اطلاعات اتصال هاست را ذخیره کنید.')
            with ftp_connection(s) as ftp:
                ftp.cwd(s.get('ftp_path') or '/')
                ftp.nlst()
                path = ftp.pwd()
            detail = f'ورود و خواندن مسیر {path} موفق بود. مجوز نوشتن آزمایش نشد.'
        elif stage == 'download':
            url = validate_url(s.get('download_base') or '')
            res = requests.head(url, timeout=20, allow_redirects=True)
            if not res.ok:
                status, detail = 'warn', f'دامنه پاسخ {res.status_code} داد. پاسخ ریشه لزوماً وضعیت فایل ZIP را نشان نمی‌دهد.'
            else:
                detail = 'دامنه پاسخ داد. دسترسی فایل ZIP پس از انتقال باید جداگانه بررسی شود.'
        elif stage == 'local':
            with tempfile.TemporaryDirectory() as tmp:
                folder = Path(tmp)
                Image.new('RGB',(320,240),'#a77acb').save(folder/'source.png')
                out = render_webp({'id':'probe','original':'source.png'}, s, folder)
                with Image.open(out) as im:
                    if im.format != 'WEBP': raise ValueError('خروجی WebP معتبر نیست.')
                archive = io.BytesIO()
                with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
                    z.write(folder/'source.png','source.png')
                with zipfile.ZipFile(archive) as z:
                    if z.testzip() is not None: raise ValueError('ZIP معتبر نیست.')
            detail = 'تبدیل WebP، واترمارک و ساخت ZIP با تصویر آزمایشی موفق بود.'
        else:
            raise ValueError('مرحله ناشناخته است.')
    except requests.RequestException:
        status, detail = 'error', 'ارتباط با سرویس برقرار نشد. نشانی و دسترسی شبکه را بررسی کنید.'
    except Exception as exc:
        # Report known configuration/API messages without exposing connection details.
        status = 'error'
        detail = str(exc) if isinstance(exc, ValueError) else 'آزمون انجام نشد. تنظیمات و دسترسی سرویس را بررسی کنید.'
    return {'status':status, 'detail':detail, 'milliseconds':round((time.monotonic()-started)*1000)}
