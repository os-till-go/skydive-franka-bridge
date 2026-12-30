import tempfile
import unittest
from pathlib import Path

from aiohttp.test_utils import AioHTTPTestCase
from panel import Session, create_app


class Commands(unittest.TestCase):
    def test_isolation_and_stop(self):
        session = Session()
        def send(key, i):
            return session.apply(dict(id=i, side='right', key=key, step=10))
        for i in range(1, 12):
            send('a', i)
        self.assertEqual(session.arms['right']['xyz'], [-100,0,0])
        self.assertEqual(session.arms['left']['xyz'], [0,0,0])
        send('stop',12)
        self.assertTrue(send('g',13)['locked'])
        self.assertEqual(session.arms['right']['hand'],'张开')
        self.assertFalse(send('reset',14)['locked'])
        for key,i in [('g',14),('exec',15),('w',17)]:
            with self.assertRaises(ValueError):
                send(key,i)


class Bridge(AioHTTPTestCase):
    async def get_application(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.frame = Path(self.tmp.name)/'latest.jpg'
        self.left = Path(self.tmp.name)/'left.jpg'
        self.right = Path(self.tmp.name)/'right.jpg'
        return create_app(self.frame, self.left, self.right)

    async def test_control_and_frame(self):
        headers = {'Host':'localhost:28960'}
        self.assertEqual((await self.client.get('/control',headers=headers)).status,403)
        headers['Origin'] = 'http://localhost:28960'
        async with self.client.ws_connect('/control',headers=headers) as ws:
            self.assertEqual((await ws.receive_json())['id'],0)
            await ws.send_json(dict(id=1,side='left',key='w',step=5))
            self.assertEqual((await ws.receive_json())['left']['xyz'],[0,5,0])
        self.frame.write_bytes(b'\xff\xd8test\xff\xd9')
        res = await self.client.get('/frame',headers=headers)
        self.assertEqual(await res.read(),self.frame.read_bytes())

    async def test_visual_practice_entry(self):
        headers = {'Host':'localhost:28960'}
        page = await self.client.get('/', headers=headers)
        self.assertIn('href="/practice#visual"', await page.text())
        practice = await self.client.get('/practice', headers=headers)
        self.assertEqual(practice.status, 200)
        self.assertEqual(practice.content_type, 'text/html')
        source = Path(__file__).resolve().parents[1] / 'releases' / 'FR3-Keyboard.html'
        self.assertEqual(await practice.read(), source.read_bytes())

    async def test_wrist_routes(self):
        headers = {'Host':'localhost:28960'}
        for side in ('left', 'right'):
            getattr(self, side).write_bytes(b'\xff\xd8' + side.encode() + b'\xff\xd9')
        for side in ('left', 'right'):
            res = await self.client.get('/frame/'+side, headers=headers)
            self.assertEqual(await res.read(), getattr(self, side).read_bytes())
        self.left.unlink()
        for side, status in [('left',503), ('right',200), ('other',404)]:
            res = await self.client.get('/frame/'+side, headers=headers)
            self.assertEqual(res.status, status)
