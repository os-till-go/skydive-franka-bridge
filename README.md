# Skydive × Franka FR3 × Wuji

双臂操作台支持模拟操作和真实抓瓶示教回看。**6 段实录，2,530 帧，3 类抓法。** 当前版本不下发真机动作。

[Wuji-Hand-Library 手形库](https://github.com/os-till-go/Wuji-Hand-Library) · [示教回看](docs/hand-review.md) · [项目结构](docs/architecture.md) · [验证结果](docs/verification.md) · [验收清单](TODO.md)

## Windows 操作与抓瓶实验

- [Windows 浏览器通过 SSH 访问 Ubuntu](docs/windows-bridge.md) 包含现有模拟页面启动命令、跨机验收表、人工与 Skydive 共用界面的设计，以及现场后端接口审查。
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
