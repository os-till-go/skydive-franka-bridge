import asyncio
import json
import os
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from aiohttp import WSServerHandshakeError
from aiohttp.test_utils import AioHTTPTestCase
from panel import create_app
from site_adapter import Refused, SiteAdapter


SITE = os.environ.get('BOTTLE_ROOT')
HEADERS = {'Host':'localhost:28960','Origin':'http://localhost:28960'}


@unittest.skipUnless(SITE, 'Requires the local bottle checkout for its simulated driver')
class Adapter(unittest.TestCase):
    def setUp(self):
        self.adapter = SiteAdapter(Path(SITE), 'sim')
        self.addCleanup(self.adapter.close)
        self.adapter.open()

    def test_arm_and_single_use_ticket(self):
        a = self.adapter
        before = a.state()['xyz']
        plan = a.preview('z+', 1)
        self.assertAlmostEqual(plan['preview']['target_xyz'][2]-before[2], .001)
        self.assertEqual(a.state()['xyz'], before)
        self.assertEqual(set(plan['images']), {'top','wrist'})
        done = a.execute(plan['ticket'])
        self.assertTrue(done['completed'])
        self.assertLess(abs(done['state']['xyz'][2]-before[2]-.001),.0005)
        with self.assertRaises(Refused):
            a.execute(plan['ticket'])
        self.assertIn('ticket', a.preview('yaw+', 1))

    def test_hand_and_invalidated_plans(self):
        a = self.adapter
        for op in ('close','open'):
            plan = a.preview(op,None)
            self.assertEqual(plan['preview']['kind'],'hand')
            self.assertTrue(a.execute(plan['ticket'])['completed'])
        p = a.preview('z+', 1)
        a.observe()
        with self.assertRaises(Refused):
            a.execute(p['ticket'])
        with self.assertRaises(Refused):
            a.preview('z+', 100)
        p = a.preview('open',None)
        a.trial.rig.driver.q[1] += .003
        with self.assertRaisesRegex(Refused,'起点'):
            a.execute(p['ticket'])

    def test_expiry_and_readonly(self):
        a = self.adapter
        p = a.preview('z+',1)
        token, _, op, site_id, start = a.pending
        a.pending = token,time.monotonic()-16,op,site_id,start
        with self.assertRaisesRegex(Refused,'15'):
            a.execute(p['ticket'])
        a.mode = 'observe'  # Still the simulated driver.
        self.assertNotIn('ticket',a.preview('z+',1))
        with self.assertRaises(Refused):
            a.execute(token)

    def test_motion_startup_requires_preflight_and_local_confirmation(self):
        from top_camera import NATIVE_SIZE
        from wuji_rig import Rig, open_rig

        # Only the simulated rig may be opened in this test. Keep the shared
        # lock, upstream audit and synthetic preflight report in a scratch tree.
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ('config', 'vendor'):
                (root / name).symlink_to(Path(SITE).resolve() / name)
            (root / 'local').mkdir()
            site = SiteAdapter(root, 'motion')
            self.addCleanup(site.close)
            spec = Rig(root / 'config/franka_wuji.rig.json')
            state = dict(self.adapter.state(), motion_enabled=False)

            def preflight(args):
                cams = {name: dict(width=c['width'], height=c['height'], fault=False, known_pose=True)
                        for name, c in spec.cameras.items()}
                cams['top']['native'] = dict(width=NATIVE_SIZE[0], height=NATIVE_SIZE[1],
                                             valid_depth_fraction=1, timestamp_span_ms=0)
                report = dict(state=state, cameras=cams, hardware_commands=0,
                              robot_ip=spec.data['robot_ip'], hand_serial=spec.data['hand_serial'],
                              calibration_id=spec.cameras['top']['calibration_id'])
                args.out.mkdir()
                (args.out / '00-preflight.json').write_text(json.dumps(report))
                return 0

            def simulated_open(config, allow_motion, *, sim):
                self.assertTrue(allow_motion)
                self.assertFalse(sim)
                return open_rig(config, False, sim=True)

            with (patch('sys.stdin.isatty', return_value=False) as tty,
                  patch('bottle_infra.require_infra'), patch('agent.check_real', side_effect=preflight) as check,
                  patch('tools.bottle_confirm.confirm_enter', return_value=False) as confirm,
                  patch('tools.grasp_open.hold_open') as hold,
                  patch('wuji_rig.open_rig', side_effect=simulated_open) as driver):
                with self.assertRaisesRegex(RuntimeError, '终端'):
                    site.open()
                check.assert_not_called()
                tty.return_value = True
                with self.assertRaisesRegex(RuntimeError, '未启用'):
                    site.open()
                site.close()
                driver.assert_not_called()
                hold.assert_not_called()
                site = SiteAdapter(root, 'motion')
                self.addCleanup(site.close)
                confirm.return_value = True
                site.open()
                self.assertEqual(check.call_count, 2)
                driver.assert_called_once()
                hold.assert_called_once()
                site.close()


