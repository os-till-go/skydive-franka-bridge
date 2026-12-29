# Skydive × Franka · 双臂操作台

Mac 上的 Skydive 通过屏幕观察、点击和快捷键操作浏览器。所有输入都对应固定按钮，不提供程序输入框、脚本执行或模型接口。Linux 处理白名单指令并反馈模拟状态。

**当前仅验证交互和通信。** 左右臂独立记录 XYZ 偏移，手型是意图标签。页面没有连接电机，没有运动学、接触或抓取验证。相机可显示真实画面，但不会随模拟操作移动。

左侧上方为顶视画面，下方为左腕、右腕。点「模拟位置」可暂时将顶视切换为 XY 示意。右侧左右臂并排，共用步长。点击某列动作会直接操作该侧并切换键盘焦点，1 / 2 只切换控制侧。两侧抓取模板仅供预选，尚未加载遥操轨迹。

## Linux 启动

使用 Python 3.10+，在仓库根目录运行以下命令。

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-panel.txt
python panel.py
```

可用 `python panel.py --frame /tmp/top.jpg` 读取本机相机进程持续原子替换的 JPEG 文件。浏览器每 100 ms 尝试读取一帧。文件超过 1 秒或 4 MB 就拒绝显示。只在允许共享画面的环境下开启相机。

三路同时显示时，指定三个独立的 JPEG 路径。未配置或失效的画面会单独提示。

```sh
python panel.py --frame /tmp/top.jpg --left-frame /tmp/left.jpg --right-frame /tmp/right.jpg
```

如果没有现成的相机进程，可在同一虚拟环境的另一个终端安装 `python -m pip install opencv-python-headless`，再运行 `python camera.py --index 0 /tmp/top.jpg`。选择空闲的 USB 相机和全新的输出文件名，停止后最后一帧仍保留在本地。若相机已被其他进程占用，直接从该进程导出 JPEG。

## Mac 访问

将 USER 和 ROBOT_HOST 换为 Linux 的 SSH 账号与主机，保持该连接。

```sh
ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:28960:127.0.0.1:28960 USER@ROBOT_HOST
```

用浏览器打开 [双臂台](http://127.0.0.1:28960/)。每个标签页拥有独立模拟状态，刷新会重置。给 Skydive 的试用指令如下。

> 仅操作双臂台。选右臂，设为 5 mm，向上两次，点预抓。读出两臂 XYZ 和手型，再点停止，确认动作按钮已禁用。

预期右臂 Z 为 10 mm，左臂保持原位。停止锁定两臂模拟，重置清空两侧状态。该按钮不具备硬件急停功能。

| 快捷键 | 操作 |
| --- | --- |
| 1 / 2 | 左臂 / 右臂 |
| W S / A D / Q E | Y 正负 / X 负正 / Z 正负 |
| O P G R | 张开、预抓、握持、释放 |
| Esc | 停止模拟 |

## 验证

```sh
node tests/panel.test.js
python -m unittest discover -s tests -v
```

[开发记录](docs/development.md)包含通信约束和原单臂选瓶示例。两套演示使用相同端口，需分别启动。
