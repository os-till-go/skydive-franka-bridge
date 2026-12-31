"""Right FR3 / Wuji adapter. Only the owner thread accesses devices and cameras."""
import base64
import io
import json
import math
import secrets
import sys
import tempfile
import threading
import time
from contextlib import ExitStack
from pathlib import Path
from types import SimpleNamespace

from wuji_feedback import exclusive


class Refused(ValueError):
    """No action was issued for this request."""


class SiteAdapter:
    def __init__(self, root, mode):
        if mode not in ('sim', 'observe', 'motion'):
            raise ValueError("Unknown site mode")
        self.root = Path(root).resolve()
        self.mode = mode
        self.cancel = threading.Event()
        self.pending = None
        self.stack = ExitStack()

    def open(self):
        root = self.root
        if self.mode == 'motion' and not sys.stdin.isatty():
            raise RuntimeError("现场运动模式需在主机终端启动")
        config = root / 'config/franka_wuji.rig.json'
        if not config.is_file():
            raise ValueError(f"Missing bottle rig: {config}")
        sys.path.insert(0, str(root))
        self.stack.callback(sys.path.remove, str(root))
        if self.mode == 'sim':
            vendor = str(root / 'vendor/HexaShell')
            sys.path.insert(1, vendor)
            self.stack.callback(sys.path.remove, vendor)
        else:
            from agent import prepare
            export = Path(self.stack.enter_context(tempfile.TemporaryDirectory(prefix='skydive-source-')))
            prepare(root/'vendor/HexaShell', export)
            self.stack.callback(sys.path.remove, str(export))
        from wuji_rig import open_rig, Rig, MOVED_RAD
        from real_backend import RealTrial

        self.arm_drift = MOVED_RAD
        spec = Rig(config)
        if spec.side != 'right':
            raise ValueError("The adapter requires the right-side rig")
        if self.mode == 'sim':
            folder = Path(self.stack.enter_context(tempfile.TemporaryDirectory(prefix='skydive-rig-')))
        else:
            from bottle_infra import require_infra
            require_infra()
            self.stack.enter_context(exclusive(root / 'local/arm-step.lock'))
            (root / 'runs').mkdir(exist_ok=True)
            folder = Path(tempfile.mkdtemp(prefix='skydive-', dir=root / 'runs'))
            print(f'现场回执与预检记录 {folder}', flush=True)
        args = SimpleNamespace(side='right', item='water', out=folder/'trial')
        if self.mode == 'motion':
            from agent import check_real
            from tools.bottle_preflight import validate
            from tools.bottle_confirm import confirm_enter

            check = SimpleNamespace(side='right', item='water', out=folder/'preflight',
                                    rig=config, source=root/'vendor/HexaShell')
            if check_real(check) != 0:
                raise RuntimeError("Real preflight failed")
            report = json.loads((check.out / '00-preflight.json').read_text())
            validate(report, spec, 'grasp', require_open=True)
            if self.cancel.is_set() or not confirm_enter('确认右手空载、现场有人可触及急停。即将使能并对齐右手张开位。'):
                raise RuntimeError("现场未启用运动")
        if self.mode != 'sim' and self.cancel.is_set():
            raise RuntimeError("现场启动已取消")
        rig = self.stack.enter_context(open_rig(config, self.mode == 'motion', sim=self.mode == 'sim'))
        rig.cancel = self.cancel
        self.trial = RealTrial(args, rig)
        if self.mode == 'motion':
            from tools.grasp_open import hold_open
            if self.cancel.is_set():
                raise RuntimeError("现场启动已取消")
            with (folder/'hold-open.jsonl').open('x') as trace:
                hold_open(rig.hand, rig.profile, rig.arm.hand_geometry.bias, trace, rig.initial_hand_target)
        self.trial.state(include_hand_joints=True)

    def begin_session(self):
        # Reconnecting to the simulator starts a new trial, including its call budget.
        if self.mode == 'sim' and self.trial.step:
            self.stack.close()
            self.open()
        if self.mode == 'sim':
            self.cancel.clear()
        self.pending = None

    def close(self):
        self.cancel.set()
        self.trial = None
        self.stack.close()

    def call(self, name, **kwargs):
        return self.trial.dispatch(name, (), kwargs)

    def observe(self):
        from PIL import Image
        self.pending = None
        self.trial.plan = None
        self.call('look', cam='all')
        images = {}
        for name, frame, _ in self.trial.frames:
            if name in ('top', 'wrist'):
                picture = Image.fromarray(frame)
                picture.thumbnail((640, 480))
                buffer = io.BytesIO()
                picture.save(buffer, format='JPEG', quality=80)
                images[name] = base64.b64encode(buffer.getvalue()).decode('ascii')
        if set(images) != {'top','wrist'}:
            raise Refused("需要顶视和右腕两路图像")
        return dict(state=self.state(), images=images, observed_at=time.time(),
                    calls_left=self.trial.limit-self.trial.step)

    def state(self):
        raw = self.trial.state(include_hand_joints=True)
        if raw['fault']:
            self.cancel.set()
            raise RuntimeError("右臂报告故障")
        arm, hand, xyz = raw['joints_rad'], raw['hand_joints_rad'], raw['xyz']
        if (len(arm) != 7 or len(hand) != 5 or any(len(row) != 4 for row in hand)
                or len(xyz) != 3 or not all(math.isfinite(x) for row in (arm, xyz, *hand) for x in row)
                or not all(math.isfinite(raw[k]) for k in ('pitch', 'yaw', 'roll'))):
            raise RuntimeError("右臂或手部反馈维度或数值异常")
        return {k: raw[k] for k in ('mode','motion_enabled','xyz','pitch','yaw','roll','joints_rad',
                                      'hand_joints_rad','hand_open','holding','fault')}

    def preview(self, op, step):
        self.pending = None
        self.trial.plan = None
        hand = op in ('open','close')
        translate = op in ('x+', 'x-', 'y+', 'y-', 'z+', 'z-')
        rotate = op in ('pitch+', 'pitch-', 'yaw+', 'yaw-', 'roll+', 'roll-')
        if hand:
            if step is not None:
                raise Refused("手部动作不接受步长")
        elif not (translate or rotate) or type(step) is not int or step not in ((1,5,10) if translate else (1,2,5)):
            raise Refused("请选择支持的单轴步长")
        result = self.observe()
        state = result['state']
        if hand:
            if op == 'close' and not state['hand_open']:
                raise Refused("右手未到配置的张开位")
            summary = dict(kind='hand', action=op, planned=True,
                           scope='手形与起点检查，指间接触由执行时反馈判断')
            site_id = None
        else:
            xyz, angles = list(state['xyz']), {}
            delta = step if op.endswith('+') else -step
            if translate:
                xyz['xyz'.index(op[0])] += delta / 1000
                low, high = self.trial.rig.workspace
                if any(not lo <= x <= hi for x, lo, hi in zip(xyz, low, high)):
                    raise Refused("请求的 TCP 位置超出工作空间")
            else:
                axis = op[:-1]
                angles[axis] = state[axis] + delta
            plan = self.call('preview', xyz=xyz, path='line', **angles)
            review = plan['review']
            summary = dict(kind='arm', action=op, step=step, **{k: plan[k] for k in
                           ('planned','reason','start_xyz','target_xyz','angles','min_table_clearance_m')},
                           unchecked=review['unchecked'], scene_clearance=review['scene_clearance'])
            # angles_of rounds the observed pose, especially near a vertical wrist.
            # Reject a preview whose actual rotation exceeds the requested increment.
            rotation = review.get('tcp_rotation_deg')
            if plan['planned'] and (rotation is None or not math.isfinite(rotation)
                                    or rotation > (step if rotate else 0) + .05):
                summary.update(planned=False, reason='预演转角超出所请求的步长')
                self.trial.plan = None
            site_id = plan['plan_id']
        remaining = self.trial.limit-self.trial.step
        result['calls_left'] = remaining
        if summary['planned'] and remaining < 2:
            summary.update(planned=False, reason='本轮剩余调用数不足以执行并回读')
            self.trial.plan = None
        result['preview'] = summary
        if summary['planned'] and self.mode != 'observe' and not self.cancel.is_set():
            token = secrets.token_urlsafe(18)
            self.pending = (token, time.monotonic(), op, site_id, state)
            result['ticket'] = token
        return result

    def execute(self, token):
        pending, self.pending = self.pending, None
        if self.mode == 'observe' or self.cancel.is_set() or pending is None or pending[0] != token:
            raise Refused("执行票据已失效，请重新预演")
        _, created, op, site_id, start = pending
        if time.monotonic()-created > 15:
            raise Refused("预演已超过 15 秒")
        now = self.state()
        arm_gap = max(abs(a-b) for a,b in zip(now['joints_rad'], start['joints_rad']))
        hand_gap = max(abs(a-b) for row,old in zip(now['hand_joints_rad'], start['hand_joints_rad'])
                       for a,b in zip(row,old))
        if arm_gap > self.arm_drift or hand_gap > self.trial.rig.profile.step_rad:
            raise Refused("臂或手的实测起点已改变")
        if self.cancel.is_set():
            raise Refused("会话已停止")
        if site_id is not None:
            received = self.call('goto', plan_id=site_id)
            ok = received['executed']
        else:
            received = self.call('hand', action=op)
            ok = received['ok']
        if not ok:
            raise RuntimeError(received.get('reason', '动作未获完成回执'))
        try:
            observed = self.observe()
        except Exception as exc:
            raise RuntimeError(f'后端已返回完成，但动作后观测失败：{exc}') from exc
        if self.cancel.is_set():
            raise RuntimeError('已请求停止，请在现场核实最终位置')
        if op == 'open' and not observed['state']['hand_open']:
            raise RuntimeError('已下发张开，回读未到张开位')
        return dict(action=op, completed=True, contacts=received.get('contacts'), **observed)
