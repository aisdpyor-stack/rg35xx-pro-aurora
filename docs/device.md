# 设备适配与目录格式

## 启动链

先核对设备的 /mnt/vendor/oem/board.ini 和 version.ini。当前 [dmenu.bin](../Aurora/dmenu.bin) 是可阅读的 Bash 包装脚本，目标值为 RG35xxPRO 和 20251206。它依赖原厂已经存在并能执行的 /mnt/vendor/bin/dmenu.bin 和 /mnt/mod/ctrl/RA_launch.sh。保留这些文件。安装者需要在自己的系统上核对启动链、可用空间、备份和回退方式。

1. 在电脑构建后，设备使用 Aurora/mustard.so、Aurora/runtime.so、Aurora/quiet32.so、Aurora/quiet64.so、可执行的 Aurora/mususpend 与 Aurora 目录内的 Python 模块。启动脚本预期应用位于 /mnt/mmc/Aurora，Python、Pillow、PySDL2、SDL2、系统字体、手柄和原厂启动器均需可用。游戏会话依赖 systemd-run、pgrep、amixer 和原厂控制器，详见[系统键与退出管理](session.md)。无线设置依赖 NetworkManager 和 Python D-Bus。
2. 准备自己的 db.json 与 art 目录。将应用放入独立目录，事先备份同名文件。示例文件的游戏路径和核心名称都是虚构的。
3. 在相符的设备上，进入应用目录执行 `python3 -B ui.py --check` 检查路径与启动器。检查本身不会启动游戏，也不保证核心兼容。只加载自己信任的目录文件、字体和启动脚本，特别是 PORTS 条目会执行脚本。
4. [Aurora.sh](../Aurora/Aurora.sh) 展示运行环境。[dmenu.bin](../Aurora/dmenu.bin) 展示如何在原桌面释放显示设备后启动前端，并在游戏退出后重进。不要把它覆盖到原厂可执行文件上，也不要在两个前端同时占用屏幕时启动。
5. 采用配套包装脚本时，应用目录存在名为 stock 的标记文件会让下次启动回到原厂菜单。也可在 Aurora 里从“退出电源”返回原厂。彻底移除时恢复自己的原启动入口并保留偏好和游戏文件。

公开仓库没有针对某张存储卡的更新器、账户信息、历史安装备份或整卡镜像。其他型号或系统版本需要重新验证设备节点、输入映射、显示、启动脚本和退出行为。设置中的亮度、无线、游戏菜单等操作会改变相应配置，单纯预览请用电脑上的 preview.py。

## 目录文件

参考 [db.example.json](../Aurora/db.example.json)。最外层是两个数组组成的数组，第一项为精选 ID 列表，第二项为主条目列表。建议放 15 个有效且不重复的精选 ID。用 UTF-8 保存为 Aurora/db.json。真实目录、偏好和封面已设为 Git 忽略。

| 字段 | 用途 |
|---|---|
| i | 唯一整数 ID，主条目和备用版本不要重号。更换 ID 会影响收藏与历史 |
| t、s | 显示名称与搜索词。s 可同时包含中文、拼音、首字母及别名 |
| k、g | 系统代码和中文类型。系统映射见 [ui.py](../Aurora/ui.py) 的 systems |
| p | 相对 /mnt/mmc 的路径，须位于 Roms/ 内 |
| c | 对应已安装的核心名称。NDS、PSP 和 PORTS 使用专用启动分支 |
| d、story、released | 简介、详情、发行时间 |
| alt | 备用版本数组，使用相同字段，没有时填空数组 |
| disabled | 可选布尔值，设为 true 时禁止从桌面启动该条目 |

封面按 ID 放到 Aurora/art，例如 ID 12 对应 12.jpg。建议使用约 400 像素宽的 JPEG。开启桌面后，收藏与历史存储在 prefs.json。预览程序只读取示例目录。

## 代码入口

- [ui.py](../Aurora/ui.py) 管理栏目、按键与游戏交接，[session.py](../Aurora/session.py) 负责启动和返回。
- [render.py](../Aurora/render.py)、[painter.py](../Aurora/painter.py) 和 [pipeline.py](../Aurora/pipeline.py) 连接 GPU、图片线程与目录。
- [port.py](../native/port.py) 记录从上游选入的行段及设备适配。原始仓库提交固定在 [extract.py](../native/extract.py)。[文件覆盖表](upstream-source.csv) 记录未接入部分。
- [test_foundations.py](../test_foundations.py) 验证过期封面、输入归属、设置失败恢复与部分模拟网络场景。修改已校验的源码后，审核变更并同步 docs/runtime.sha256 中的对应摘要。
