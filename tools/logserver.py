"""Dev server: serves site/ and logs every request (with body) to requests.log."""
import http.server, os, sys
ROOT=os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','site')
LOG=os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','requests.log')
class H(http.server.SimpleHTTPRequestHandler):
    def __init__(s,*a,**k): super().__init__(*a,directory=ROOT,**k)
    def log_message(s,fmt,*a):
        open(LOG,'a').write(f'{s.command} {s.path} -> {a[1] if len(a)>1 else ""}\n')
    def do_POST(s):
        n=int(s.headers.get('Content-Length',0)); body=s.rfile.read(n)
        open(LOG,'a').write(f'POST {s.path} ct={s.headers.get("Content-Type")} body={body[:2000]!r}\n')
        s.send_response(404); s.end_headers()
    def end_headers(s):
        s.send_header('Cache-Control','no-store'); super().end_headers()
http.server.ThreadingHTTPServer(('127.0.0.1',int(sys.argv[1]) if len(sys.argv)>1 else 8790),H).serve_forever()
