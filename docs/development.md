# 双臂台开发记录

## 纯 UI 交互

主入口为 panel.py 和 panel.html。所有端点均仅监听回环地址，适合单用户主机配合 SSH 转发。Host 和 WebSocket Origin 校验不能替代用户鉴权。

- /control 使用 WebSocket。每条请求只含 id、side、step、key。序号从 1 连续递增，左右臂分别为 left 和 right，步长限定 1、5、10 mm。按键和按钮使用同一条路径。
- 服务端先返回序号 0 的快照。之后逐条返回两臂状态、锁定标志与回执。客户端等待回执期间仅允许停止，超时断开且不重发。模拟偏移每轴限制为正负 100 mm。
- /frame、/frame/left 和 /frame/right 分别对应顶视、左腕和右腕，仅返回启动参数指定的 JPEG。页面和客户端均不提供任意路径或自由文本指令。相机与模拟位移是独立数据源。
- 目前未接入真实 Franka 或 Wuji。真机适配必须单独实现设备反馈、独占控制、双臂防碰撞、断联处置与现场急停验证。模拟位移范围不能当成真实安全范围。

## 保留的单臂选瓶实验

直接打开 demo/index.html，或运行 python3 serve.py 后在浏览器访问同一端口。点击蓝色瓶身、预演、模拟执行。场景是合成图，目标为瓶子上方的悬停点。内置回放不能算作 Skydive 操作结果。可用 python3 serve.py --export skydive-fr3-demo.html 导出离线页面。
