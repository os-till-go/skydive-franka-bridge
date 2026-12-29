"""Session-local kinematic simulator. No SDK, controller or hardware transport."""
from collections import deque
from copy import deepcopy
import math

MOVES = {'a': (0,-1), 'd': (0,1), 'w': (1,1), 's': (1,-1),
         'q': (2,1), 'e': (2,-1)}
ROTATIONS = {axis + sign: (i, direction)
             for i, axis in enumerate(('roll','pitch','yaw'))
             for sign, direction in (('-',-1), ('+',1))}
SIDES = ('left','right')
CANDIDATES = {('left','l02_ep22'), ('right','r03_ep06')}


def synthetic():
    """Generated poses for exercising the UI without private recordings."""
    opened = [.3, .1, .1, .15] + [.1, 0, .1, .1] * 4
    closed = [1.1, .4, .6, .6] + [.9, 0, 1.1, .8] * 4
    def pose(t):
        return [a+(b-a)*t for a,b in zip(opened, closed)]
    def segment(start):
        return dict(index=[start+round(i*.6) for i in range(101)], offset=start,
                    progress=[i/60 for i in range(61)])
    return dict(q=[pose(i/60) for i in range(61)] + [pose(1-i/60) for i in range(61)],
                close=segment(0), release=segment(61))


def eligible(item):
    # Only accept reviewed clips with no flagged frames, even in simulation.
    if ((item['side'],item['id']) not in CANDIDATES or not item.get('checks')
            or item.get('review_reasons') or item.get('offline_checks') == 'review'):
        return False
    rows = item['rows']
    return (all(type(v) is int for v in rows['landmarks'].values())
            and all(type(rows[k]['offset']) is int for k in ('close','release'))
            and not any(rows['limit']) and not any(rows['collision'])
            and all(item['checks'][source][field]['frames'] == 0
                    for source in ('device','library','retarget') for field in ('state','action'))
            and all(len(q)==20 and all(type(x) in (float,int) and math.isfinite(x)
                                       for x in q) for q in rows['q']))


def initial():
    return {s:dict(xyz=[0,0,0], rpy=[0,0,0], hand='张开', q=synthetic()['q'][0],
                   template='', phase='idle', percent=0, frame=None, actual=None)
            for s in SIDES}


class ActionExecutor:
    """One writer, no command backlog. tick() advances at most one recorded row."""
    def __init__(self, items=(), model=None):
        self.clips = {(s,''):synthetic() for s in SIDES}
        self.clips.update({(x['side'],x['id']):x['rows'] for x in items if eligible(x)})
        self.model = model
        if hasattr(model,'valid'):
            for (side, key), rows in list(self.clips.items()):
                if not all(model.valid(side,q) for q in rows['q']):
                    if not key:
                        raise ValueError('Synthetic clip outside supplied model limits')
                    del self.clips[side,key]
        self.arms = initial()
        self.locked = False
        self.seq = 0
        self.queue = deque()

    def reply(self, message, status='done'):
        arms = deepcopy(self.arms)
        if self.model:
            self.model.forward(arms)
        return dict(id=self.seq, locked=self.locked, message=message, status=status,
                    hardware_enabled=False, model=type(self.model).__name__, **arms)

    def reject(self, reason):
        return self.reply(reason, 'rejected')

    def stop(self):
        self.queue.clear()
        self.locked = True

    def apply(self, data):
        fields = {'id','side','step','key'}
        if type(data) is not dict or set(data) not in (fields, fields | {'template'}):
            raise ValueError
        i, side, step, key = (data[k] for k in ('id','side','step','key'))
        template = data.get('template','')
        if (type(i) is not int or i != self.seq+1 or side not in SIDES
                or type(step) is not int or step not in (1,5,10)
                or type(key) is not str or key not in (*MOVES,*ROTATIONS,'o','p','g','r','stop','reset')
                or type(template) is not str or len(template)>80):
            raise ValueError
        self.seq = i
        if key == 'stop':
            self.stop()
            return self.reply('双臂已冻结，重置后继续','stopped')
        if self.queue:
            raise ValueError('No pipelining during playback')
        if key == 'reset':
            if hasattr(self.model,'reset'):
                self.model.reset()
            self.arms = initial()
            self.locked = False
            return self.reply('已重置，当前为合成手型')
        if self.locked:
            return self.reject('模拟已停止')
        arm = self.arms[side]
        if key in MOVES or key in ROTATIONS:
            field, limits, bound = ('xyz',MOVES,100) if key in MOVES else ('rpy',ROTATIONS,45)
            axis, sign = limits[key]
            target = arm[field][axis]+step*sign
            if abs(target)>bound:
                return self.reject('超出模拟范围')
            proposed = deepcopy(arm)
            proposed[field][axis] = target
            if hasattr(self.model,'move') and not self.model.move(side,proposed):
                return self.reject('FR3 逆解未收敛或超出关节范围，保留上个姿态')
            arm[field][axis] = target
            return self.reply(('左' if side=='left' else '右')+'臂模拟位置已更新')
        rows = self.clips.get((side, template))
        if rows is None:
            return self.reject('该记录仅支持回看，未通过模拟准入检查')
        if key == 'o':
            if template or arm['template']:
                return self.reject('实录未验证独立张开姿态，请使用释放或重置')
            arm.update(q=rows['q'][0], hand='张开', phase='idle', percent=0, frame=None, actual=None)
            return self.reply('已恢复合成张开姿态')
        if key == 'p':
            if arm['phase'] != 'idle' and not (arm['phase']=='release' and arm['percent']==100):
                return self.reject('请先完成释放或重置，再加载预抓')
            start = rows['close']['offset']
            arm.update(template=template, phase='close', percent=0, frame=start,
                       q=rows['q'][start], hand='预抓', actual=0)
            return self.reply('已载入模拟起始姿态 · '+(template or '合成'))
        if arm['phase']=='idle' or arm['template'] != template:
            return self.reject('请先加载对应预抓姿态')
        phase = 'close' if key=='g' else 'release'
        if phase != arm['phase']:
            if phase!='release' or arm['percent']!=100:
                return self.reject('按示教顺序完成闭合再释放；需要中断请停止或重置')
            percent = 0
        else:
            percent = arm['percent']
        if percent==100:
            return self.reject('本阶段已结束')
        percent += 10
        end = rows[phase]['index'][percent]
        # Include the hold interval before release. Never reverse a close recording.
        for j in range(arm['frame']+1, end+1):
            self.queue.append((side, phase, j, percent))
        if not self.queue:
            arm.update(percent=percent, phase=phase, hand='闭合' if phase=='close' else '释放')
            return self.reply('最近采样帧未变化')
        return self.reply('正在执行模拟轨迹','running')

    def tick(self):
        if self.locked or not self.queue:
            return None
        side, phase, j, target = self.queue.popleft()
        arm = self.arms[side]
        rows = self.clips[side,arm['template']]
        seg = rows[phase]
        holding = j < seg['offset']
        actual = None if holding else round(seg['progress'][j-seg['offset']]*100,1)
        arm.update(q=rows['q'][j], frame=j, actual=actual,
                   hand='保持' if holding else ('闭合' if phase=='close' else '释放'))
        if self.queue:
            return self.reply('保持段过渡' if holding else '正在执行模拟轨迹','running')
        arm.update(phase=phase, percent=target)
        return self.reply(f"模拟{arm['hand']} {target}% · 不代表抓取成功")
