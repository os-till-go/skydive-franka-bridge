"""Wuji Gen1 feedback for the panel. ROS and USB dependencies live in the sampler only."""
import argparse
from contextlib import contextmanager
from importlib.metadata import PackageNotFoundError, version
import json
import math
import os
from pathlib import Path
import tempfile
import time


JOINTS = tuple(f"finger{f}_joint{j}" for f in range(1, 6) for j in range(1, 5))
MAX_AGE_S = 1.0  # Display timeout on the panel host, not a motion watchdog.
FORMAT = "wuji-gen1-feedback-v1"


def ordered_positions(side, names, positions):
    if not names or len(names) != len(positions):
        raise ValueError("JointState 需要关节名称及一一对应的位置")
    by_name = {}
    other = "left" if side == "right" else "right"
    for name, value in zip(names, positions):
        path = name.strip("/").split("/")
        if other in path[:-1] or other + "_hand" in path[:-1] or path[-1].startswith(other + "_"):
            raise ValueError("JointState 含另一手侧的名称")
        key = path[-1].removeprefix(side + "_hand_").removeprefix(side + "_")
        if key not in JOINTS:  # The driver may also publish fixed fingertip joints.
            continue
        if key in by_name or not math.isfinite(value):
            raise ValueError("关节名称重复或位置非有限值")
        by_name[key] = float(value)
    if len(by_name) != len(JOINTS):
        raise ValueError("JointState 缺少一代手关节")
    return [by_name[key] for key in JOINTS]


def site_identity(root, side):
    hands = json.loads((root / "config/wuji_hand_limits.json").read_text())["hands"]
    matches = [(serial, item["product_sn"]) for serial, item in hands.items()
               if item["handedness"] == side]
    if len(matches) != 1 or not all(isinstance(v, str) and v.strip() for v in matches[0]):
        raise ValueError("现场配置需要唯一的手侧、USB 序列号及产品号")
    return matches[0]


def usb_present(serial, sysfs=Path("/sys/bus/usb/devices")):
    for device in sysfs.iterdir():
        try:
            if ((device / "idVendor").read_text().strip() == "0483"
                    and (device / "idProduct").read_text().strip() == "2000"
                    and (device / "serial").read_text().strip() == serial):
                return True
        except FileNotFoundError:
            continue
    return False


def matrix_values(raw, field, integers=False):
    # SDK 1.8 returns a (5, 4) ndarray. Keep rows in native order.
    rows = raw.tolist()
    if len(rows) != 5 or any(len(row) != 4 for row in rows):
        raise ValueError(f"{field} 不是 5×4")
    values = [v for row in rows for v in row]
    valid = (all(type(v) is int and v >= 0 for v in values) if integers else
             all(type(v) in (int, float) and math.isfinite(v) for v in values))
    if not valid:
        raise ValueError(f"{field} 含无效数值")
    return values


@contextmanager
def exclusive(path):
    import fcntl

    with path.open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise RuntimeError(f"已有进程持有锁 {path}") from exc
        yield


def read_sdk(device, side, serial, product, sdk_version):
    if int(device.read_handedness()) != int(side == "left") or device.get_product_sn() != product:
        raise ValueError("设备手侧或产品号与现场配置不符")
    lower = matrix_values(device.read_joint_lower_limit(), "设备下限")
    upper = matrix_values(device.read_joint_upper_limit(), "设备上限")
    if any(lo >= hi for lo, hi in zip(lower, upper)):
        raise ValueError("设备限位区间无效")
    identity = dict(serial=serial, product=product, sdk=sdk_version,
                    firmware_raw=int(device.read_full_system_firmware_version()))
    previous = None
    while True:
        sampled_at = time.time()
        tick = int(device.read_system_time(timeout=.1))
        if previous is not None and tick <= previous:
            raise ValueError("设备时钟停滞或回退")
        previous = tick
        codes = matrix_values(device.read_joint_error_code(timeout=.1), "关节错误码", integers=True)
        q = matrix_values(device.read_joint_actual_position(timeout=.1), "实测角")
        yield dict(sampled_at=sampled_at, source_stamp=str(tick), identity=identity,
                   position=q, errors=codes, lower=lower, upper=upper)


def collect_sdk(args, emit):
    import wujihandpy as sdk

    serial, product = site_identity(args.bottle_root, args.side)
    sdk_version = version("wujihandpy")
    with exclusive(args.bottle_root / "local/arm-step.lock"):
        device = sdk.Hand(serial_number=serial)
        try:
            for frame in read_sdk(device, args.side, serial, product, sdk_version):
                emit(**frame)
                time.sleep(.1)
        finally:
            del device


