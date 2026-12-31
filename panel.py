"""Loopback panel for dual-arm simulation, recordings and an optional right-arm site backend."""
import argparse
import os
import time
from pathlib import Path

from aiohttp import web, WSMsgType

from site_web import attach_site
from archive import attach_archive
from wuji_feedback import MAX_AGE_S, load_feedback

MOVES = {'a': (0,-1), 'd': (0,1), 'w': (1,1), 's': (1,-1),
         'q': (2,1), 'e': (2,-1)}
HANDS = {'o':'张开', 'p':'预抓', 'g':'握持', 'r':'释放'}
HOSTS = {'localhost:28960','127.0.0.1:28960'}


def initial():
    return {name: dict(xyz=[0,0,0], hand='张开') for name in ('left','right')}


class Session:
    def __init__(self):
        self.arms = initial()
        self.locked = False
        self.seq = 0

    def reply(self, message):
        return dict(id=self.seq, locked=self.locked, message=message, **self.arms)

    def apply(self, data):
        if type(data) is not dict or set(data) != {'id','side','step','key'}:
            raise ValueError
        i, side, step, key = (data[k] for k in ('id','side','step','key'))
        if (type(i) is not int or i != self.seq + 1 or type(step) is not int
                or step not in (1,5,10) or side not in ('left','right')
                or type(key) is not str or key not in (*MOVES,*HANDS,'stop','reset')):
            raise ValueError
        self.seq = i
        if key == 'stop':
            self.locked = True
            return self.reply('已冻结两臂模拟状态，重置后可继续')
        if key == 'reset':
            self.arms = initial()
            self.locked = False
            return self.reply('两臂模拟状态已重置')
        if self.locked:
            return self.reply('已停止')
        arm = self.arms[side]
        if key in MOVES:
            axis, sign = MOVES[key]
            value = arm['xyz'][axis] + sign*step
            if abs(value) > 100:
                return self.reply('已达模拟边界 ±100 mm')
            arm['xyz'][axis] = value
        else:
            arm['hand'] = HANDS[key]
        return self.reply(('左' if side=='left' else '右') + '侧模拟已更新 · '+key.upper())


@web.middleware
async def local(request, handler):
    if request.host not in HOSTS:
        raise web.HTTPForbidden()
    if request.path == '/control' and request.headers.get('Origin') != 'http://' + request.host:
        raise web.HTTPForbidden()
    return await handler(request)


async def control(request):
    ws = web.WebSocketResponse(heartbeat=5, max_msg_size=512)
    await ws.prepare(request)
    session = Session()
    await ws.send_json(session.reply('模拟就绪，选择左臂或右臂'))
    async for msg in ws:
        try:
            if msg.type != WSMsgType.TEXT:
                raise ValueError
            await ws.send_json(session.apply(msg.json()))
        except ValueError:
            await ws.close(code=1008, message=b'Invalid command')
            break
    return ws


def create_app(frame=None, left_frame=None, right_frame=None, templates=None, wuji_feedback=None, site=None, site_token=''):
    frames = {'/frame': frame, '/frame/left': left_frame, '/frame/right': right_frame}
    page = Path(__file__).with_name('panel.html').read_bytes()
    headers = {'Cache-Control':'no-store','X-Frame-Options':'DENY',
               'X-Content-Type-Options':'nosniff'}

    async def index(request):
        return web.Response(body=page,content_type='text/html',headers=headers)

    async def practice(request):
        path = Path(__file__).resolve().parent / "releases" / "FR3-Keyboard.html"
        return web.FileResponse(path, headers=headers)

    async def hand_monitor(request):
        return web.FileResponse(Path(__file__).with_name('hand-feedback.html'), headers=headers)

    async def hand_state(request):
        if wuji_feedback is None:
            return web.json_response({'detail':'未配置 Wuji 反馈源'}, status=503, headers=headers)
        try:
            frame = load_feedback(wuji_feedback)
        except FileNotFoundError:
            detail = '等待采集进程写入首帧'
        except (ValueError, TypeError, KeyError, OverflowError, OSError) as exc:
            detail = '反馈不可用 · ' + str(exc)
        else:
            return web.json_response(dict(frame, max_age_s=MAX_AGE_S), headers=headers)
        return web.json_response({'detail':detail}, status=503, headers=headers)

    async def image(request):
        frame = frames.get(request.path)
        if frame is None:
            raise web.HTTPNotFound()
        try:
            info = frame.stat()
            if not 0 <= time.time()-info.st_mtime <= 1 or info.st_size > 4000000:
                raise web.HTTPGone()
            raw = frame.read_bytes()
        except OSError:
            raise web.HTTPServiceUnavailable()
        if not raw.startswith(b'\xff\xd8') or not raw.endswith(b'\xff\xd9'):
            raise web.HTTPServiceUnavailable()
        return web.Response(body=raw,content_type='image/jpeg',headers=headers)

    app = web.Application(middlewares=[local])
    app.add_routes([web.get('/',index),web.get('/practice',practice),web.get('/control',control),*(web.get(path,image) for path in frames)])
    app.add_routes([web.get('/wuji', hand_monitor), web.get('/wuji/state', hand_state)])
    attach_site(app, site, site_token)
    attach_archive(app, templates)
    return app


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--frame',type=Path,help='latest JPEG atomically replaced by camera process')
    parser.add_argument('--left-frame',type=Path,help='left wrist JPEG')
    parser.add_argument('--right-frame',type=Path,help='right wrist JPEG')
    parser.add_argument('--templates', type=Path, default=os.environ.get('WUJI_TEMPLATES'),
                        help='Optional directory containing the offline recording manifest')
    parser.add_argument('--wuji-feedback', type=Path, help='Local Wuji sampler JSON snapshot')
    parser.add_argument('--site-mode', choices=('sim','observe','motion'), help='Right-arm site console')
    parser.add_argument('--bottle-root', type=Path, help='Local wuji-bottle-agent checkout')
    args = parser.parse_args()
    if bool(args.site_mode) != bool(args.bottle_root):
        parser.error('--site-mode and --bottle-root must be supplied together')
    import socket
    import secrets
    from site_adapter import SiteAdapter

    site = SiteAdapter(args.bottle_root, args.site_mode) if args.site_mode else None
    token = secrets.token_urlsafe(24) if args.site_mode in ('observe','motion') else ''
    # Reserve the loopback port before startup can open any physical device.
    with socket.create_server(('127.0.0.1',28960)) as listener:
        if token:
            print('现场控制台口令（仅本次启动）', token, flush=True)
        app = create_app(args.frame, args.left_frame, args.right_frame, args.templates,
                         args.wuji_feedback, site, token)
        web.run_app(app, sock=listener)
