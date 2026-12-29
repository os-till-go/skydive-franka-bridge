# FR3 × Wuji Hand 1 运动学模型

默认通过 MuJoCo 计算 2 × (7 + 20) 个转动关节。每个 FR3 的第 8 个关节与每根手指的末端为固定变换。面板使用计算后的连杆原点绘制全景和手部放大图。无须联网下载资产。

| 文件 | 版本及改动 |
| --- | --- |
| fr3.urdf | 从 Franka Robotics [FR3 运动学](https://github.com/frankarobotics/franka_description/blob/7aeeddc449edf8d62b594f9e36a81da53e7796f9/robots/fr3/kinematics.yaml)、[限位](https://github.com/frankarobotics/franka_description/blob/7aeeddc449edf8d62b594f9e36a81da53e7796f9/robots/fr3/joint_limits.yaml) 与 [关节链](https://github.com/frankarobotics/franka_description/blob/7aeeddc449edf8d62b594f9e36a81da53e7796f9/robots/common/franka_arm.xacro) 提取为独立 URDF。保留 link0 到 link8，省略附件、网格与惯性参数。[Apache 2.0](FRANKA-LICENSE.txt) |
| left-ros.urdf、right-ros.urdf | Wuji Technology 2025 [一代左手](https://github.com/wuji-technology/wuji-description/blob/21af8a041ede95e8e8c9993db85a2dd7c4646e72/hand/body/urdf/left-ros.urdf)和[一代右手](https://github.com/wuji-technology/wuji-description/blob/21af8a041ede95e8e8c9993db85a2dd7c4646e72/hand/body/urdf/right-ros.urdf)的关节子集。保留关节名称、位姿、轴、限位和固定指尖。移除网格、惯性和插件。[MIT](WUJI-LICENSE.txt) |
| rig.json | 示例双臂布局。两侧基座沿世界 Y 分别为 +0.36 m 和 −0.36 m，法兰到掌心假定沿 Z 平移 0.04 m，均无额外旋转。只供展示。 |

公开描述的参数与现场硬件可能不同。例如左手 finger2_joint2 上限为 0.3700 rad，[现场记录](../TODO.md)为 0.34517 rad。程序保留基于历史报告的筛查，并额外检查所有手部实测帧是否在当前所加载的 URDF 范围内。严禁将仿真模型范围直接写入设备。

## 替换现场模型

复制本目录到本地独立目录，保留文件名。可换用相同关节名和父子关系的完整 URDF。加载器只读取运动学数据，忽略视觉、碰撞和惯性。每侧的 base 表示世界到该侧 fr3_link0 的位姿，mount 表示 fr3_link8 到该侧 palm_link 的安装位姿。六个值按 x、y、z、roll、pitch、yaw 排列，单位 m、rad，旋转为 Rz Ry Rx。不要提交现场私有配置。

```sh
python3 panel.py --model fr3-wuji --rig-dir /path/to/local-models
```

初始臂角为 [0, −0.65, 0, −2.1, 0, 1.45, 0.785398] rad。XYZ 为世界系法兰相对初始位置的偏移，RPY 在初始法兰姿态左侧叠加。使用 6×7 法兰雅可比和阻尼最小二乘求解，只更新对应的 7 轴。逆解失败时恢复原角度，不修改 UI 累计偏移。手型 q 始终来自模拟或选定记录，不跟随手臂的历史示教。

仅调用 mj_forward，惯性为占位参数。未做接触动力学、碰撞检测或轨迹时间参数化。UI 的模拟停止与硬件急停独立。此模式不访问任何真实设备。
