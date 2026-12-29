import importlib.util
import unittest

from aiohttp.test_utils import AioHTTPTestCase

from executor import ActionExecutor, eligible, initial, synthetic
from panel import create_app
from sim_model import Skeleton, MujocoSkeleton


def command(i, key, **kw):
    return dict(id=i, key=key, side='left', step=5, **kw)


def clip():
    rows = synthetic()
    rows.update(landmarks={'start': 100}, collision=[False]*122, limit=[False]*122)
    checks = {name:{k:dict(frames=0) for k in ('state','action')}
              for name in ('device','retarget','library')}
    return dict(side='left',id='l02_ep22',checks=checks,rows=rows)


class ExecutorTests(unittest.TestCase):
    def test_step_and_stop(self):
        sim = ActionExecutor(model=Skeleton())
        sim.apply(command(1,'roll+'))
        state = sim.apply(command(2,'p'))
        self.assertEqual(state['left']['rpy'],[5,0,0])
        self.assertEqual(state['right']['rpy'],[0,0,0])
        self.assertEqual(sim.apply(command(3,'g'))['status'],'running')
        frame = sim.tick()
        self.assertNotEqual(frame['left']['points'],state['left']['points'])
        self.assertEqual(frame['right'],state['right'])
        self.assertEqual(sim.apply(command(4,'stop'))['left'],frame['left'])
        self.assertIsNone(sim.tick())
        self.assertEqual(sim.apply(command(5,'yaw-'))['status'],'rejected')
        self.assertFalse(sim.apply(command(6,'reset'))['locked'])

    def test_rotation_bound(self):
        sim = ActionExecutor()
        for i in range(1,11):
            result = sim.apply(command(i,'pitch-'))
        self.assertEqual(result['status'],'rejected')
        self.assertEqual(result['left']['rpy'],[0,-45,0])

    def test_admission(self):
        item = clip()
        self.assertTrue(eligible(item))
        item['checks']['device']['action']['frames'] = 1
        self.assertFalse(eligible(item))
        item = clip()
        item['rows']['collision'][10] = True
        self.assertFalse(eligible(item))
        item = clip()
        item['checks'] = None
        self.assertFalse(eligible(item))
        self.assertEqual(ActionExecutor([item]).apply(
            command(1,'p',template=item['id']))['status'],'rejected')

    def test_full_cycle(self):
        item = clip()
        item['rows']['q'][10][0] = .51
        sim = ActionExecutor([item])
        def send(key):
            return sim.apply(command(sim.seq+1,key,template=item['id']))
        send('p')
        self.assertEqual(send('r')['status'],'rejected')
        seen = []
        for key in ('g','r'):
            for progress in range(10,101,10):
                result = send(key)
                while result['status']=='running':
                    result = sim.tick()
                    seen.append(result['left']['q'])
                self.assertEqual(result['left']['percent'],progress)
            self.assertEqual(send(key)['status'],'rejected')
        self.assertEqual(seen,item['rows']['q'][1:])

    @unittest.skipUnless(importlib.util.find_spec('mujoco'),'optional backend')
    def test_fk_agreement(self):
        arms = initial()
        arms['right'].update(xyz=[10,-5,10],rpy=[10,5,-10])
        arms['left']['q'] = synthetic()['q'][60]
        Skeleton().forward(arms)
        expected = [arm['points'] for arm in arms.values()]
        MujocoSkeleton().forward(arms)
        import numpy as np
        np.testing.assert_allclose([arm['points'] for arm in arms.values()],expected,atol=1e-6)


class Stream(AioHTTPTestCase):
    async def get_application(self):
        return create_app()

    async def test_stream(self):
        headers = {'Host':'localhost:28960','Origin':'http://localhost:28960'}
        async with self.client.ws_connect('/control',headers=headers) as ws:
            self.assertFalse((await ws.receive_json())['hardware_enabled'])
            await ws.send_json(command(1,'p'))
            self.assertEqual((await ws.receive_json())['status'],'done')
            await ws.send_json(command(2,'g'))
            for _ in range(7):
                result = await ws.receive_json(timeout=2)
            self.assertEqual(result['status'],'done')
            self.assertEqual(result['left']['percent'],10)
            await ws.send_json(command(3,'g'))
            self.assertEqual((await ws.receive_json())['status'],'running')
            await ws.send_json(command(4,'stop'))
            for _ in range(7):
                msg = await ws.receive_json(timeout=2)
                if msg['id']==4:
                    break
            self.assertEqual(msg['status'],'stopped')
