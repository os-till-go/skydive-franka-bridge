"""Loopback GUI for discrete dual-arm simulation. No hardware driver."""
import argparse
import asyncio
import os
import time
from pathlib import Path

from aiohttp import web, WSMsgType

from archive import attach_archive

from executor import ActionExecutor
from sim_model import Skeleton, MujocoSkeleton

Session = ActionExecutor
HOSTS = {'localhost:28960','127.0.0.1:28960'}
CONFIG = web.AppKey('simulation', tuple)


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
    items, factory = request.app[CONFIG]
    session = Session(items, factory())
    await ws.send_json(session.reply('选择手侧，点击预抓开始模拟'))
    # A single coroutine owns the session and socket. Stop preempts the next frame.
    try:
        while not ws.closed:
            try:
                msg = await ws.receive(timeout=1/30 if session.queue else None)
            except asyncio.TimeoutError:
                if not session.queue:
                    break
                await ws.send_json(session.tick())
                continue
            if msg.type != WSMsgType.TEXT:
                break
            try:
                reply = session.apply(msg.json())
            except ValueError:
                await ws.close(code=1008, message=b'Invalid command')
                break
            await ws.send_json(reply)
    finally:
        session.stop()
    return ws


def create_app(frame=None, left_frame=None, right_frame=None, templates=None, model=Skeleton):
    frames = {'/frame': frame, '/frame/left': left_frame, '/frame/right': right_frame}
    page = Path(__file__).with_name('panel.html').read_bytes()
    headers = {'Cache-Control':'no-store','X-Frame-Options':'DENY',
               'X-Content-Type-Options':'nosniff'}

    async def index(request):
        return web.Response(body=page,content_type='text/html',headers=headers)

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
    app.add_routes([web.get('/',index),web.get('/control',control),*(web.get(path,image) for path in frames)])
    items = attach_archive(app, templates)
    if items:
        accepted = Session(items, model()).clips
        for item in items:
            item['sim_enabled'] = (item['side'],item['id']) in accepted
    app[CONFIG] = (items, model)
    return app


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--frame',type=Path,help='latest JPEG atomically replaced by camera process')
    parser.add_argument('--left-frame',type=Path,help='left wrist JPEG')
    parser.add_argument('--right-frame',type=Path,help='right wrist JPEG')
    parser.add_argument('--templates', type=Path, default=os.environ.get('WUJI_TEMPLATES'),
                        help='Optional directory containing the offline recording manifest')
    parser.add_argument('--model',choices=('skeleton','mujoco','fr3-wuji'),default='fr3-wuji')
    parser.add_argument('--rig-dir',type=Path,help='FR3/Wuji URDF directory including rig.json')
    args = parser.parse_args()
    if args.model == 'fr3-wuji':
        from functools import partial
        from fr3_wuji import FR3Wuji, ROOT
        model = partial(FR3Wuji, args.rig_dir or ROOT)
    else:
        if args.rig_dir:
            parser.error('--rig-dir requires --model fr3-wuji')
        model = MujocoSkeleton if args.model=='mujoco' else Skeleton
    Session(model=model())  # validate the rig and synthetic poses before listening
    web.run_app(create_app(args.frame, args.left_frame, args.right_frame, args.templates, model),
                host='127.0.0.1',port=28960)
