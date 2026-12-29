# Skydive × Franka · 双臂运动学模拟

主入口是 `panel.py`。通过浏览器按钮和快捷键控制双手示意模型，支持 XYZ、RPY、预抓、分步闭合和释放。默认使用 [FR3 与 Wuji 一代的 URDF 关节链](models/README.md) 和合成手型，支持双臂全景与手部放大。安装位姿为示例，未包含接触动力学。**本分支不连接电机。**

```bash
python3 -m pip install -r requirements-panel.txt
python3 panel.py --model fr3-wuji
```

打开 [双臂操作台](http://127.0.0.1:28960/)，选右臂，点击「预抓」和「闭合 +10%」。连续十次完成闭合后可逐步释放。按 Esc 冻结双臂，重置后继续。详见[执行器说明](docs/sim-executor.md)和[独立实录回看](docs/hand-review.md)。

以下保留最初的单臂离线实验与历史调研。旧版 ZIP 不包含双臂执行器。历史代码框方案不属于当前控制路径。

---

## Skydive × Franka FR3：开源调研与接入方案

> 2026-12-29 ｜ **首版离线交互 Demo 已实现**。使用合成场景和 FR3 运动学轨迹，无真机入口。Mac Skydive、SSH 及原生 SkyRUA 接入待实测。[开发记录](docs/development.md)

## 先看 Demo

| 离线体验包 | 打开方法 |
|---|---|
| [Windows 免安装版](releases/Skydive-FR3-Windows.zip) | 右键 ZIP 选择「全部解压」，双击 `Start.html`，推荐新版 Edge 或 Chrome |
| [Mac 免安装版](releases/Skydive-FR3-Mac.zip) | 双击 ZIP 解压，用新版 Safari 或 Chrome 打开 `Start.html` |

两个包的网页和轨迹相同，附带中文 `README.txt`。可以先在 Windows 上验证第一场景，目标应为 `575 / 20 / 275 mm`，随后在 Mac 上重复。页面可离线使用。Skydive 操作需要另有可用的客户端和账号。

浏览器打开 [demo/index.html](demo/index.html)，点击「脚本演示」看完整回放。手动测试时，点蓝瓶 → 预演轨迹 → 模拟执行 → 换个场景。操作记录可导出 JSON。下图从同一套 SVG 和轨迹采样点生成。

![模拟 FR3 在蓝色瓶子上方悬停](docs/preview.gif)

修改页面后，运行 `python3 package_demo.py` 可重新生成两个 ZIP。也可以复制整个 `demo/` 目录，或在仓库根目录运行以下命令生成单个 HTML 文件。双击生成的文件即可离线使用，无需安装 SDK 或登录模型。

```bash
python3 serve.py --export skydive-fr3-demo.html
```

**测试跨机器访问** 时，先在 Linux 仓库根目录执行 `python3 serve.py`，再按[第 3 节](#3-系统架构与跳转)建立 SSH 转发，在 Mac 打开 `http://127.0.0.1:28960/`。此时「预演轨迹」会向 Linux 请求预计算轨迹。若本机已有可信的相邻项目和依赖，可改用 `python3 serve.py --planner-root ../wuji-bottle-agent`，让 Linux 按目标即时计算。两种服务均只监听本机，执行仅在浏览器回放。此 Demo 与 SkyRUA Board 共用端口，分开运行。

给 Mac 端 Skydive 的试验指令可以写成：

> 只操作这个仿真页面。不要点击脚本演示。观察场景，直接点击蓝色瓶身，预演轨迹并读出目标 XYZ。确认页面显示仅仿真后点击模拟执行。报告结果和误差，再换一个场景重复。不要打开终端。

脚本演示通过内置颜色标签选择目标。它只验证页面流程，不能计作 Skydive 成功。Demo 的点选依赖合成物体区域，显示的是瓶子中心上方的悬停目标，未做相机深度测量。第 1 至 8 节保留原始调研和正式集成方案。

## 1. 结论

**不从零造 Web 控制台；首选 [SkyRUA](https://github.com/HexaFuture/SkyRUA)，在其上适配 Franka FR3 + 目标末端执行器。**

SkyRUA 已经将 computer-use agent 的屏幕操作转换成机器人操作：页面显示相机、状态和机器人接口文档，Skydive 在代码框提出 Python 调用，Linux 端沙箱把请求交给机器人服务。它还提供 FR3 运动学模拟及 franky/libfranka 真机后端。研究重点应转为真实设备适配、安全网关和闭环验证，而不是重新实现页面。

目标不是训练 Skydive、在 Franka 主机安装 Codex，或把 FCI 的实时控制经互联网传输。**目标是验证 Skydive 能否通过屏幕观察、生成高层操作请求、根据物理反馈调整，并在经现场批准的安全边界内完成任务。**

## 2. 开源调研

| 项目 | 已有证据 | 能复用什么 | 局限与选型 |
|---|---|---|---|
| [HexaFuture/SkyRUA](https://github.com/HexaFuture/SkyRUA) | 浏览器代码框、相机反馈、Python 沙箱、HTTP、FR3 服务及运动学模拟；README 给出 Skydive 完成两局 RoboDojo 的示例 | 控制台、机器人调用、日志、会话、FR3 适配骨架 | **主选**；实际公开 Skydive 演示为仿真，不能当作 FR3 真机已验证；FR3 原生实现针对 Franka Hand，并非 Wuji |
| [GehaoZhang6/skydive-car-assembly](https://github.com/GehaoZhang6/skydive-car-assembly) | Isaac Sim 中 Franka Panda 通过浏览器按钮装配玩具车；作者报告一个任务 20/20 成功，中位 118 s、56 次点击 | 按钮式交互、独立 operator 页面、事件/轨迹记录、评价设计 | **对照**；Panda 仿真不是 FR3 真机；有辅助吸附和非碰撞轴，不能说明实际精密插装可行 |
| [HexaFuture/HexaShell](https://github.com/HexaFuture/HexaShell) | 代码式 RUA、FR3 和其他机器人适配、工作台、感知/规划 | 可对比或复用经审查的机器人接口；作为 Code-as-Policy 基线 | 其 Skydive API 模式走兼容模型网关，并非 ChatGPT 桌面 Skydive 的实时会话 |
| [HexaFuture/URAI](https://github.com/HexaFuture/URAI) | HTTP 机器人服务、观测、规划和执行；主要面向 PiPER 系列等 | 服务协议与视觉回执设计 | 不是现成 FR3+Wuji 方案；SkyRUA README 特别注明 URAI 公开服务仍缺部分接口，且其断联停止能力不同 |
| [franka_ros2](https://github.com/frankarobotics/franka_ros2)、[libfranka](https://github.com/frankarobotics/libfranka) | 官方 ROS 2 集成与 FCI 客户端 | 机器人状态、实时驱动、URDF、规划生态 | 可选底座；若现有 franky 路径兼容，不新增 ROS 2 层 |
| [kevinjosethomas/skydive](https://github.com/kevinjosethomas/skydive) | 第三方 Python/WebRTC 客户端，支持自定义视频、动作映射，有 SO-101、Sawyer 示例 | 了解研究思路 | **不纳入主线**：反向工程及非官方 API，存在授权、接口变更、账户及安全问题。只考虑官方未来明确提供且授权的接口 |
| [OpenAI Skydive 官方说明](https://openai.com/index/meet-skydive/) | 从桌面画面理解交互，输出点击、输入等电脑操作 | 使用官方桌面客户端操作本地浏览器 | 并非直接提供 FR3 控制/安全认证；实际账号权限、OS、组织政策与效果仍需现场验证 |

查阅日期：2026-12-29。未发现经过核实、可直接迁移到本目标 FR3+Wuji 配置且已报告正式真机 Skydive 闭环结果的公开项目；这是本次检索结论，不是穷尽证明。

### SkyRUA 的源码定位

此次核对固定到 [a5a99c38](https://github.com/HexaFuture/SkyRUA/commit/a5a99c38c66271f0dde2cd52224de7a3bcbe53c8)，后续实施先锁版本。上游采用 Apache-2.0；复用源代码时保留适用的许可证及 NOTICE。

| 位置 | 作用 |
|---|---|
| [skyrua/board/](https://github.com/HexaFuture/SkyRUA/tree/a5a99c38c66271f0dde2cd52224de7a3bcbe53c8/skyrua/board) | 页面、会话和管理器 |
| [skyrua/kernel/](https://github.com/HexaFuture/SkyRUA/tree/a5a99c38c66271f0dde2cd52224de7a3bcbe53c8/skyrua/kernel) | 隔离 Python 执行 |
| [skyrua/real/franka/server.py](https://github.com/HexaFuture/SkyRUA/blob/a5a99c38c66271f0dde2cd52224de7a3bcbe53c8/skyrua/real/franka/server.py) | FR3 HTTP 服务启动、模拟/真实驱动选择 |
| [skyrua/real/franka/service.py](https://github.com/HexaFuture/SkyRUA/blob/a5a99c38c66271f0dde2cd52224de7a3bcbe53c8/skyrua/real/franka/service.py) | 规划、计划执行、取消、状态与监测 |
| [skyrua/real/franka/driver.py](https://github.com/HexaFuture/SkyRUA/blob/a5a99c38c66271f0dde2cd52224de7a3bcbe53c8/skyrua/real/franka/driver.py) | franky 驱动、原装夹爪、阻抗与停止 |
| [skyrua/real/franka/rig.py](https://github.com/HexaFuture/SkyRUA/blob/a5a99c38c66271f0dde2cd52224de7a3bcbe53c8/skyrua/real/franka/rig.py) | 标定、桌面、工具几何、相机配置 |
| [tests/](https://github.com/HexaFuture/SkyRUA/tree/a5a99c38c66271f0dde2cd52224de7a3bcbe53c8/tests) | 离线及模拟测试，不能替代真机验收 |

## 3. 系统架构与跳转

```text
Mac（有官方 Skydive 权限的 ChatGPT desktop app）
  └─ Skydive 看页面、写请求、读取结果
       └─ 浏览器 http://127.0.0.1:28960
             │ SSH 本地端口转发（仅在获准的网络内）
             ▼
FR3 Linux 控制主机
  ├─ SkyRUA Board：相机画面、代码框、状态、日志
  ├─ 受限会话 / 安全网关：仅白名单提案、审核、权限
  └─ 本机机器人服务：只读采集、规划、独立运动控制与停止
       ├─ RealSense RGB-D、坐标变换
       ├─ Franka 本地 FCI/SDK：状态与控制
       └─ 独立末端执行器 SDK（若使用 Wuji）
  [现场操作员 + 独立硬件急停与使能链路]
```

**Mac 是视觉/推理侧；Linux 控制电脑是机器人侧。** 不要求 Linux 安装 Codex，也不要求 Mac 安装 libfranka 或访问 FCI 实时网络。Franka FCI 的实时通信要求稳定网络；[官方 FCI 说明](https://frankarobotics.github.io/docs/)与[概览](https://frankarobotics.github.io/docs/overview.html)给出了 1 kHz 控制链路。它留在机器人控制主机的专用网络，不经 SSH 转发。

推荐只转发已认证的 Board 端口，不转发机器人服务、SDK、SSH shell 给模型，不向公网开放任何控制页面。在 Mac 由操作者建立：

```bash
ssh -N -o ExitOnForwardFailure=yes -o ServerAliveInterval=15 -o ServerAliveCountMax=3 -L 127.0.0.1:28960:127.0.0.1:28960 authorized-user@robot-host
```

访问 Mac 本机浏览器的 `http://127.0.0.1:28960/`。两个 Linux 服务分别监听 loopback（Board 28960，FR3 模拟/机器人服务 7861）；Board 访问后者，不需要第二条端口转发。SSH 只是传输，不是机器人安全措施。建立 SSH 前核对主机、公钥和网络授权，且仅使用经批准的主机；不把密码或 Board 密钥交给 agent，不上传访问 URL。

若 Mac 无法直达现场主机：
- 优先由管理员提供企业 VPN 或获准的跳板机，由 Mac 建立到机器人侧的认证隧道；不自行开公网端口或反向隧道。
- 若 FR3 主机不能安装 Board 依赖（例如内核无 Landlock），可在同一受控网的批准 Linux 辅助机放 Board/Kernel，机器人主机只保留本地 SDK 服务；服务间增加认证、网络隔离及断连验证。
- 若现场禁止屏幕/相机信息传往云服务，官方 Skydive 路线不能直接使用；改为授权的本地模型研究或只在脱敏仿真中评估。

## 4. 原方案审核：必须处理的缺口

### P0：所谓只读启动不保证绝对零运动

**不要直接把上游真机启动命令部署到现场。** README 的只读模式描述针对 service 层；源码显示了更早的驱动副作用：

- [server.py L169–186](https://github.com/HexaFuture/SkyRUA/blob/a5a99c38c66271f0dde2cd52224de7a3bcbe53c8/skyrua/real/franka/server.py#L169-L186)：实际硬件路径先初始化 `FrankyDriver`，之后才把 `allow_motion` 传给 `FrankaService`。
- [driver.py L139–160](https://github.com/HexaFuture/SkyRUA/blob/a5a99c38c66271f0dde2cd52224de7a3bcbe53c8/skyrua/real/franka/driver.py#L139-L160)：夹爪宽度异常时可能尝试 homing，且配置限宽时可能执行夹爪 move。
- [driver.py L167–179](https://github.com/HexaFuture/SkyRUA/blob/a5a99c38c66271f0dde2cd52224de7a3bcbe53c8/skyrua/real/franka/driver.py#L167-L179)：初始化可能配置 collision behavior 和 Cartesian impedance。它们不是普通只读查询。

因此应创建独立只读驱动路径，并让模式在任何 SDK 构造及配置之前生效。只读进程不能持有运动执行凭据，不能启用夹爪/手指归零、回正、阻抗设置或 auto recovery。用 mock 驱动记录全部 SDK 调用、验证启动/读状态/重连/退出时无写操作，再由现场负责人批准相机/状态读取。未经批准不运行真实后端。

### P0：Skydive 的停止与机械臂停止不同

SkyRUA 上游包含取消机制、计划状态和服务侧监测（README 报告 FR3 动作跟踪丢失后有 3 s 监测；不能据此保证实际停止时间）。关闭网页、停止 Skydive 或 SSH 断开本身不保证物理运动停止；可能因为本地 Board 仍在跟踪而继续动作。软件停止不等于硬件急停。

面向真机的新增安全要求：

- 现场独立、短期、显式使能；操作员能随时中止，远程页面/agent 无权解除锁定或恢复故障。
- 真实执行只接受已经过本地授权的受限计划；规划与执行分离，绑定当前状态、计划 ID、有效期及唯一请求 ID，拒绝重复、过期和状态已变化的指令。
- Board 默认只读；agent 只能提交提案。真实执行与批准由独立于 agent 浏览器的本地操作员界面/物理链路控制。
- 单一命令所有者、无并发动作/积压队列；超时、失联、状态异常、过期帧、相机缺失或取消后禁止新动作，锁定直到现场复核。
- 经现场评估制定速度、工作空间、姿态、力/载荷、碰撞环境、停止距离和停止时间的约束。手臂、手指、物体、桌面和另一只手臂都必须纳入。
- 真实操作区域隔离，操作员在独立硬件急停处；不测试人机接触，不绕过控制器保护，不远程自动恢复错误。物理停止和保持方式需要评估（包括抓持负载是否会滑落）。

这些是设计准入条件，不声称安全认证或已实现。故障注入必须在模拟器/假驱动先通过，再由具备资质的现场人员按设备手册批准有限真实测试。

### P0：FR3 原装夹爪与 Wuji 手不等价

上游驱动使用 Franka Hand 的宽度和抓取接口，rig 的 TCP/指尖长度也以该夹爪为例。目标配置若采用 Wuji 灵巧手：

| 模块 | 需要适配的内容 |
|---|---|
| 手部驱动 | 独立的手 SDK、关节顺序/方向/零位、限位、动作超时与取消、反馈/故障状态 |
| 机器人几何 | Wuji 手的 URDF/碰撞包络、真实 TCP、手腕到工具变换和负载；不得沿用平行夹爪尺寸 |
| 感知 | 固定 RGB-D 相机与腕部相机内外参、深度比例、时间同步、像素映射；验证真实坐标误差 |
| 工具协议 | 先提供经验证的少数命名手型提案（张开、摆出抓取姿势等），不允许 agent 任意直接控制 20 维关节；明确未知反馈而非伪造“抓住” |
| 任务 | 第一阶段只做单臂单任务；双臂、复杂灵巧操作、动态接触另立阶段 |

无需给 Skydive 训练数据，也不代表可以免标定。相机像素与真实世界坐标之间仍需要经过验证的几何关系；如果只做按钮式相对移动，则至少仍需要正确机器人模型、TCP、限位、安全工作空间与动作反馈。

## 5. 页面/API 设计（复用而非重新开发）

首选沿用 SkyRUA 左侧相机、右侧代码框、结果/异常提示的布局。原生仿真允许使用其 `robot.look/state/to_world/goto(dry_run=True)` 等工具；真实部署只开放经审查、明确授权的接口。

| 页面动作 | Linux 后端职责 | 第一阶段 |
|---|---|---|
| 看相机、读状态 | 返回当前帧、采集时间、状态、坐标系及有效性 | 允许（仿真先行） |
| 点选像素 / 测量 | 从原始分辨率映射像素，计算深度和几何变换，返回误差/无效原因 | 允许（仿真后只读） |
| 轨迹预演 | 验证工作空间、IK、自身及环境碰撞、当前状态 | 允许产生计划，不运动 |
| 执行 | 仅交给本地审批、受限计划执行服务 | 默认禁用，后期现场批准 |
| 夹爪/手指 | 仅经审查的手型提案、状态和反馈 | 真实禁用直至手适配验收 |
| 停止 | 本地取消已确认计划、返回明确状态；独立硬件保护始终有效 | 不依赖网络保障 |

不暴露任意系统命令、网络访问、原始 SDK 或自由写入控制器权限。仿真可保留 SkyRUA 沙箱代码体验；真实端从沙箱请求到 SDK 的边界必须另外校验。日志与视频默认在获准的现场存储中保存。

## 6. 实施路线与通过标准

只做最值得验证的几步，每一步通过才进入下一步；否则定位失败，不盲目扩大开发范围。

| 阶段 | 验证问题 | 交付与通过标准 |
|---|---|---|
| M0 账号/连接 | Mac 官方 Skydive 能否访问页面？ | 核实账号、macOS、组织政策和 SSH 授权。用不连接机器的页面读取文字、点击图像、在代码框提交无害请求，并保存回执 |
| M1 原生仿真 | Skydive 能否控制页面形成闭环？ | 使用 SkyRUA FR3 运动学模拟；人工和 Skydive 同任务，目标位置变化后继续完成；记录结果和控制链路延迟 |
| M2 只读链路 | 真机安全只读与几何一致性 | 修复初始化副作用、mock 零写入通过；再经批准读取相机及状态。在多个已知点核验像素→三维/基座和 TCP，误差阈值由任务及现场决定 |
| M3 预演与故障测试 | 是否能拦住不安全/错误动作？ | 验证无效深度、IK 无解、碰撞、过期画面/计划、重复请求、断线、取消、权限恢复；全部拒绝或按已定义的安全状态结束，且不产生未经许可的 SDK 写入 |
| M4 手部与有限运动 | 驱动与实际末端是否匹配？ | 有资质现场人员完成手 SDK、几何、限位、急停等验收，从独立本地控制开始，再允许经过审核的有限动作提案；异常立即停并复核 |
| M5 最小任务 | 是否确实有闭环机器人能力？ | 批准后在隔离工位尝试单臂简单抓取；先完成一次可复核的成功再增加初态，以相机/实物独立确认，不以 agent 自报成功计分 |

### M1 可执行尝试：纯模拟（无真实驱动）

在获准 Linux 测试机准备 Python 3.11，确认内核、Landlock 和 seccomp 可用。固定上游版本后按仓库指引安装通用依赖。建立配置副本（不要覆盖已有现场配置），令 `POLICY_ENV` 指向环境、`ROBODOJO_ROOT` 留空；模拟 FR3 不需要 RoboDojo 或 GPU。

```bash
git clone https://github.com/HexaFuture/SkyRUA.git
cd SkyRUA
git checkout a5a99c38c66271f0dde2cd52224de7a3bcbe53c8
# 按上游 README 准备独立 Python 环境、通用依赖与 config/env.sh
# config/robots.json 仅登记模拟 fr3: kind=franka, url=http://127.0.0.1:7861
python -m skyrua.real.franka.server --sim
# 另一个终端，激活同一环境且确保 Board 仅连接模拟服务
bash scripts/board.sh --host 127.0.0.1 --port 28960 --key-file ~/.config/skyrua/key
```

Mac 通过上面的 SSH 隧道打开 Board，人工核对模拟标识后，先让 Skydive 只读和 dry-run；确认模拟环境没有任何真实机器人地址再测试模拟运动。不提供真机启用命令，本方案不授权真实执行。

### 实验记录和对照

| 对照 | 固定条件 | 关注 |
|---|---|---|
| 人工操作同一网页（模拟） | 同任务、同初态、相同接口 | 页面是否足够表达目标、动作是否可用 |
| Skydive 操作同一网页（模拟） | 同任务、同初态、相同接口 | 成功率、耗时、操作数量、重试次数、错误类型 |
| 可选 HexaShell Code-as-Policy | 同任务和后端、匹配观测权限 | 屏幕交互相对 API 调用的收益与成本；模型不同需注明，不做因果归因 |

先做小样本探索（建议固定初态与少量变化初态），不把小样本成功当作泛化结论。记录 session ID、上游版本、输入与帧时间、提案/计划/执行 ID、每步状态、结果、异常、取消时间、人工介入、总耗时、推理/交互/规划/执行分段耗时与成本。真实任务在安全批准后记录视频和客观成功判据；不分享现场画面或标定文件。

## 7. 决策边界

- **现在做**：SkyRUA 固定版本的离线源码审查；纯模拟的 Board → Mac → Skydive；只读初始化隔离的设计与 mock 测试。
- **暂不做**：重写整套控制台、训练模型、接入逆向私有实时 API、开放公网控制服务、真机端安装 Codex、远程放开自主物理动作。
- **下一步**：M0/M1 通过后再选择最小 FR3 适配路径；优先复用已有经验证后端，不为追求通用性重构所有接口。
- **初始调研证据范围**：公开项目 README、官方文档及固定版本源码静态审查。初始调研阶段没有运行控制代码。新增的 Demo 及测试范围见[开发记录](docs/development.md)，仍未连接真机或验证 Mac 账号的 Skydive 可用性。上游所报演示与成绩不等于自行复现。此前其他工程的测试结果不计为本方案验收结果。

## 8. 参考链接

- [SkyRUA 中文文档（固定版本）](https://github.com/HexaFuture/SkyRUA/blob/a5a99c38c66271f0dde2cd52224de7a3bcbe53c8/README_zh.md)
- [HexaShell 工作台及 Skydive 网关说明（固定版本）](https://github.com/HexaFuture/HexaShell/blob/56444f0e59a9412d17a964624063c5040d7b53c6/docs/board_zh.md)
- [Franka Panda 网页仿真装配](https://github.com/GehaoZhang6/skydive-car-assembly)
- [URAI](https://github.com/HexaFuture/URAI)
- [Skydive 官方发布](https://openai.com/index/meet-skydive/)
- [Skydive 官方帮助](https://help.openai.com/en/articles/20001745-using-skydive-on-mac-and-windows)
- [官方 FCI 文档](https://frankarobotics.github.io/docs/)
- [官方 FR3 说明](https://franka.de/franka-research-3)

