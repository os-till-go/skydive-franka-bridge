# 双臂模拟执行器

每个浏览器 WebSocket 会话有独立状态。没有 SDK、硬件指令或真实设备反馈。服务器只监听回环地址，远程使用沿用 SSH 转发。

```bash
python3 -m pip install -r requirements-panel.txt
python3 panel.py --model fr3-wuji
```

打开 http://127.0.0.1:28960/ 。默认启用 [54 轴 URDF 运动学](../models/README.md)。支持 --rig-dir 指定本地配置。另保留 --model skeleton 和 --model mujoco 两个早期简化手腕后端。所有模式只做离线模拟。

1. 按 1 / 2 切换键盘控制臂。W/S、A/D、Q/E 分别调整 Y、X、Z。旋转按钮使用独立角度步长。模拟偏移每轴限于 ±100 mm 和 ±45°，逆解不可达时保持原状态。
2. P 加载预抓，G 沿闭合轨迹前进 10 个百分点。闭合到 100% 后，R 沿独立的释放索引前进 10 个百分点。首次释放经过原记录保持段。O 仅恢复合成张开姿态。
3. Esc 冻结两侧，重置回到初始关节角。相机、实录与模拟关节彼此独立。

## 接入离线示教

按照[回看文档](hand-review.md)准备独立导出目录，设置 WUJI_TEMPLATES 或传入 --templates。原回看页面保留全部记录。模拟器仅考虑左 l02_ep22 和右 r03_ep06，且要求有匹配的 review.json、没有异常原因、逐帧标记和各项复核计数均无异常。其余记录仅回看。加载的是 preview.json 的实测 q，不使用历史 action 下发。无外部数据时可选择合成手型。

控制协议沿用 /control。空模板代表合成手型。

```jsonl
{"id":1,"side":"right","key":"p","step":5,"template":""}
{"id":2,"side":"right","key":"g","step":5,"template":""}
```

请求序号连续。轨迹指令返回同序号的 running 更新和 done 终态，另有 rejected 和 stopped。前端等待期间只允许停止，旧序号回执失效。双手快照包含 xyz、rpy、q、points、template、phase、frame、percent、actual。frame 是导出片段的行索引。percent 记录已完成请求，actual 表示当前采样帧的阶段进度。done 只表明指令完成，不判断抓取是否成功。

## 测试

```bash
node tests/panel.test.js
python3 -m unittest discover -s tests -v
```

安装 MuJoCo 后会额外比较两种后端的三维关节坐标。实录集成测试需要配置 WUJI_TEMPLATES。修改示教准入条件前需复核数据版本、左右手和相应离线报告。
