"""Build a source-only hosting archive without workspace data or credentials."""
from pathlib import Path
import zipfile

root = Path(__file__).resolve().parent
files = [
    'app.py', 'diagnostics.py', 'task_workspace.py', 'product_examples.py', 'product_templates.py', 'wsgi.py', 'passenger_wsgi.py',
    'requirements.txt', 'requirements-hosting.txt', 'package_hosting.py',
    'HOSTING.md', 'templates/index.html', 'static/app.js', 'static/app.css',
    'static/diagnostics.css', 'static/tasks.js', 'static/tasks.css', 'static/examples.js',
]
out = root / 'gravity-hosting.zip'
with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as archive:
    for name in files:
        archive.write(root / name, name)
print(out)
