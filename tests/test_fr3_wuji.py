import unittest
from importlib.util import find_spec

from executor import ActionExecutor, initial


@unittest.skipUnless(find_spec('mujoco'), 'requires MuJoCo')
class FullRig(unittest.TestCase):
    def setUp(self):
        from fr3_wuji import FR3Wuji
        self.rig = FR3Wuji()
        self.sim = ActionExecutor(model=self.rig)

    def send(self, key, side='left'):
        return self.sim.apply(dict(id=self.sim.seq+1,side=side,step=5,key=key))

    def test_independent_urdf_reference(self):
        import numpy as np
        self.assertEqual(self.rig.model.nq,54)
        state = self.sim.reply('ready')
        # Independent parent-to-child transform products, in mm.
        for side, y, tip in [('left',360,[364.021787,384.544488,421.199574]),
                             ('right',-360,[309.149637,-390.333519,421.201265])]:
            a = state[side]
            self.assertEqual(len(a['arm_q']),7)
            np.testing.assert_allclose(a['links'][-1],[333.698319,y,655.662244],atol=.001)
            np.testing.assert_allclose(a['points'][1][-1],tip,atol=.001)

    def test_jog_rotation_and_reset(self):
        import numpy as np
        from fr3_wuji import rot
        start = self.sim.reply('start')
        origin, rotation = self.rig.flange('left')
        for key in ('q','d','w','roll+','pitch-','yaw+'):
            result = self.send(key)
            self.assertEqual(result['status'],'done')
            self.assertEqual(result['right'],start['right'])
        xyz, end = self.rig.flange('left')
        np.testing.assert_allclose(xyz-origin,[.005]*3,atol=.00005)
        np.testing.assert_allclose(end,rot(np.deg2rad([5,-5,5]))@rotation,atol=.0005)
        self.assertEqual(self.send('reset')['left'],start['left'])

    def test_rollback(self):
        import numpy as np
        arm = initial()['right']
        arm['xyz'][0] = 5000
        saved = self.rig.data.qpos.copy()
        self.assertFalse(self.rig.move('right',arm))
        np.testing.assert_array_equal(self.rig.data.qpos,saved)
        self.assertFalse(self.rig.valid('left',[5]*20))

    def test_hand_moves_without_flange_motion(self):
        start = self.send('p','right')
        self.send('g','right')
        step = self.sim.tick()
        self.assertEqual(start['right']['links'],step['right']['links'])
        self.assertNotEqual(start['right']['points'],step['right']['points'])
        self.send('stop')
        self.assertIsNone(self.sim.tick())
