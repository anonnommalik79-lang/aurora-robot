"""Static file server for the repository that also accepts rendered frames.

    python tools/video/frame_server.py --port 8770 --out media/raw/frames

GET  /...                       files from the repository root
POST /frame/<shot>/<index>      JPEG/PNG body saved as <out>/<shot>/frame_<index>.jpg
POST /done/<shot>               marks a shot as finished (<out>/<shot>/DONE)
"""
import argparse
import os
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer


class Handler(SimpleHTTPRequestHandler):
    out_dir = "frames"

    def log_message(self, *_):
        pass

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def do_POST(self):
        parts = self.path.strip("/").split("/")
        n = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(n)
        if len(parts) == 3 and parts[0] == "frame":
            shot, idx = parts[1], int(parts[2])
            d = os.path.join(self.out_dir, shot)
            os.makedirs(d, exist_ok=True)
            with open(os.path.join(d, f"frame_{idx:05d}.jpg"), "wb") as f:
                f.write(body)
        elif len(parts) == 2 and parts[0] == "done":
            d = os.path.join(self.out_dir, parts[1])
            os.makedirs(d, exist_ok=True)
            with open(os.path.join(d, "DONE"), "w") as f:
                f.write(body.decode(errors="replace"))
            print(f"shot {parts[1]} done: {body.decode(errors='replace')}", flush=True)
        else:
            self.send_response(404)
            self.end_headers()
            return
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8770)
    ap.add_argument("--root", default=os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
    ap.add_argument("--out", default="media/raw/frames")
    a = ap.parse_args()
    Handler.out_dir = os.path.abspath(os.path.join(a.root, a.out))
    srv = ThreadingHTTPServer(("127.0.0.1", a.port), partial(Handler, directory=a.root))
    print(f"serving {a.root} on http://127.0.0.1:{a.port}, frames -> {Handler.out_dir}", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