def collect_ros(args, emit):
    import rclpy
    from rclpy.qos import QoSProfile, ReliabilityPolicy
    from sensor_msgs.msg import JointState

    rclpy.init(args=[])
    node = rclpy.create_node(f"skydive_wuji_feedback_{args.side}_{os.getpid()}")
    topic = f"/{args.side}_hand/joint_states"
    previous = 0
    last_write = 0.0

    def receive(message):
        nonlocal previous, last_write
        now = time.monotonic()
        if now-last_write < .1:
            return
        last_write = now
        stamp = message.header.stamp.sec * 10**9 + message.header.stamp.nanosec
        age = (node.get_clock().now().nanoseconds - stamp) / 1e9
        if stamp <= previous or not 0 <= age <= MAX_AGE_S:
            emit(problem="ROS 源时间重复、过期或超前")
            return
        previous = stamp
        try:
            q = ordered_positions(args.side, message.name, message.position)
        except ValueError as exc:
            emit(problem=str(exc))
            return
        emit(sampled_at=time.time()-age, source_stamp=str(stamp), topic=topic, position=q)

    try:
        node.create_subscription(JointState, topic, receive,
                                 QoSProfile(depth=1, reliability=ReliabilityPolicy.BEST_EFFORT))
        rclpy.spin(node)
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


def check_output(path):
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise ValueError("请选择普通的反馈文件路径")
    if path.exists():
        with path.open("rb") as stream:
            existing = stream.read(16385)
        try:
            if len(existing) <= 16384 and json.loads(existing).get("format") == FORMAT:
                return
        except (ValueError, AttributeError):
            pass
        raise ValueError("输出文件已存在且不是 Wuji 反馈快照")


def collect(args):
    path = args.output.absolute()
    with exclusive(path.with_name(path.name + ".lock")), tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        check_output(path)
        staging = Path(tmp) / "state.json"

        def emit(**fields):
            data = dict(format=FORMAT, source=args.source, side=args.side, **fields)
            staging.write_text(json.dumps(data, allow_nan=False), encoding="utf-8")
            staging.replace(path)

        emit(problem="等待首帧")
        try:
            (collect_ros if args.source == "ros" else collect_sdk)(args, emit)
        except KeyboardInterrupt:
            pass
        except Exception as exc:
            emit(problem=str(exc))
            raise
        else:
            emit(problem="采集已结束")
            return
        emit(problem="采集已停止")


def load_feedback(path, now=None):
    # Bound and validate the configured local file before serving it.
    with path.open("rb") as stream:
        raw = stream.read(16385)
    if len(raw) > 16384:
        raise ValueError("反馈文件过大")
    data = json.loads(raw)
    if (not isinstance(data, dict) or data.get("format") != FORMAT
            or data.get("side") not in ("left", "right") or data.get("source") not in ("ros", "sdk")):
        raise ValueError("反馈格式无效")
    if "problem" in data:
        raise ValueError(str(data["problem"]))
    clock = data.get("source_stamp")
    if not isinstance(clock, str) or not clock.isascii() or not clock.isdigit():
        raise ValueError("源时间无效")
    q = data.get("position")
    if not valid_vector(q):
        raise ValueError("实测角无效")
    stamp = data.get("sampled_at")
    if type(stamp) not in (float, int) or not math.isfinite(stamp):
        raise ValueError("采样时间无效")
    age = (time.time() if now is None else now) - stamp
    if not 0 <= age <= MAX_AGE_S:
        raise ValueError("反馈已过期或主机时间超前")
    result = dict(side=data["side"], source=data["source"], position=q, joints=JOINTS,
                  sampled_at=stamp, age_s=age, source_stamp=data["source_stamp"], unit="rad")
    if data["source"] == "sdk":
        lower, upper, errors = (data[k] for k in ("lower", "upper", "errors"))
        if (not valid_vector(lower) or not valid_vector(upper) or not valid_vector(errors)
                or any(type(e) is not int or e < 0 for e in errors)
                or any(a >= b for a,b in zip(lower,upper))):
            raise ValueError("设备限位或错误码无效")
        identity = data.get("identity")
        if not isinstance(identity, dict) or not all(isinstance(identity.get(k), str) and identity[k]
                                                     for k in ("serial", "product", "sdk")):
            raise ValueError("设备身份或 SDK 版本无效")
        firmware = identity.get("firmware_raw")
        if type(firmware) is not int or not 0 <= firmware <= 0xffffffff:
            raise ValueError("系统固件版本无效")
        result.update(identity={k: identity[k] for k in ("serial", "product", "sdk", "firmware_raw")},
                      errors=errors, lower=lower, upper=upper,
                      outside=[j for j,v,lo,hi in zip(JOINTS,q,lower,upper) if not lo <= v <= hi])
    else:
        if data.get("topic") != f"/{data['side']}_hand/joint_states":
            raise ValueError("ROS 话题与手侧不符")
        result["topic"] = data["topic"]
    return result


def valid_vector(value):
    return isinstance(value,list) and len(value)==20 and all(
        type(v) in (int,float) and math.isfinite(v) for v in value)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="source", required=True)
    for name in ("check", "ros", "sdk"):
        sub = commands.add_parser(name)
        sub.add_argument("--side", choices=("right","left"), default="right")
        if name != "check":
            sub.add_argument("--output", type=Path, required=True)
        if name != "ros":
            sub.add_argument("--bottle-root", required=True, type=Path)
    args = parser.parse_args()
    if args.source == "check":
        try:
            installed = version("wujihandpy")
        except PackageNotFoundError:
            installed = None
        serial, product = site_identity(args.bottle_root, args.side)
        print(json.dumps(dict(side=args.side, configured_serial=serial, configured_product=product,
                              usb_descriptor_present=usb_present(serial), installed_sdk=installed),
                         ensure_ascii=False))
    else:
        collect(args)


if __name__ == "__main__":
    main()
