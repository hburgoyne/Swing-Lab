"""Local two-view recorder and offline label review. No audio or cloud uploads."""
import argparse
import csv
import json
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from secrets import token_urlsafe

import cv2 as cv
import numpy as np

VIEWS = ('face','line')
KINDS = ('shot','practice','other')


def open_camera(camera):
    backend = cv.CAP_AVFOUNDATION if sys.platform == 'darwin' else cv.CAP_ANY
    cap = cv.VideoCapture(camera, backend)
    try:
        if not cap.isOpened():
            raise RuntimeError('Camera unavailable. Check index and camera permission.')
        for prop, value in [(cv.CAP_PROP_FRAME_WIDTH, 1280), (cv.CAP_PROP_FRAME_HEIGHT, 720),
                            (cv.CAP_PROP_FPS, 120)]:
            cap.set(prop, value)
        return cap
    except Exception:
        cap.release()
        raise


def capture(camera, folder, name, stop, errors, start):
    # Keep an index of independently decodable JPEGs. No assumed constant fps.
    cap = None
    try:
        cap = open_camera(camera)
        with (folder/(name+'.mjpg')).open('xb') as out, (folder/(name+'.csv')).open('x') as f:
            writer = csv.writer(f)
            writer.writerow(['arrival_s','offset','bytes','motion'])
            prev = None
            n = 0
            while not stop.is_set():
                ok, frame = cap.read()
                t = time.monotonic()-start
                if not ok:
                    raise RuntimeError('Frame read failed')
                gray = cv.cvtColor(frame,cv.COLOR_BGR2GRAY) if frame.ndim==3 else frame
                if n==0:
                    print(name,gray.shape[::-1],'reported fps',cap.get(cv.CAP_PROP_FPS),flush=True)
                    first = t
                thumb = cv.resize(gray,(80,45),interpolation=cv.INTER_AREA)
                motion = 0 if prev is None else cv.mean(cv.absdiff(prev,thumb))[0]
                prev = thumb
                ok, jpg = cv.imencode('.jpg',gray,[cv.IMWRITE_JPEG_QUALITY,90])
                if not ok:
                    raise RuntimeError('JPEG encoding failed')
                offset = out.tell()
                out.write(jpg)
                writer.writerow([t,offset,len(jpg),round(motion,5)])
                n += 1
                if n%120==0:
                    out.flush()
                    f.flush()
                    print(name,round((n-1)/max(t-first,1e-6),1),'delivered fps',flush=True)
    except Exception as exc:
        errors.append(f'{name}: {exc}')
        stop.set()
    finally:
        if cap is not None:
            cap.release()


def record(folder, cameras, seconds):
    if cameras[0]==cameras[1] or min(cameras)<0 or not 0<seconds<=600:
        raise ValueError('Use two distinct nonnegative camera indices and 0–600 seconds')
    folder.mkdir(exist_ok=False,parents=True)
    stop,errors,start = threading.Event(),[],time.monotonic()
    jobs = [threading.Thread(target=capture,args=(i,folder,v,stop,errors,start))
            for i,v in zip(cameras,VIEWS)]
    for job in jobs:
        job.start()
    try:
        stop.wait(seconds)
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        for job in jobs:
            job.join()
    if errors:
        raise RuntimeError('; '.join(errors))


def index(folder,view):
    with (folder/(view+'.csv')).open() as f:
        rows = [(float(r['arrival_s']),int(r['offset']),int(r['bytes'])) for r in csv.DictReader(f)]
    if len(rows)<2 or np.any(np.diff([r[0] for r in rows])<=0):
        raise ValueError('Missing or nonmonotone frames for '+view)
    return rows


def save(path, labels, lo, hi):
    if not isinstance(labels,list):
        raise ValueError()
    last = lo
    for a,b,kind in labels:
        if kind not in KINDS or not last<=a<b<=hi:
            raise ValueError()
        last=b
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(labels,indent=2,allow_nan=False))
    tmp.replace(path)


def review(folder):
    rows = {v:index(folder,v) for v in VIEWS}
    times = {v:[r[0] for r in rows[v]] for v in VIEWS}
    lo,hi=max(x[0] for x in times.values()),min(x[-1] for x in times.values())
    if lo>=hi:
        raise ValueError('No overlap')
    path = folder/'labels.json'
    candidate_file = folder/"suggestions.json"
    suggestions = json.loads(candidate_file.read_text()) if candidate_file.exists() else []
    prefix = '/'+token_urlsafe(24)+'/'
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):
            pass

        def reply(self,data,mime):
            self.send_response(200)
            self.send_header('Content-Type',mime)
            self.send_header('Content-Length',str(len(data)))
            self.send_header('Cache-Control','no-store')
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.path==prefix:
                return self.reply(Path(__file__).with_name('review.html').read_bytes(),'text/html')
            if self.path==prefix+'meta':
                labels = json.loads(path.read_text()) if path.exists() else []
                return self.reply(json.dumps(dict(**times,lo=lo,hi=hi,labels=labels,suggestions=suggestions)).encode(),'application/json')
            if self.path.startswith(prefix):
                parts=self.path[len(prefix):].split('/')
                if len(parts)==2 and parts[0] in VIEWS and parts[1].isdigit() and len(parts[1])<10:
                    view,i=parts[0],int(parts[1])
                    if i<len(rows[view]):
                        _,offset,length=rows[view][i]
                        with (folder/(view+'.mjpg')).open('rb') as f:
                            f.seek(offset)
                            return self.reply(f.read(length),'image/jpeg')
            self.send_error(404)

        def do_POST(self):
            if self.path!=prefix+'labels' or self.headers.get('Content-Type')!='application/json':
                return self.send_error(403)
            try:
                n=int(self.headers.get('Content-Length',0))
                if not 0<n<=100000:
                    raise ValueError()
                save(path,json.loads(self.rfile.read(n)),lo,hi)
            except (TypeError,ValueError):
                return self.send_error(400)
            self.reply(b'ok','text/plain')
    with ThreadingHTTPServer(('127.0.0.1',0),Handler) as server:
        url='http://127.0.0.1:'+str(server.server_port)+prefix
        print(url,flush=True)
        webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('action',choices=['record','review'])
    parser.add_argument('session')
    parser.add_argument('--cameras',nargs=2,type=int,metavar=('FACE','LINE'))
    parser.add_argument('--seconds',type=float,default=30)
    args=parser.parse_args()
    if Path(args.session).name!=args.session or args.session in ('','.','..'):
        parser.error('Use a simple session name')
    folder=Path('sessions')/args.session
    if args.action=='record':
        if not args.cameras:
            parser.error('Specify --cameras FACE LINE')
        record(folder,args.cameras,args.seconds)
    else:
        review(folder)
