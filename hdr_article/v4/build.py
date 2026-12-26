"""Put the pictures, videos, data and code sample into a template. Usage: python3 build.py output.html [template.html]"""
import base64, html, re, sys, pathlib
here = pathlib.Path(__file__).parent
mime = {'jpg': 'image/jpeg', 'webp': 'image/webp', 'mp4': 'video/mp4'}
def fill(m):
    if m[1] == 'article.css': return re.search(r'<style>\n(.*?)</style>', (here/'template.html').read_text(), re.S)[1]
    f = here/m[1]; kind = f.suffix[1:]
    if kind == 'json': return f.read_text().strip()
    if kind == 'py': return html.escape(f.read_text().strip(), quote=False)
    return f'data:{mime[kind]};base64,' + base64.b64encode(f.read_bytes()).decode()
page = here/(sys.argv[2] if len(sys.argv) > 2 else 'template.html')
pathlib.Path(sys.argv[1]).write_text(re.sub(r'\{\{([\w.]+)\}\}', fill, page.read_text()))
