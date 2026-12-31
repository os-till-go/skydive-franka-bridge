# 验证结果

[首页](../README.md) · [真实示教](hand-review.md) · [验收清单](../TODO.md)

| 范围 | 已验证结果 |
|---|---|
| 真实示教 | 6 段、2,530 帧，闭合与释放共 120 个进度区间可回查 |
| [独立动作](actions.md) | 两侧 4 次静态查询、404 次进度查询与原始记录一致。Chrome 验证单段预演止于末帧，查询和预演未发送模拟命令 |
| 限位与相交 | 左手 `l02_ep22` 和右手 `r03_ep06` 全段通过三套限位、两套手部网格检查 |
| [Wuji 设备反馈](wuji-hardware.md) | 两侧 USB 描述符、隔离 ROS 2 域的历史数据重放、SDK 替身和只读 HTTP 接口已核验 |
| [右臂现场后端](site-backend.md) | 模拟驱动 + Chrome 验证双视图、Z 平移、偏航及手部张合。Linux 回环 SSH 转发执行模拟 +1 mm，回读 1.000 mm。阻塞替身验证执行中停止、断联和 5 秒超时。启动预检与终端确认使用合成报告和模拟设备 |
| 操作台 | Linux Chrome 已验证换侧、播放、进度查询、异常跳转、停止、重置和断联冻结 |
| 单臂仿真 | 6 个场景均可回放，两个体验包内嵌页面和轨迹一致 |
| 自动化测试 | Linux 下 Python 34 项、Node.js 9 项通过。现场 Python 环境另通过 8 项后端测试 |

Windows、macOS 原生浏览器和 Skydive 客户端待验收。真机运动、接触保护和硬件急停均未验收。

## 离线快捷键练习

[单文件页面](../releases/FR3-Keyboard.html) 的 4 项 Node.js 测试通过。测试用模拟 DOM 调用页面事件处理函数，覆盖两种步长的对准练习、Shift 临时旋转、过滤长按重复事件、点击、停止、失焦及重置。

同一个右手练习目标为向左 100 mm、向前 50 mm，随后预抓、包握。默认 10 mm 步长用 17 个动作，切换到 50 mm 用 5 个动作加 1 次切档。计数不含启动键，仅反映这道练习的输入次数。模型操作延迟和真机用时仍待实测。

视觉练习用三个固定瓶位。通过条件为水平偏差 ≤4 mm、高度偏差 ≤4 mm、相对目标的偏航误差及滚转、俯仰偏差各 ≤3°，并在对准后依次预抓、包握。容差仅用于网页练习。Linux Chrome 已验证三个瓶位、偏移再修正、包握拒绝、切换与重置。Skydive 客户端操作待验。

## 本地验证

在主项目根目录运行。完整检查需配套实录和本地运动学依赖，缺少这些依赖时相应测试会跳过。

```bash
export PYTHONPATH=../Wuji-Hand-Library
export WUJI_TEMPLATES=../Wuji-Hand-Library/hand_pose_library/grasp_templates
export PLANNER_ROOT=../wuji-bottle-agent
export BOTTLE_ROOT=../wuji-bottle-agent
python3 -m unittest discover -s tests -v
node --test tests/keyboard.test.js
node tests/panel.test.js
node tests/demo.test.js
```

源时间核对需要 NumPy 和配套手形库。只运行基础测试时，取消设置未安装依赖对应的环境变量。

独立动作的浏览器测试需要 Chrome。先在一个终端按[启动说明](hand-review.md#启动)加载完整实录，再在另一终端执行以下命令。Playwright 只安装在临时目录。

```bash
browser_test_dir=$(mktemp -d)
npm install --prefix "$browser_test_dir" playwright-core
NODE_PATH="$browser_test_dir/node_modules" node tests/actions.browser.js
NODE_PATH="$browser_test_dir/node_modules" node tests/keyboard.browser.js
```

按[右臂启动说明](site-backend.md)使用 `--site-mode sim` 后，可在同一测试终端运行 `NODE_PATH="$browser_test_dir/node_modules" node tests/site.browser.js`。测试先检查服务端模式，只对模拟驱动发出执行请求。
