"""Build public support pages from the same text bundled in the offline app."""
import json,html
from pathlib import Path
root=Path(__file__).resolve().parents[1]
data=json.loads((root/'assets/legal/mizulog-pages.json').read_text())
style='''*{box-sizing:border-box}body{margin:0;background:#f5fafa;color:#203b40;font:16px/1.85 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}main{max-width:760px;margin:auto;padding:40px 22px 64px}a{color:#087e8d;text-underline-offset:4px}header{border-bottom:1px solid #dbe8e9;padding-bottom:24px;margin-bottom:32px}.brand{font-size:23px;letter-spacing:-.6px;font-weight:700;text-decoration:none}nav{display:flex;gap:20px;flex-wrap:wrap;font-size:14px;margin-top:14px}h1{font-size:28px;line-height:1.4;margin:28px 0 10px}h2{font-size:18px;margin:28px 0 8px}p{margin:0 0 14px;white-space:pre-line}small{color:#71878b}footer{margin-top:44px;border-top:1px solid #dbe8e9;padding-top:20px;font-size:13px}.contact{display:inline-block;background:#087e8d;color:#fff;padding:10px 20px;border-radius:12px;text-decoration:none;margin:12px 0}'''
for page in ['help','privacy','support']:
 doc=data[page]
 sections=''.join('<section><h2>'+html.escape(s['title'])+'</h2><p>'+html.escape(s['body'])+'</p></section>' for s in doc['sections'])
 contact='<a class="contact" href="mailto:pxiaxiang@gmail.com?subject=Mizulog">メールで問い合わせる</a>' if page=='support' else ''
 content=f'''<!doctype html><html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{html.escape(doc['title'])} | Mizulog</title><meta name="description" content="Mizulogの{html.escape(doc['title'])}"><meta name="referrer" content="no-referrer"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'"><style>{style}</style></head><body><main><header><a class="brand" href="/help.html">Mizulog</a><nav><a href="/help.html">使い方</a><a href="/support.html">お問い合わせ</a><a href="/privacy.html">プライバシーポリシー</a></nav></header><h1>{html.escape(doc['title'])}</h1><small>更新日：{data['updated']}</small>{sections}{contact}<footer>運営：{html.escape(data['operator'])} · <a href="mailto:{data['email']}">{data['email']}</a></footer></main></body></html>'''
 target=root/'console/public'/f'{page}.html';target.parent.mkdir(exist_ok=True);target.write_text(content)
 print(target)
