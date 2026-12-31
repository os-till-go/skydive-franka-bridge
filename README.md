# Skydive × Franka FR3 × Wuji

双臂操作台支持模拟操作和真实抓瓶示教回看。**6 段实录，2,530 帧，3 类抓法。** 右臂 FR3 与 Wuji 一代手另有单步控制台，已通过现场后端的模拟驱动验证。真机动作待现场验收。

[Wuji-Hand-Library 手形库](https://github.com/os-till-go/Wuji-Hand-Library) · [示教回看](docs/hand-review.md) · [项目结构](docs/architecture.md) · [验证结果](docs/verification.md) · [验收清单](TODO.md)

## 双臂快捷键与视觉对准练习

[下载 FR3-Keyboard.html（v0.2.0）](https://github.com/os-till-go/skydive-franka-bridge/releases/download/v0.2.0/FR3-Keyboard.html) · [查看源码](releases/FR3-Keyboard.html)

下载后用浏览器打开单个 HTML 文件，切到英文输入法。按 `Enter` 开启练习，再依次按 `5 J J I M N`。右手向左移动两步、向前一步，对准白圈后预抓、包握。也可点击页面上的键帽。

选择「视觉抓瓶对准」可练习三个瓶位。看模拟顶视对齐瓶盖和箭头，看模拟右腕视图调整高度，再点预抓、包握。启动双臂操作台后也可从[视觉练习入口](http://127.0.0.1:28960/practice#visual)打开。

| 操作 | 左臂 | 右臂 |
|---|---|---|
| 上、前、下 | Q W E | U I O |
| 左、后、右 | A S D | J K L |
| 临时旋转 | 按住 Shift 加左臂移动键 | 按住 Shift 加右臂移动键 |
| 包握、预抓、松开 10 个百分点、张开 | Z X C V | N M 逗号 句号 |

数字键 `1–5` 同时调整两臂步长，默认第 3 档。按 `Esc` 或切出窗口会暂停，长按不连发。页面分别记录动作数、切档数和用时。

练习数据只在本页更新。手形百分比仅作交互示意，页面不读取示教、不连接控制服务，也不模拟接触或碰撞。下方的 SSH 操作台独立运行。

## 右臂 FR3 与 Wuji 后端

从操作台首页点「右臂后端」，可读取顶视、右腕、TCP 和关节反馈，预演并执行一次平移、转腕或手部张合。默认启动的双臂操作台只提供模拟和回看。要启用右臂入口，使用抓瓶项目的 Python 环境并指定驱动模式。SSH 转发后，人工和 Skydive 都可访问同一网页。

[下载操作台 v0.3.0（ZIP）](https://github.com/os-till-go/skydive-franka-bridge/releases/download/v0.3.0/skydive-franka-bridge-v0.3.0.zip) · [启动命令、现场模式与验收边界](docs/site-backend.md) · [打开本机右臂控制台](http://127.0.0.1:28960/right)

## Wuji 真机反馈准备

双臂操作台新增「Wuji 手反馈」入口，可显示一代手 20 个实测角。已有 ROS 2 驱动时订阅状态话题，独占 USB 时使用抓瓶项目的设备配置。两种接法及已验证范围见[硬件接入说明](docs/wuji-hardware.md)。

## Windows 操作与抓瓶实验

- [Windows 浏览器通过 SSH 访问 Ubuntu](docs/windows-bridge.md) 包含端口转发命令、跨机验收表和人工与 Skydive 共用界面的设计。
- [FR3 与 Wuji 一代抓瓶实验](docs/bottle-experiments.md) 先验证官方接口，再对照示教手形与自定义圆柱包握。列出指间相交排查步骤、候选片段与评价方法。

这两份文档记录下一阶段方案。跨机联调、真机执行与 Skydive 操作尚待验证。

## 双臂操作台

需要 Python 3.10 或更高版本。在项目根目录运行，已有同级手形库时跳过第一行。

```bash
git clone https://github.com/os-till-go/Wuji-Hand-Library.git ../Wuji-Hand-Library
python3 -m pip install -r requirements-panel.txt
python3 panel.py --templates ../Wuji-Hand-Library/hand_pose_library/grasp_templates
```

打开 [示教回看](http://127.0.0.1:28960/#review)，选择手侧，在[独立动作](docs/actions.md)中查看张开、预抓，或单段预演包握和释放。也可选择实录，按 10% 步进查看顶视、腕部、关节角和法兰位置。只使用[双臂模拟](http://127.0.0.1:28960/)时可直接运行 `python3 panel.py`。

| 推荐实录 | 抓法 | 离线检查 |
|---|---|---|
| 左手 `l02_ep22` | 正上方抓细高瓶 | 通过三套限位与两套手部网格检查 |
| 右手 `r03_ep06` | 侧上方抓矿泉水瓶 | 通过三套限位与两套手部网格检查 |

![右手矿泉水瓶侧上抓，闭合结束时的顶视与腕部画面](docs/hand-review.png)

## 单臂仿真体验包

[Windows 下载](releases/Skydive-FR3-Windows.zip) · [macOS 下载](releases/Skydive-FR3-Mac.zip) · [回放动图](docs/preview.gif)

解压后打开 `Start.html`，点击「脚本演示」或手动点选蓝瓶、预演轨迹、模拟执行。体验包包含 6 个合成场景，可离线运行，无需安装 Python。双臂操作台和实录单独提供。
