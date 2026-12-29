# 从桌面到游戏再返回

适用设备为原厂 Linux 的 RG35XX PRO，板号 RG35xxPRO，固件标识 20251206。桌面显示和游戏会话共用按键分工、耳机检测与低电量提醒。游戏仍由设备现有的启动器或模拟器执行，原厂程序不随项目分发。直接从原厂菜单运行脚本不会经过 Aurora。

## 运行顺序

1. [ui.py](../Aurora/ui.py) 的精选、游戏库、收藏、最近、搜索及备用版本都走同一条 play 路径。[session.plan](../Aurora/session.py) 在释放显示前检查文件、核心、启动路径和系统键归属。未知移植脚本需要在对应条目设置 `system_keys` 为 `port` 或 `retro`。已识别的冲突会阻止启动。
2. 等手柄回到中立，保存当前位置，退出 SDL，停止桌面轮询。单个 systemd 临时服务执行游戏。工作目录、动态库路径和启动参数分开传递。设备实测 systemd 249、统一 cgroup、独立挂载命名空间，依赖 systemd-run、pgrep、amixer 和原厂设备节点。其他发行版需要先验证这些依赖。
3. 原生移植优先使用已就绪的 portsCtrl.dge。NDS 使用 ndsCtrl.dge，保留原厂脚本的自定义控制器初始化顺序。检查进程身份及两个输入设备是否已打开。普通 RetroArch、实际运行 RetroArch 的移植脚本和 PPSSPP 使用各自的输入处理。遇到另一种控制器或与旧脚本批量清理命令冲突的进程，拒绝启动。
4. 启动器在前台等待。控制器丢失会重查，连续失败会延长重试间隔，保留未保存的游戏。桌面父进程消失、游戏异常或正常退出时，systemd 清理本次服务中的后代进程和私有挂载。复用的外部控制器不属于这个服务。旧脚本内部仍有自己的退出命令。服务隔离不等同于安全沙箱，只能使用可信脚本。
5. 失败时返回中文提示，成功时按偏好更新最近记录。部分原厂脚本会吞掉核心退出码。检查成功、打开 GPU、进入标题页和完整游玩是不同的验证层次。

## 对照的源码与保留的行为

固定 MustardOS/frontend 提交 439c6fd5bebec4cac9ead1bc567233641d8541c4。原文件放在 [native/upstream/module](../native/upstream/module)，由 [extract.py](../native/extract.py) 校验 Git 对象。实际编译范围和逐行替换见 [port.py 的 runtime](../native/port.py)，设备绑定见 [runtime.c](../native/runtime.c) 和 [hardware.py](../Aurora/hardware.py)。

| 功能 | 上游调用与历史 | 设备差异 |
| --- | --- | --- |
| 系统键 | [组合键优先级](https://github.com/MustardOS/frontend/blob/439c6fd5bebec4cac9ead1bc567233641d8541c4/module/muhotkey.c#L461-L512)、[按下、释放、重同步](https://github.com/MustardOS/frontend/blob/439c6fd5bebec4cac9ead1bc567233641d8541c4/module/muhotkey.c#L547-L640)、[连发调度](https://github.com/MustardOS/frontend/blob/439c6fd5bebec4cac9ead1bc567233641d8541c4/module/muhotkey.c#L865-L878)，追溯 [a259bd40](https://github.com/MustardOS/frontend/commit/a259bd40) 和 [cea08b4f](https://github.com/MustardOS/frontend/commit/cea08b4f) | 直接编译组合选择、原始事件和定时重复。菜单加音量调整背光，单独短按菜单保留原快捷操作。忽略超过 300 毫秒的旧事件。系统自动重复仅作按住信号。 |
| 耳机与静音 | [muaudio 的 debug_jack](https://github.com/MustardOS/frontend/blob/439c6fd5bebec4cac9ead1bc567233641d8541c4/module/muaudio.c#L72-L110)、[状态变化分发](https://github.com/MustardOS/frontend/blob/439c6fd5bebec4cac9ead1bc567233641d8541c4/module/muaudio.c#L237-L247) | 直接编译 GPIO 解析。用原厂 ALSA 开关代替 muOS 专用脚本。零音量先关闭扬声器，再关闭模拟输出，跳过按键音。已关闭的开关不重复写。耳机插入时仅允许线路输出。未引入 USB 声卡切换脚本。 |
| 电池 | [mubattery 的阈值和边沿处理](https://github.com/MustardOS/frontend/blob/439c6fd5bebec4cac9ead1bc567233641d8541c4/module/mubattery.c#L110-L163) | 直接编译低电量进入和解除逻辑，读取 AXP2202 电池状态，充电或充满时解除，未知值不触发。输出到原厂 lowpwr_led，不引入自动强制关机。 |
| 电源 | [mususpend 的用户态等待](https://github.com/MustardOS/frontend/blob/439c6fd5bebec4cac9ead1bc567233641d8541c4/module/mususpend.c#L311-L359) | 桌面保留按电源键熄屏、仅电源键正常唤醒和背光守护。游戏期间保留原厂电源控制链。未启用 muOS 的 CPU 策略、RTC 或深度休眠服务。 |

## 验证

在项目根目录运行 `python -B build_core.py`、`python -B test_session.py`。设备构建 `python -B build_core.py device` 同时生成 mustard.so 与 runtime.so。ARM64 上再运行 test_session.py，附加测试用匿名管道及临时电池节点，不会改变真实电量或播放声音。

实机覆盖了四种处理方式，包含正常退出、非零返回、脱离进程组的测试子进程回收、桌面熄屏时的普通输入、按键注入调光及音量变化。耳机真实插拔、深度休眠、实际低电量、不同固件和长时间游玩仍需单独验证。
