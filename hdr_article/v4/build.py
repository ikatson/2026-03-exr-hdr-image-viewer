"""Put the pictures, videos, data, code sample and playground into the article. Usage: python3 build.py output.html"""
import base64, html, re, sys, pathlib
here = pathlib.Path(__file__).parent
mime = {'jpg': 'image/jpeg', 'webp': 'image/webp', 'mp4': 'video/mp4'}
put = lambda text: re.sub(r'\{\{([\w./]+)\}\}', fill, text)
def fill(m):
    f = here/m[1]; kind = f.suffix[1:]
    if kind == 'html': return put(f.read_text().strip())
    if kind == 'json': return f.read_text().strip()
    if kind == 'js': return f.read_text().strip()
    if kind == 'gz': return base64.b64encode(f.read_bytes()).decode()
    if kind == 'py': return html.escape(f.read_text().strip(), quote=False)
    return f'data:{mime[kind]};base64,' + base64.b64encode(f.read_bytes()).decode()
pathlib.Path(sys.argv[1]).write_text(put((here/'template.html').read_text()))
