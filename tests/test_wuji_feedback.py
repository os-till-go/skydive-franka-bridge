import json
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from aiohttp.test_utils import AioHTTPTestCase

import panel
import wuji_feedback as feedback


class Array:
    def __init__(self, values):
        self.values = values

    def tolist(self):
        return [self.values[i:i+4] for i in range(0,len(self.values),4)]


def device():
    # Only these SDK reads exist on the fake. An enable, controller or write fails the test.
    ticks = iter([100,101,101])
    return SimpleNamespace(read_handedness=lambda:0, get_product_sn=lambda:'sample',
        read_joint_lower_limit=lambda:Array([-1.0]*20), read_joint_upper_limit=lambda:Array([1.0]*20),
        read_full_system_firmware_version=lambda:0x7e010201, read_system_time=lambda **kw:next(ticks),
        read_joint_error_code=lambda **kw:Array([0]*19+[5]),
        read_joint_actual_position=lambda **kw:Array([i/10 for i in range(20)]))


class Samples(unittest.TestCase):
    def test_ros_order(self):
        q = list(range(20))
        for side in ('left','right'):
            names = [f'/{side}_hand/{side}_{j}' for j in feedback.JOINTS]
            ordered = feedback.ordered_positions(side, ['fixed_tip']+names[::-1], [0]+q[::-1])
            self.assertEqual(ordered, q)
            for bad in ([], names[:-1], names[:-1]+names[:1], ['opposite']+names[1:],
                        ['/left_hand/right_finger1_joint1']+names[1:]):
                with self.assertRaises(ValueError):
                    feedback.ordered_positions(side, bad, q)
            with self.assertRaises(ValueError):
                feedback.ordered_positions(side, names, q[:-1]+[float('nan')])

    def test_sdk_identity_shape_clock(self):
        d = device()
        for side, product in [('left','sample'),('right','wrong')]:
            with self.assertRaisesRegex(ValueError, '手侧或产品号'):
                next(feedback.read_sdk(d,side,'usb',product,'test'))
        frames = feedback.read_sdk(d,'right','usb','sample','test')
        first = next(frames)
        self.assertEqual(first['position'][17], 1.7)
        self.assertEqual(first['errors'][19], 5)
        self.assertEqual(next(frames)['source_stamp'], '101')
        with self.assertRaisesRegex(ValueError, '时钟'):
            next(frames)
        d.read_joint_actual_position = lambda **kw:Array([0]*19)
        d.read_system_time = lambda **kw:200
        with self.assertRaisesRegex(ValueError, '5×4'):
            next(feedback.read_sdk(d,'right','usb','sample','test'))

    def test_sdk_lock_before_open(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root/'local').mkdir()
            sdk = SimpleNamespace(Hand=Mock(side_effect=AssertionError('USB was opened')))
            args = SimpleNamespace(bottle_root=root,side='right')
            with (patch.dict('sys.modules', wujihandpy=sdk),
                  patch.object(feedback, 'site_identity', return_value=('usb','sample')),
                  patch.object(feedback, 'version', return_value='test'),
                  feedback.exclusive(root/'local/arm-step.lock')):
                with self.assertRaisesRegex(RuntimeError, '持有锁'):
                    feedback.collect_sdk(args, lambda **fields: None)
            sdk.Hand.assert_not_called()

    def test_collector_does_not_overwrite_an_unrelated_file(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)/'state.json'
            path.write_text('original')
            with self.assertRaises(ValueError):
                feedback.collect(SimpleNamespace(output=path, side='right', source='ros'))
            self.assertEqual(path.read_text(),'original')


class Monitor(AioHTTPTestCase):
    async def get_application(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name)/'state.json'
        return panel.create_app(wuji_feedback=self.path)

    async def state(self):
        return await self.client.get('/wuji/state', headers={'Host':'localhost:28960'})

    async def test_fresh_stale_fault_and_routes(self):
        self.assertEqual((await self.state()).status,503)
        data = dict(format=feedback.FORMAT, side='right', source='sdk',
                    **next(feedback.read_sdk(device(),'right','usb','sample','test')))
        self.path.write_text(json.dumps(data))
        res = await self.state()
        self.assertEqual(res.status,200)
        frame = await res.json()
        self.assertEqual(frame['errors'][-1],5)
        self.assertIn('finger5_joint4',frame['outside'])
        self.assertEqual(len(frame['position']),20)
        for delta in [-5,5]:
            self.path.write_text(json.dumps(dict(data,sampled_at=time.time()+delta)))
            res = await self.state()
            self.assertEqual(res.status,503)
            self.assertNotIn('position',await res.json())
        self.path.write_text('{')
        self.assertEqual((await self.state()).status,503)
        headers = {'Host':'localhost:28960'}
        self.assertEqual((await self.client.post('/wuji/state',headers=headers)).status,405)
        self.assertEqual((await self.client.get('/wuji',headers=headers)).status,200)

    async def test_ros_without_device_metadata(self):
        self.path.write_text(json.dumps(dict(format=feedback.FORMAT,side='left',source='ros',
            position=[0]*20,sampled_at=time.time(),source_stamp='42',topic='/left_hand/joint_states')))
        frame = await (await self.state()).json()
        self.assertEqual(frame['topic'],'/left_hand/joint_states')
        self.assertNotIn('errors',frame)
        self.assertNotIn('identity',frame)
