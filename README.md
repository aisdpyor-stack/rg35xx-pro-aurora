# Aurora · RG35XX PRO 中文桌面

**不用刷机，也能给 RG35XX PRO 换一个中文游戏桌面。** Aurora 运行在掌机原厂 Linux 上，保留原厂菜单和模拟器。开机后用手柄逛精选、翻游戏库、查中文名或拼音，也可以从设置回到原厂菜单。

**直接复用成熟的开源代码，减少重复开发引入的 Bug。** Aurora 把 muOS 前端的输入循环、动画、文字绘制和图片队列直接编译进桌面，沿用上游已有的边界处理和修复。设备适配集中在少数接口，方便对照上游更新。

![Aurora 中文精选页，使用虚构条目和示例封面](docs/preview.png)

上图由仓库里的预览脚本生成。游戏和封面由使用者自行提供。

准备移植游戏时，可以先按[检索、下载与验包指南](docs/ports-sourcing.md)核对版本和内部文件，再看[实机测试范围与后续验证](docs/ports-handoff.md)。文中游戏使用独立的启动器和适配，Aurora 桌面本身不限制游戏帧率。

## 不刷机，具体怎么做到

Aurora 是运行在原厂系统里的前端。选择游戏后，桌面释放手柄和显示资源，调用设备已有的启动器。退出游戏后再回到桌面。原有游戏路径和存档位置可以继续使用。

- **保留原系统**。无需写入固件镜像，也无需更换模拟器。将 Aurora 设为开机桌面涉及添加文件和配置启动入口。
- **中文手柄操作**。L / R 切换栏目，方向键移动，A 确认，B 返回，START 打开设置。按 Y 收藏后直接进入「收藏精选」，左右浏览大封面和中文简介。收藏排在原有精选之前，同一款只显示一次。再按 Y 取消收藏，原有精选保留。游戏库可按平台和类型筛选，支持最近游玩及多版本选择。
- **可回到原厂菜单**。使用配套启动入口时，可在“退出电源”中返回原厂。桌面正常熄屏后仅响应实体电源键唤醒。游戏内的操作由模拟器和系统处理。

目前实机验证范围为 **RG35XX PRO、原厂版本标识 `20251206`、H700、640 × 480**。这是源代码发布，尚未提供适配任意固件的一键安装包。先在电脑上预览，再看[设备适配说明](docs/device.md)。

## 直接用了哪些上游代码

| 模块 | 复用的实现 | 减少的重复开发风险 |
|---|---|---|
| 手柄 | [muOS 输入循环](native/upstream/common/platform/input.c) | 按住、连按和快速反向时的重复处理 |
| 图片 | [异步图片队列](native/upstream/common/ui/image.c)与 [SDL_image JPEG 读取器](native/upstream/IMG_jpg.c) | 翻页后旧封面覆盖新条目、解码阻塞导航 |
| 中文文字 | [字体](native/upstream/mux/src/font.c)、[文字整形](native/upstream/mux/src/shape.c)和[绘制](native/upstream/mux/src/paint.c) | UTF-8 字符、缺字和排版边界处理不一致 |
| GPU 和动画 | [muX 渲染器](native/upstream/mux/src/gpu.c)、[动画时钟](native/upstream/clock.c) | 重复上传纹理、动画节奏不均 |
| 目录与无线 | [目录检索](native/upstream/common/content/lookup.c)、[网络扫描](native/upstream/module/muxnetscan.c) | 重复编写索引、扫描超时和取消逻辑 |

例如，快速翻页后，上一页的封面可能更晚才解码完成。Aurora 沿用上游的请求代号检查，在显示前丢弃过期结果，并用[自动回归测试](test_foundations.py)覆盖这个场景。复用上游的目标是减少同类缺陷，项目没有统计整体 Bug 发生率。

[原始代码与声明](native/NOTICE) · [适配与编译选段](native/port.py) · [逐行来源](docs/upstream-lines.csv) · [原生库构建](build_core.py)

## 系统键和游戏启动

所有桌面入口走同一套[会话管理](docs/session.md)。移植脚本、NDS、RetroArch 和 PSP 各有明确的按键接管方。菜单键加音量键调整背光。游戏与桌面静音时同时关闭扬声器和线路输出，游戏由软件计时，桌面跳过按键音。游戏电源键交给原版 muOS mususpend。游戏进程和后台助手在同一个临时服务里运行，退出时一起清理。

## 在电脑上预览

已在 Windows 上用 Python、Zig 和 SDL2 验证。建议使用 Python 3.11 或 3.12 的独立虚拟环境。进入仓库目录后运行以下命令。

```sh
python -m pip install -r requirements.txt
python -B build_core.py
python -B preview.py
```

打开生成的 `preview.png` 即可查看中文首页。预览使用虚构目录和程序生成的封面，不连接掌机。若没有自动找到中文字体，可用 `python -B preview.py --font "你的中文字体文件路径" --output demo.png` 指定受信任的本地 TTF 或 TTC。

## 构建与验证

```sh
python -B -X utf8 test_aurora.py
python -B test_session.py
python -B build_core.py device
python -B test_arm.py
```

前两条验证桌面和会话管理，后两条构建设备库并仿真验证桌面核心。设备版需要同时部署 mustard.so、runtime.so 和具有执行权限的 mususpend。另按会话说明构建并安装 quiet32.so 和 quiet64.so。可选的 32 位 FAKE-08 核心见[构建说明](docs/session.md)。测试用目录包含 398 个虚构主条目和 11 个备用版本，无需真实游戏。程序结构和游戏目录格式见[设备适配说明](docs/device.md)。

## 实机表现

在一台 RG35XX PRO 上，屏幕实测刷新频率约 59 Hz。开启动效后，连续反向切栏 360 次，29.2 秒内显示层记录到 1,723 次换帧，平均 **59.01 FPS**。测量范围是桌面，游戏帧率取决于模拟器和游戏。详见[同机对比、测试方法及局限](docs/performance.md)。

## 开源许可与致谢

Aurora 以 [GPL-3.0-only](LICENSE) 发布。感谢 [MustardOS/frontend](https://github.com/MustardOS/frontend/tree/439c6fd5bebec4cac9ead1bc567233641d8541c4) 和 [SDL_image](https://github.com/libsdl-org/SDL_image/tree/abcf63aa71b4e3ac32120fa9870a6500ddcdcc89)。第三方代码保留原有版权和许可，详见 [NOTICE](native/NOTICE)。

本项目由社区独立开发，与安伯尼克及上游项目没有官方隶属关系。仓库不提供游戏、BIOS、商业封面、系统字体或固件镜像。
