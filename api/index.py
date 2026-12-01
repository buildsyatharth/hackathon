"""Vercel Python entrypoint for GrievanceIQ.

Note: Streamlit requires a persistent server with WebSocket support, which
Vercel's serverless functions do not provide. This entrypoint satisfies
Vercel's entrypoint requirement but Streamlit will not function correctly
on Vercel. For a working deployment, use Streamlit Cloud:
https://share.streamlit.io -> connect repo buildsyatharth/hackathon
-> main file path: app/streamlit_app.py
"""

from http.server import BaseHTTPRequestHandler


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-type", "text/html")
        self.end_headers()
        html = """
        <html>
        <head><title>GrievanceIQ</title></head>
        <body>
        <h1>GrievanceIQ</h1>
        <p>This app is designed for <strong>Streamlit Cloud</strong>, not Vercel.</p>
        <p>Please deploy on <a href="https://share.streamlit.io">share.streamlit.io</a>:</p>
        <ul>
          <li>Repository: buildsyatharth/hackathon</li>
          <li>Branch: main</li>
          <li>Main file path: app/streamlit_app.py</li>
        </ul>
        </body>
        </html>
        """
        self.wfile.write(html.encode("utf-8"))

    def do_POST(self):
        self.do_GET()