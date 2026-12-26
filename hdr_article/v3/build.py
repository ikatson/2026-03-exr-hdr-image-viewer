"""Embed the images into template.html. Usage: python3 build.py output.html"""
import base64, re, sys, pathlib
here = pathlib.Path(__file__).parent
mime = {'jpg': 'image/jpeg', 'avif': 'image/avif', 'webp': 'image/webp'}
uri = lambda m: f"data:{mime[m[1].rsplit('.')[-1]]};base64," + base64.b64encode((here / m[1]).read_bytes()).decode()
pathlib.Path(sys.argv[1]).write_text(re.sub(r'\{\{([\w.]+)\}\}', uri, (here / 'template.html').read_text()))
