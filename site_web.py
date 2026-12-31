"""Serve a single operator session. Slow site calls stay on one SDK-owning thread."""
import asyncio
import hmac
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from aiohttp import WSMsgType, web

from site_adapter import Refused


def attach_site(app, backend=None, token=''):
    owner = None
    if backend is not None:
        if backend.mode != 'sim' and not token:
            raise ValueError("现场会话需要主机口令")
        pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix='site-rig')

        async def lifetime(_app):
            loop = asyncio.get_running_loop()
            try:
                await loop.run_in_executor(pool, backend.open)
                yield
            finally:
                backend.cancel.set()
                try:
                    await loop.run_in_executor(pool, backend.close)
                finally:
                    pool.shutdown()
        async def shutdown(_app):
            backend.cancel.set()
            if owner is not None:
                await owner.close(code=1001, message=b'Server shutdown')

        app.on_shutdown.append(shutdown)
        app.cleanup_ctx.append(lifetime)

    async def page(request):
        return web.FileResponse(Path(__file__).with_name('right-console.html'),
                                headers={'Cache-Control':'no-store','X-Frame-Options':'DENY'})

    async def mode(request):
        return web.json_response({'mode':backend.mode if backend else 'off'},
                                 headers={'Cache-Control':'no-store'})

    async def socket(request):
        nonlocal owner
        if backend is None:
            raise web.HTTPServiceUnavailable(text='现场后端未启动')
        if request.headers.get('Origin') != 'http://' + request.host:
            raise web.HTTPForbidden()
        ws = web.WebSocketResponse(max_msg_size=2048)
        await ws.prepare(request)
        loop = asyncio.get_running_loop()
        job = None
        watchdog = None
        seq = 0

        def expire():
            # A stalled outgoing write can keep the receive loop from running.
            backend.cancel.set()
            if request.transport is not None:
                request.transport.close()

        async def dispatch(i, method, args):
            try:
                result = await asyncio.get_running_loop().run_in_executor(pool, method, *args)
                reply = dict(id=i, ok=True, result=result)
            except Refused as exc:
                reply = dict(id=i, ok=False, reason=str(exc))
            except Exception as exc:
                # A failed execution or device read can have partially completed.
                backend.cancel.set()
                reply = dict(id=i, ok=False, reason=str(exc))
            if not ws.closed:
                await ws.send_json(dict(reply, locked=backend.cancel.is_set()))

        try:
            msg = await ws.receive_json(timeout=5)
            if (not isinstance(msg,dict) or set(msg) != {'token'} or not isinstance(msg['token'],str)
                    or not hmac.compare_digest(msg['token'].encode(), token.encode())):
                await ws.close(code=1008, message=b'Authentication failed')
                return ws
            if owner is not None:
                await ws.close(code=1008, message=b'Operator already connected')
                return ws
            owner = ws
            await asyncio.get_running_loop().run_in_executor(pool, backend.begin_session)
            watchdog = loop.call_later(5, expire)
            await ws.send_json(dict(connected=True, mode=backend.mode, locked=backend.cancel.is_set()))
            while True:
                message = await ws.receive()
                if message.type != WSMsgType.TEXT:
                    break
                watchdog.cancel()
                watchdog = loop.call_later(5, expire)
                data = json.loads(message.data)
                if data == {'heartbeat':True}:
                    await ws.send_json({'alive':True})
                    continue
                if (not isinstance(data,dict) or type(data.get('id')) is not int or data['id'] != seq+1):
                    break
                seq += 1
                command = data.get('cmd')
                fields = set(data) - {'id','cmd'}
                if command == 'stop' and not fields:
                    backend.cancel.set()
                    await ws.send_json(dict(id=seq, ok=True, locked=True, result={'stop_requested':True}))
                    continue
                if job and not job.done():
                    await ws.send_json(dict(id=seq, ok=False, reason='上一请求仍在处理', locked=backend.cancel.is_set()))
                    continue
                if command == 'observe' and not fields:
                    method, args = backend.observe, ()
                elif command == 'preview' and fields == {'op','step'} and isinstance(data['op'],str):
                    method, args = backend.preview, (data['op'],data['step'])
                elif command == 'execute' and fields == {'ticket'} and isinstance(data['ticket'],str):
                    method, args = backend.execute, (data['ticket'],)
                else:
                    break
                if backend.cancel.is_set() and command != 'observe':
                    await ws.send_json(dict(id=seq, ok=False, reason='停止已锁定', locked=True))
                    continue
                job = asyncio.create_task(dispatch(seq, method, args))
        except (ValueError, TypeError, TimeoutError, asyncio.TimeoutError, ConnectionError):
            pass
        finally:
            if watchdog is not None:
                watchdog.cancel()
            if owner is ws:
                backend.cancel.set()
                try:
                    if job:
                        await asyncio.shield(job)
                except ConnectionError:
                    pass
                finally:
                    owner = None
            await ws.close()
        return ws

    app.add_routes([web.get('/right',page), web.get('/right/mode',mode), web.get('/right/session',socket)])
