"""Illustrative wrist and finger kinematics, not a calibrated robot description."""
from math import cos, sin, radians
from xml.etree import ElementTree as ET

# Right-handed local coordinates in mm. Thumb base and splay are mirrored.
def layout(side):
    sign = 1 if side=='left' else -1
    for f in range(5):
        base = (-43,12,0) if f==0 else ((f-2.5)*23,60-(8 if f==4 else 0),0)
        lengths = (24,15,28,20) if f==0 else (10,8,39-3*abs(f-2),27)
        yield (sign*base[0],base[1],0), lengths, sign*(.85 if f==0 else 0), sign


def rotate(point, axis, theta):
    p = list(point)
    a,b = (axis+1)%3, (axis+2)%3
    p[a],p[b] = cos(theta)*p[a]-sin(theta)*p[b], sin(theta)*p[a]+cos(theta)*p[b]
    return p


def add(p,q):
    return [a+b for a,b in zip(p,q)]


class Skeleton:
    """Return five chains, each with a base and four segment endpoints."""
    def forward(self, arms):
        for side, arm in arms.items():
            def world(p):
                for k, angle in enumerate(arm['rpy']):
                    p = rotate(p,k,radians(angle))
                return add(arm['xyz'],p)

            arm['points'] = []
            for i,(base,lengths,yaw,sign) in enumerate(layout(side)):
                pos = base
                chain = [world(pos)]
                angles = []
                for j,length in enumerate(lengths):
                    q = arm['q'][4*i+j]
                    angles.append((2,sign*q) if j==1 else (0,q))
                    delta = [0,length,0]
                    for axis,theta in reversed(angles):
                        delta = rotate(delta,axis,theta)
                    pos = add(pos,rotate(delta,2,yaw))
                    chain.append(world(pos))
                arm['points'].append(chain)


def vector(values):
    return ' '.join(str(x) for x in values)


class MujocoSkeleton:
    """Independent MJCF forward-kinematics backend. No dynamics or contact solver."""
    def __init__(self):
        import mujoco as mj
        self.mj = mj
        xml = ET.Element('mujoco')
        ET.SubElement(xml,'compiler',angle='radian')
        world = ET.SubElement(xml,'worldbody')
        for side in ('left','right'):
            palm = ET.SubElement(world,'body',name=side,mocap='true')
            for f,(base,lengths,yaw,sign) in enumerate(layout(side)):
                parent = palm
                offset = base
                for j,length in enumerate(lengths):
                    body = ET.SubElement(parent,'body',pos=vector(x/1000 for x in offset),
                                         euler=vector([0,0,yaw if j==0 else 0]))
                    ET.SubElement(body,'joint',axis=vector([0,0,sign] if j==1 else [1,0,0]))
                    offset = (0,length,0)
                    end = vector(x/1000 for x in offset)
                    ET.SubElement(body,'geom',type='capsule',size='.004',
                                  fromto='0 0 0 '+end,contype='0',conaffinity='0')
                    if j==0:
                        ET.SubElement(body,'site',name=f'{side}_{f}_0')
                    ET.SubElement(body,'site',name=f'{side}_{f}_{j+1}',pos=end)
                    parent = body
        self.model = mj.MjModel.from_xml_string(ET.tostring(xml,encoding='unicode'))
        self.data = mj.MjData(self.model)

    def forward(self, arms):
        for i,side in enumerate(('left','right')):
            arm = arms[side]
            self.data.mocap_pos[i] = [v/1000 for v in arm['xyz']]
            x,y,z = [radians(v)/2 for v in arm['rpy']]
            cx,cy,cz = cos(x),cos(y),cos(z)
            sx,sy,sz = sin(x),sin(y),sin(z)
            self.data.mocap_quat[i] = [cx*cy*cz+sx*sy*sz,sx*cy*cz-cx*sy*sz,
                                       cx*sy*cz+sx*cy*sz,cx*cy*sz-sx*sy*cz]
            self.data.qpos[i*20:i*20+20] = arm['q']
        self.mj.mj_forward(self.model,self.data)
        for side,arm in arms.items():
            arm['points'] = [[(self.data.site(f'{side}_{f}_{j}').xpos*1000).tolist()
                              for j in range(5)] for f in range(5)]
