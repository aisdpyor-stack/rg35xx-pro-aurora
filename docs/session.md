# 从桌面到游戏再返回

适用设备为原厂 Linux 的 RG35XX PRO，板号 RG35xxPRO，固件标识 20251206。桌面显示和游戏会话共用按键分工、耳机检测与低电量提醒。游戏仍由设备现有的启动器或模拟器执行，原厂程序不随项目分发。直接从原厂菜单运行脚本不会经过 Aurora。

## 运行顺序

1. [ui.py](../Aurora/ui.py) 的收藏精选、游戏库、最近、搜索及备用版本都走同一条 play 路径。[session.plan](../Aurora/session.py) 在释放显示前检查文件、核心、启动路径和系统键归属。未知移植脚本需要在对应条目设置 `system_keys` 为 `port` 或 `retro`。已识别的冲突会阻止启动。
2. 等手柄回到中立，保存当前位置，退出 SDL，停止桌面轮询。单个 systemd 临时服务执行游戏。工作目录、动态库路径和启动参数分开传递。设备实测 systemd 249、统一 cgroup、独立挂载命名空间，依赖 systemd-run、pgrep、amixer 和原厂设备节点。其他发行版需要先验证这些依赖。
3. 原生移植优先使用已就绪的 portsCtrl.dge。NDS 使用 ndsCtrl.dge，保留原厂脚本的自定义控制器初始化顺序。检查进程身份及两个输入设备是否已打开。普通 RetroArch、实际运行 RetroArch 的移植脚本和 PPSSPP 使用各自的输入处理。遇到另一种控制器或与旧脚本批量清理命令冲突的进程，拒绝启动。
4. 启动器在前台等待。控制器丢失会重查，连续失败会延长重试间隔，保留未保存的游戏。桌面父进程消失、游戏异常或正常退出时，systemd 清理本次服务中的后代进程和私有挂载。复用的外部控制器不属于这个服务。旧脚本内部仍有自己的退出命令。服务隔离不等同于安全沙箱，只能使用可信脚本。
5. 失败时返回中文提示，成功时按偏好更新最近记录。启动服务要求实际观察到图形设备打开和正常退出。图形设备打开只证明初始化，原厂脚本的错误传播另行处理。检查成功、打开 GPU、进入标题页和完整游玩是不同的验证层次。

## 对照的源码与保留的行为

固定 MustardOS/frontend 提交 439c6fd5bebec4cac9ead1bc567233641d8541c4。原文件放在 [native/upstream/module](../native/upstream/module)，由 [extract.py](../native/extract.py) 校验 Git 对象。实际编译范围和逐行替换见 [port.py 的 runtime](../native/port.py)，设备绑定见 [runtime.c](../native/runtime.c) 和 [hardware.py](../Aurora/hardware.py)。

