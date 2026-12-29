"""Simulation only. Load two FR3 chains and two first-generation Wuji hands."""
import json
from pathlib import Path
import xml.etree.ElementTree as ET

import mujoco as mj
import numpy as np

ROOT = Path(__file__).resolve().parent / "models"
SIDES = ("left", "right")
HOME = [0., -.65, 0., -2.1, 0., 1.45, .785398]


def vec(values, size=3):
    a = np.asarray(values, dtype=float)
    if a.shape != (size,) or not np.isfinite(a).all():
        raise ValueError("Invalid model vector")
    return a


def fmt(values):
    return " ".join(str(float(x)) for x in values)


def rot(rpy):
    x, y, z = vec(rpy)
    a, b, c = np.cos([x,y,z])
    u, v, w = np.sin([x,y,z])
    return np.array([[b*c, u*v*c-a*w, a*v*c+u*w],
                     [b*w, u*v*w+a*c, a*v*w-u*c], [-v, u*b, a*b]])


def pose(values):
    p = vec(values, 6)
    quat = np.empty(4)
    mj.mju_mat2Quat(quat, rot(p[3:]).ravel())
    return dict(pos=fmt(p[:3]), quat=fmt(quat))


def joints(path):
    root = ET.parse(path).getroot()
    result = {}
    for joint in root.findall("joint"):
        name = joint.attrib["name"]
        if name in result:
            raise ValueError(f"Duplicate {name}")
        result[name] = joint
    return result


def add(parent, joint, expected, name, fixed=False):
    if (joint.find("parent").get("link") != expected or
            joint.get("type") != ("fixed" if fixed else "revolute")):
        raise ValueError(f"Unexpected chain at {name}")
    origin = joint.find("origin")
    xyz = vec(origin.get("xyz","0 0 0").split())
    rpy = vec(origin.get("rpy","0 0 0").split())
    body = ET.SubElement(parent, "body", name=name, **pose([*xyz,*rpy]))
    if not fixed:
        limit = joint.find("limit")
        lo, hi = vec([limit.get("lower"),limit.get("upper")],2)
        axis = vec(joint.find("axis").get("xyz").split())
        if lo >= hi or np.linalg.norm(axis)<1e-8:
            raise ValueError(f"Invalid joint {name}")
        ET.SubElement(body,"joint",name=name,axis=fmt(axis),limited="true",range=fmt([lo,hi]))
        # Positive placeholders for mj_forward only. Never use this model for dynamics.
        ET.SubElement(body,"inertial",pos="0 0 0",mass="0.1",diaginertia=".001 .001 .001")
    return body, joint.find("child").attrib["link"]


def build(root):
    root = Path(root)
    rig = json.loads((root/"rig.json").read_text(encoding="utf-8"))
    robot = ET.Element("mujoco",model="FR3_Wuji_kinematics")
    ET.SubElement(robot,"compiler",angle="radian",fusestatic="false")
    world = ET.SubElement(robot,"worldbody")
    arm = joints(root/"fr3.urdf")
    for side in SIDES:
        cfg = rig[side]
        parent = ET.SubElement(world,"body",name=side+"0",**pose(cfg["base"]))
        link = "fr3_link0"
        for i in range(1,9):
            parent, link = add(parent,arm[f"fr3_joint{i}"],link,side+str(i),i==8)
        if link!="fr3_link8":
            raise ValueError("Expected FR3 flange at link8")
        palm = ET.SubElement(parent,"body",name=side+"_palm",**pose(cfg["mount"]))
        hand = joints(root/f"{side}-ros.urdf")
        for finger in range(1,6):
            link = side+"_palm_link"
            parent = palm
            for i in range(1,6):
                suffix = "tip_fixed" if i==5 else f"joint{i}"
                key = f"{side}_finger{finger}_{suffix}"
                parent,link = add(parent,hand[key],link,key,i==5)
    model = mj.MjModel.from_xml_string(ET.tostring(robot,encoding="unicode"))
    if model.nq!=54 or model.nv!=54:
        raise ValueError("Expected 54 independent joints")
    return model


class FR3Wuji:
    """The IK target is the flange, expressed in the shared simulation world."""
    def __init__(self, root=ROOT):
        self.model = build(root)
        self.data = mj.MjData(self.model)
        self.ids = {}
        for side in SIDES:
            names = [side+str(i) for i in range(1,8)] + [
                f"{side}_finger{f}_joint{i}" for f in range(1,6) for i in range(1,5)]
            self.ids[side] = np.array([self.model.joint(n).id for n in names])
        self.reset()

    def reset(self):
        for side in SIDES:
            ids = self.ids[side]
            self.data.qpos[ids[:7]] = HOME
            self.data.qpos[ids[7:]] = self.model.jnt_range[ids[7:]].mean(axis=1)
            if not self.valid(side,HOME,False):
                raise ValueError("Home outside FR3 limits")
        mj.mj_forward(self.model,self.data)
        self.ref = {s:self.flange(s) for s in SIDES}

    def valid(self, side, q, hand=True):
        ids = self.ids[side][7:] if hand else self.ids[side][:7]
        lo,hi = self.model.jnt_range[ids].T
        v = vec(q,len(ids))
        return bool(((v>=lo)&(v<=hi)).all())

    def flange(self, side):
        body = self.data.body(side+"8")
        return body.xpos.copy(),body.xmat.reshape(3,3).copy()

    def move(self,side,arm):
        ids = self.ids[side][:7]
        saved = self.data.qpos[ids].copy()
        x0,r0 = self.ref[side]
        x = x0 + vec(arm["xyz"])/1000
        r = rot(np.deg2rad(arm["rpy"])) @ r0
        jac = np.zeros((6,self.model.nv))
        body_id = self.model.body(side+"8").id
        for _ in range(60):
            p,cur = self.flange(side)
            skew = r @ cur.T
            angle = (skew-skew.T)*.5
            dr = np.array([angle[2,1],angle[0,2],angle[1,0]])
            if np.linalg.norm(p-x)<.00005 and np.linalg.norm(r-cur)<.0005:
                return True
            mj.mj_jacBody(self.model,self.data,jac[:3],jac[3:],body_id)
            j = jac[:,ids]
            delta = j.T @ np.linalg.solve(j @ j.T + .0001*np.eye(6),np.r_[x-p,dr])
            candidate = self.data.qpos[ids] + delta/max(1.,np.max(np.abs(delta))/.08)
            if not self.valid(side,candidate,False):
                break
            self.data.qpos[ids] = candidate
            mj.mj_forward(self.model,self.data)
        self.data.qpos[ids] = saved
        mj.mj_forward(self.model,self.data)
        return False

    def forward(self, arms):
        for side in SIDES:
            if not self.valid(side,arms[side]["q"]):
                raise ValueError("Hand outside URDF range")
            self.data.qpos[self.ids[side][7:]] = arms[side]["q"]
        mj.mj_forward(self.model,self.data)

        def point(name):
            return (1000*self.data.body(name).xpos).tolist()

        for side,arm in arms.items():
            arm["arm_q"] = self.data.qpos[self.ids[side][:7]].tolist()
            arm["links"] = [point(side+str(i)) for i in range(9)]
            arm["palm"] = point(side+"_palm")
            arm["points"] = [[point(f"{side}_finger{f}_joint{i}") for i in range(1,5)]
                             + [point(f"{side}_finger{f}_tip_fixed")] for f in range(1,6)]
