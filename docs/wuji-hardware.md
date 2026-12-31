# Wuji 一代手反馈接入

[返回首页](../README.md) · [设备反馈页](http://127.0.0.1:28960/wuji) · [现场验收清单](../TODO.md)

操作台从同机采集进程读取一只手的反馈。网页打开、轮询、停止模拟和重置模拟均不会创建 SDK 设备。反馈页与练习页分开，模拟手形百分比没有连接到关节写入接口。

| 现场输入 | 采集与校验 | 页面可查 |
|---|---|---|
| 已运行的 ROS 2 手部驱动 | 订阅所选侧的 `sensor_msgs/msg/JointState`，best-effort、队列深度 1。按名称重排，支持驱动的手侧前缀。缺名、重名、错侧、非有限数和失效时间戳均不显示为有效位置 | 话题、手侧、源时间、20 个实测角。话题本身不提供 USB 身份、设备限位或错误码 |
| 单独使用 Gen1 USB SDK | 从抓瓶项目配置按手侧取唯一 USB 序列号与产品号。使用现场共享锁，核对手侧、产品号、5×4 设备限位和递增设备时钟。直接读取角度和逐关节错误码 | 身份、SDK、固件、当次限位、设备错误码与越界关节。原始角度保留 |

关节顺序为 `finger1_joint1` 到 `finger5_joint4`，从拇指到小指，每指 J1–J4，单位 rad。ROS 名称采用 `franka_deploy/franka_client/init_dex.py` 的现场约定。USB 读取依据为 `wuji-bottle-agent/wuji_hand.py`，锁采用该项目 `start_bottle.sh` 的 `local/arm-step.lock`。核对的本地代码基线分别为 `bb8606c`、`701de2c`。本仓库从旁边的抓瓶项目读取现场配置，发布内容不内置设备序列号。

## 在 Ubuntu 主机准备

在本项目根目录执行。以下检查读取抓瓶项目配置、Linux 的 USB 描述符和已安装包的版本，无需打开 SDK 设备。按需将 `right` 换为 `left`。

```bash
../wuji-bottle-agent/local/.venv-real/bin/python wuji_feedback.py check \
  --bottle-root ../wuji-bottle-agent --side right
```

`usb_descriptor_present` 表示指定 VID、PID 和 USB 序列号可见。所列产品号来自配置，实际产品号在 SDK 采集时另行读取。

## 使用已有 ROS 2 反馈

以下两条启动命令放在同机两个终端。第一个终端使用现场手部驱动所在的 ROS 域及 ROS 2 Python 环境。

```bash
source /opt/ros/humble/setup.bash
python3 wuji_feedback.py ros --side right --output "$XDG_RUNTIME_DIR/skydive-right-hand.json"
```

第二个终端使用已安装操作台依赖的 Python 环境。两个终端的输出路径应一致。Ubuntu 桌面会话通常已设置 `XDG_RUNTIME_DIR`，其他环境可指定已有的本地用户目录。

```bash
python3 panel.py --wuji-feedback "$XDG_RUNTIME_DIR/skydive-right-hand.json"
```

在首页点「Wuji 手反馈」，或查询 `GET /wuji/state`。每次替换完整快照。没有数据、文件不完整、采集失败、超过 1 秒或主机时间超前时接口返回 503，页面隐藏关节值。设备报错或角度越界时显示带警告的原始数据。1 秒用于显示新鲜度。ROS 路径校验驱动消息的源时间，驱动读到的底层硬件缓存新鲜度仍需另行核实。

## USB 独占采集

当现场由抓瓶项目直接使用 USB 时，用以下命令替代 ROS 采集命令。先确认手上没有负载，ROS 驱动及其他设备拥有者已退出。现场 SDK 1.8.0 构造 `Hand` 时会停驱、设置位置模式并配置通信。共享锁仅协调使用同一锁文件的进程。

```bash
../wuji-bottle-agent/local/.venv-real/bin/python wuji_feedback.py sdk \
  --bottle-root ../wuji-bottle-agent --side right \
  --output "$XDG_RUNTIME_DIR/skydive-right-hand.json"
```

采集器每轮读设备时钟、错误码和实际位置，间隔约 100 ms。错误码和越界只作为设备反馈展示。读取失败、时钟停滞或回退会结束采集。Ctrl+C 退出后页面撤下最后一帧。SDK 路径未创建实时控制器、使能电机、下发手形或启动机械臂。

## 已验证范围

- 本机通过 Linux USB 描述符核对两侧设备存在，读取抓瓶项目环境的 SDK 包版本为 1.8.0。
- 在隔离的 ROS 2 Humble 域按乱序关节名称发布 16 帧历史右手实测角，320 个位置与原记录一致。停发后快照过期。此项使用重放消息的时间戳。
- SDK 替身覆盖错侧、产品号不符、设备时钟停滞、畸形矩阵、故障码、越界及锁占用。真实 ROS 驱动反馈或独占 USB 首帧、实际手形动作、停止保护及真机抓瓶仍待现场验收。
