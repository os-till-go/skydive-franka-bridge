# 项目结构

[首页](../README.md) · [操作说明](hand-review.md) · [验证结果](verification.md)

| 功能 | 入口 | 输入与输出 |
|---|---|---|
| 双臂模拟 | [panel.py](../panel.py) · [panel.html](../panel.html) | `/control` 接收手侧、步长和操作，返回相对位移、手形意图和停止状态 |
| [右臂与右手单步控制](site-backend.md) | [site_web.py](../site_web.py) · [site_adapter.py](../site_adapter.py) · [控制页](../right-console.html) | `/right/session` 独占操作会话，转交现场后端观测、预演、执行或请求停止。启动时选择模拟、现场观测或现场运动 |
| [Wuji 独立反馈](wuji-hardware.md) | [wuji_feedback.py](../wuji_feedback.py) | `/wuji/state` 读取同机 ROS 2 或 SDK 采集器写入的快照 |
| 示教回看 | [archive.py](../archive.py) | `GET /archive` 提供帧索引和检查结果，`GET /archive/{side}/{key}` 提供顶视与腕部配对视频 |
| [独立动作](actions.md) | [archive.py](../archive.py) · [audit_actions.py](../audit_actions.py) | `GET /actions/{side}/{name}` 查询实录手形，离线脚本核对原始角度与时间戳 |
| 相机预览 | [camera.py](../camera.py) | 独立进程写入本地 JPEG，操作台只读最近画面 |
| 单臂仿真 | [demo/](../demo/) · [serve.py](../serve.py) | 点选目标后从 6 条轨迹中读取预演数据，浏览器回放并导出 JSON |
| 体验包 | [package_demo.py](../package_demo.py) | 将页面和轨迹打包为 Windows、macOS ZIP |

## 示教数据

[手形库](https://github.com/os-till-go/Wuji-Hand-Library)负责保存实拍视频、原始角度、历史指令和离线检查结果。操作台通过 `--templates` 或 `WUJI_TEMPLATES` 读取本地 `grasp_templates/`。

- `manifest.json` 登记手侧、抓法和记录编号。每段的 `preview.json` 将闭合、释放进度映射到原始帧。
- `review.json` 标出设备限位和模型相交区间。`spacing.json` 与 `transitions.json` 提供静态指间距、起点角差和实录用时。
- 示教查询只读取实录。模拟会话单独维护，网页停止操作仅作用于当前会话。

## 单臂仿真

[预计算轨迹](../demo/paths.js)包含时间、七关节角和连杆位置。场景 01 的蓝瓶悬停目标为 `575 / 20 / 275 mm`。预演计划 60 秒内有效，更换目标、切换场景或重置后失效。

在仓库根目录运行 `python3 package_demo.py` 可重建两个体验包。运行 `python3 serve.py` 可在浏览器测试 HTTP 预演。它与双臂操作台默认使用同一端口，需分开运行。