class BlockingAdapter:
    mode = 'motion'

    def __init__(self):
        self.cancel = threading.Event()
        self.started = threading.Event()
        self.threads = []
        self.executions = 0

    def open(self):
        self.threads.append(threading.get_ident())

    close = open
    begin_session = open

    def observe(self):
        self.open()
        return {'mode':'test'}

    def preview(self, op, step):
        self.open()
        return {'ticket':'single'}

    def execute(self, token):
        self.open()
        self.executions += 1
        self.started.set()
        if not self.cancel.wait(9):
            raise AssertionError("Cancel not delivered during execution")
        raise RuntimeError('motion interrupted')


class SiteBridge(AioHTTPTestCase):
    async def get_application(self):
        self.backend = BlockingAdapter()
        return create_app(site=self.backend, site_token='test')

    async def connect(self, token='test'):
        ws = await self.client.ws_connect('/right/session',headers=HEADERS)
        await ws.send_json({'token':token})
        return ws

    async def test_auth_lease_stop_inflight(self):
        with self.assertRaises(WSServerHandshakeError) as denied:
            await self.client.ws_connect('/right/session',headers={'Host':'localhost:28960'})
        self.assertEqual(denied.exception.status,403)
        wrong = await self.connect('bad')
        await wrong.receive()
        self.assertEqual(wrong.close_code,1008)
        ws = await self.connect()
        self.assertTrue((await ws.receive_json())['connected'])
        other = await self.connect()
        await other.receive()
        self.assertEqual(other.close_code,1008)
        await ws.send_json(dict(id=1,cmd='execute',ticket='single'))
        self.assertTrue(await asyncio.to_thread(self.backend.started.wait,1))
        await ws.send_json(dict(id=2,cmd='execute',ticket='single'))
        self.assertFalse((await ws.receive_json())['ok'])
        await ws.send_json(dict(id=3,cmd='stop'))
        replies = [await ws.receive_json(),await ws.receive_json()]
        self.assertTrue(all(r['locked'] for r in replies))
        self.assertEqual(self.backend.executions,1)
        self.assertEqual(len(set(self.backend.threads)),1)
        await ws.close()

    async def test_disconnect_latches_and_rejects_replay(self):
        ws = await self.connect()
        await ws.receive_json()
        await ws.send_json(dict(id=1,cmd='observe'))
        self.assertTrue((await ws.receive_json())['ok'])
        await ws.send_json(dict(id=1,cmd='execute',ticket='single'))
        await ws.receive()
        self.assertTrue(self.backend.cancel.is_set())
        self.assertEqual(self.backend.executions,0)
        again = await self.connect()
        self.assertTrue((await again.receive_json())['locked'])
        await again.send_json(dict(id=1,cmd='execute',ticket='single'))
        self.assertFalse((await again.receive_json())['ok'])
        await again.close()

    async def test_disconnect_during_execution(self):
        ws = await self.connect()
        await ws.receive_json()
        await ws.send_json(dict(id=1, cmd='execute', ticket='single'))
        self.assertTrue(await asyncio.to_thread(self.backend.started.wait, 1))
        await ws.close()
        self.assertTrue(await asyncio.to_thread(self.backend.cancel.wait, 1))

    async def test_heartbeat_timeout_during_execution(self):
        ws = await self.connect()
        await ws.receive_json()
        await ws.send_json(dict(id=1, cmd='execute', ticket='single'))
        self.assertTrue(await asyncio.to_thread(self.backend.started.wait, 1))
        self.assertTrue(await asyncio.to_thread(self.backend.cancel.wait, 7))
        await ws.close()