| 功能 | 上游调用与历史 | 设备差异 |
| --- | --- | --- |
| 系统键 | [组合键优先级](https://github.com/MustardOS/frontend/blob/439c6fd5bebec4cac9ead1bc567233641d8541c4/module/muhotkey.c#L461-L512)、[按下、释放、重同步](https://github.com/MustardOS/frontend/blob/439c6fd5bebec4cac9ead1bc567233641d8541c4/module/muhotkey.c#L547-L640)、[连发调度](https://github.com/MustardOS/frontend/blob/439c6fd5bebec4cac9ead1bc567233641d8541c4/module/muhotkey.c#L865-L878)，追溯 [a259bd40](https://github.com/MustardOS/frontend/commit/a259bd40) 和 [cea08b4f](https://github.com/MustardOS/frontend/commit/cea08b4f) | 直接编译组合选择、原始事件和定时重复。菜单加音量调整背光，单独短按菜单保留原快捷操作。忽略超过 300 毫秒的旧事件。系统自动重复仅作按住信号。 |
| 耳机与静音 | [muaudio 的 debug_jack](https://github.com/MustardOS/frontend/blob/439c6fd5bebec4cac9ead1bc567233641d8541c4/module/muaudio.c#L72-L110)、[状态变化分发](https://github.com/MustardOS/frontend/blob/439c6fd5bebec4cac9ead1bc567233641d8541c4/module/muaudio.c#L237-L247) | 直接编译 GPIO 解析。用原厂 ALSA 开关代替 muOS 专用脚本。零音量关闭扬声器。桌面和游戏都关闭模拟输出。游戏静音时由软件维持计时。已关闭的开关不重复写。耳机插入时仅允许线路输出。未引入 USB 声卡切换脚本。 |
| 电池 | [mubattery 的阈值和边沿处理](https://github.com/MustardOS/frontend/blob/439c6fd5bebec4cac9ead1bc567233641d8541c4/module/mubattery.c#L110-L163) | 直接编译低电量进入和解除逻辑，读取 AXP2202 电池状态，充电或充满时解除，未知值不触发。输出到原厂 lowpwr_led，不引入自动强制关机。 |
| 电源 | [mususpend 的用户态等待](https://github.com/MustardOS/frontend/blob/439c6fd5bebec4cac9ead1bc567233641d8541c4/module/mususpend.c#L311-L359) | 桌面保留按电源键熄屏、仅电源键正常唤醒和背光守护。游戏期间由会话独占 AXP 电源键，单独运行完整 mususpend。没有启用自动 RTC 唤醒。 |

## 游戏静音与声卡配置

原厂 ALSA 的默认播放路径在打开时会把 SPK 和 LINEOUT 写成 1 并加锁，耳机路径也会锁住 LINEOUT。因此菜单里只调低音量，或者在声卡打开后再关开关，都无法可靠维持静音。进入游戏前，程序校验原厂配置 SHA256 和挂载命名空间，用临时只读绑定在本次服务中去掉三个强制输出动作。其余声道、数字音量和 HDMI 配置沿用原文。游戏启动器在独立根目录里复制配置时也会继承这份会话配置。系统文件原样保留，退出后临时挂载消失。配置不匹配、隔离失败或混音器不可用时阻止启动。

本机配置 SHA256 为 `9c22d6cbd379556874e97be914af8aa7ed74903af4fdbde5487a7fd2703579a3`。其他版本须先检查控制器名称、ALSA 播放路径与锁行为。不要仅替换校验值。设备测试会核对源文件和变换结果。旧版只验证了静音开关的读数，遗漏了播放指针停止的风险。

## 启动、异常退出和唤醒

桌面只传主条目编号、版本下标和低电量阈值。桌面、启动进程和服务各自验证目录。在校验或保存失败时，桌面保留输入监听。游戏运行期间的实现分工如下。

| 环节 | 代码依据及本机行为 |
| --- | --- |
| 电源 | [mususpend.c 全文](https://github.com/MustardOS/frontend/blob/439c6fd5bebec4cac9ead1bc567233641d8541c4/module/mususpend.c#L1-L906) 原样编译为独立程序。[能力检查和唤醒计数握手](https://github.com/MustardOS/frontend/blob/439c6fd5bebec4cac9ead1bc567233641d8541c4/module/mususpend.c#L642-L807) 包含读超时、忙时重试和写失败返回。参考 [RTC 修复](https://github.com/MustardOS/frontend/commit/c2853c23443e63f23f90304b76e98574f0b1c31b)，不设定时唤醒。[acquire_power 与 suspend](../Aurora/session.py#L315-L343) 只独占独立 PMIC 键，按下再释放请求 `mususpend --state mem`，不让各游戏分别决定。游戏内长按释放也请求休眠，避免未经确认关机。掌机内核决定实际唤醒源。失败时保留游戏并恢复监听。 |
| 唤醒与电量 | [唤醒后旧读数修复](https://github.com/MustardOS/frontend/commit/a1b0cc7ece174f4de24894ce8fd46375c7ae3c8d)、[电量守护合并](https://github.com/MustardOS/frontend/commit/e262ea050fb2999d96b461f528fff7052d90f4bb)。复用 [SIGCONT 处理](https://github.com/MustardOS/frontend/blob/439c6fd5bebec4cac9ead1bc567233641d8541c4/module/mubattery.c#L28-L31) 和阈值判断。原厂系统不一定发 SIGCONT，另比较 BOOTTIME 和 MONOTONIC。返回后清掉排队按键，重读耳机、增益和电量，刷新低电量灯。 |
| 耳机 | 采用 [muaudio 的输入开关检测与分发](https://github.com/MustardOS/frontend/blob/439c6fd5bebec4cac9ead1bc567233641d8541c4/module/muaudio.c#L86-L205)，对应 [按能力查找](https://github.com/MustardOS/frontend/commit/2bc1557ca32a522081da9f2d9a9c5c3a4ef01151) 和 [板级检测配置](https://github.com/MustardOS/frontend/commit/8c92bb1a05ef9e077b1c1c70741db75e9309b677)。优先内部 GPIO 标记，读取失败再查耳机开关。未知电平关闭扬声器，设备恢复后再次检查。 |
| 组合键 | [GameKeys](../Aurora/hardware.py#L222) 在游戏期间复用桌面的 muhotkey 事件读取器，不独占手柄。保留原厂控制程序。读回数值已改变就跳过补偿。原生程序观察窗口 140 ms，PPSSPP 为 340 ms。PPSSPP 实测会在约 225 ms 后额外写音量，亮度组合键期间只撤回同方向的一档误写。普通音量事件结束这段保护。 |
| 返回与存档 | [patch_script 和 prepare](../Aurora/session.py#L218-L283) 校验原厂脚本摘要，在本次挂载空间内调整。保留 RA_launch.sh 第 721–833 行的选核、读攻略后重进、设置回写和同步，保存第 773 行调用结果。autocore.sh 第 90–140 行重试失败时返回非零。setNDS.sh 第 21–43 行保存 DraStic 的结果。五个已核对的移植脚本用 PIPESTATUS 保存游戏返回值。由 systemd 清理本次会话，移除这些路径的全局进程清理。三处存档链接只接受同一目标或新建链接，遇到真实目录或不同链接保留原状并拒绝覆盖。 |

### 静音与音频计时

H700 的线路开关影响音频时钟。实机上关闭 LINEOUT 时，ALSA 可以报告 RUNNING，但 hw_ptr 停在 32，模拟器也会停在首帧。曾尝试在游戏期间保留 LINEOUT，用户报告连续开关有噪音，已撤销这一做法。**静音必须同时关闭 SPK 和 LINEOUT，测试不允许通过打开任一路来验证时钟。**

[quiet.c](../native/quiet.c) 接入原厂 [ALSA 1.2.6.1 extplug](https://github.com/alsa-project/alsa-lib/blob/v1.2.6.1/src/pcm/pcm_extplug.c) 和 [null](https://github.com/alsa-project/alsa-lib/blob/v1.2.6.1/src/pcm/pcm_null.c) 插件。null 本身没有实时播放时钟，适配层按采样率和帧数计算单调时钟绝对时间。静音时丢弃数据，不打开模拟声卡。公开的 default 和 playback_hp 经 plug 协商格式。音量非零且输出路径就绪时才允许向原有 DAC 路径转发。游戏从静音启动后，观察到单独的音量加按键才能解除静音。固件脚本单独写非零值不能授权开声。配置、许可文件和插件只在游戏挂载空间内生效。显式直开硬件、HDMI 或自行替换 ALSA 配置的程序需单独检查。

从匹配的设备 SDK 准备以下目录。把 /usr/include/alsa 放在 SDK/alsa，把两种 ABI 的 libasound.so.2 实体分别放在 SDK/arm-linux-gnueabihf/libasound.so 和 SDK/aarch64-linux-gnu/libasound.so。仓库不分发设备库。使用 Zig 0.14.1 运行 `python -B build_audio.py SDK --probe`，部署 Aurora/quiet32.so 和 Aurora/quiet64.so。测试时将 SDK/probe32 与 SDK/probe64 放在临时工作目录，赋予执行权限，运行 `bash test_quiet.sh`。脚本见 [native/test_quiet.sh](../native/test_quiet.sh)，先创建独立挂载空间并遮蔽 /dev/snd，再将输出改为临时文件和 null。只在此环境中测试放行与撤销，不能用用户的游戏做循环开关测试。

### 收藏、启动与音量回归

按 Y 新增收藏后直接显示该游戏的大封面和中文简介。收藏在前，原有精选在后，主条目 ID 相同只显示一次。取消收藏不删除精选。旧偏好的栏目编号继续保留，按来源列表换算光标。启动页从空白画面单独绘制标题，不再合成被遮挡的底页或封面。

旧版把音量加的许可限定为 750 毫秒。临时节点测试中，在 160 毫秒时档位已变为 1，1.2 秒才采样时却被写回零。现在使用原有 muhotkey 按键事件，将同批按键按先后顺序算到目标档位，等原厂控制器处理后读回，只补差异。读回成功后确认静音状态。亮度组合键或脚本单独写档位不能解除静音。退出恢复先比较线路增益，数值一致时不写。

ALSA 插件正常打开和关闭时使用约 8 毫秒的线性过渡。仅在许可仍有效时补尾并等待排空，最多等待 80 毫秒。撤销许可时直接停送。设备忙时最多补试三次，等待分别为 40、80、160 毫秒。配置失败后不再每秒重开，新流或重新授权可重试。独立虚拟机使用 ARM32、ARM64 和文件输出验证，固定值 4096 的测试信号起止均为零，48 kHz、44.1 kHz、22.05 kHz 的最大相邻采样差分别为 11、12、24。此结果不代表实体功放的听感。

### 可选 FAKE-08

原厂 RetroArch 是 32 位 ARM。64 位系统可以运行它，加载的核心也必须匹配其 ABI。直接构建 [FAKE-08 libretro](https://github.com/jtothebell/fake-08/blob/814991a2571ad3970e386cef48f3b148aa1c27b9/platform/libretro/libretro.cpp#L746-L771) 和其固定的 [z8lua](https://github.com/jtothebell/z8lua/tree/e6928578d46b61fd5ea30cfcf547e855a30a0553)。按上游 Makefile.common 编译 56 个源文件。保留[许可说明](https://github.com/jtothebell/fake-08/blob/814991a2571ad3970e386cef48f3b148aa1c27b9/LICENSE.MD)。在装有 ziglang 0.14.1 的 Windows 构建机上执行

```sh
git clone https://github.com/jtothebell/fake-08.git fake08-src
git -C fake08-src checkout 814991a2571ad3970e386cef48f3b148aa1c27b9
git -C fake08-src submodule update --init --recursive
python -B build_fake08.py fake08-src
```

把生成的 `aurora_fake08_libretro.so` 和 `fake08-NOTICE.txt` 一起放在 Aurora 目录。只对明确设置 `"k":"PICO","c":"aurora_fake08_libretro.so"` 的条目启用。原厂核心仅在这些会话内临时绑定。更换核心前保留存档，不保证即时存档跨版本兼容。

## 验证

在项目根目录运行 `python -B build_core.py`、`python -B test_session.py`。设备构建 `python -B build_core.py device` 同时生成 mustard.so、runtime.so 和 mususpend，三者均须安装，mususpend 须可执行。ARM64 上再运行 test_session.py，附加测试用匿名管道及临时电池节点，不会改变真实电量或播放声音。

实机覆盖了四种处理方式，包含正常退出、非零返回、脱离进程组的测试子进程回收、桌面熄屏时的普通输入、按键注入调光及音量变化。耳机真实插拔、深度休眠、实际低电量、不同固件和长时间游玩仍需单独验证。

掌机处于静音时，在设备项目目录运行 `python3 -B probe_session.py`，连续十次只读检查声卡、档位、增益和两个输出开关。软件时钟实测覆盖两套 ABI、48 kHz 和 44.1 kHz 双声道、22.05 kHz 单声道。此项不能验证物理出声、主观听感或每个游戏的音频兼容性。
