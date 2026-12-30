"""Offline regression test. Does not connect to the handheld or need real game files."""
import argparse
import hashlib
import json
import os
import runpy
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def main():
    os.environ.update(SDL_VIDEODRIVER='dummy',SDL_AUDIODRIVER='dummy',AURORA_HOST_TEST='1')
    if not __debug__:
        raise RuntimeError("Run the checks without -O")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--font", type=Path, help="Path to a TrueType font with Chinese glyphs")
    args = parser.parse_args()
    for line in (ROOT / "docs/runtime.sha256").read_text().splitlines():
        sha, name = line.split("  ")
        assert hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == sha, name
    # The checked-in line ledger must agree with the build, even offline.
    import csv
    from native.port import files,up
    with (ROOT/'docs/upstream-lines.csv').open(encoding='utf-8-sig') as f:
        ledger={(path,int(n)):(dest,sha) for path,n,dest,sha,*_ in list(csv.reader(f))[1:]}
    for dest,(path,ranges,changes) in files.items():
        raw=(up/path).read_bytes().splitlines(keepends=True)
        selected={n for a,b in ranges for n in range(a,(b or len(raw))+1)}
        replaced={n for a,b in changes for n in range(a,b+1)}
        assert replaced<=selected
        assert selected=={n for (file,n),(label,_) in ledger.items()
                          if file==path and label in (dest,'平台改动 '+dest)},path
        for n in selected:
            assert ledger[path,n]==(('平台改动 ' if n in replaced else '')+dest,
                hashlib.sha256(raw[n-1]).hexdigest()),(path,n)
    print('PASS: pinned source lines and platform edits match the build')
    source = ROOT / "Aurora"
    from fixtures import catalogue
    order, games = catalogue(398)
    variants = [v for g in games for v in [g] + g["alt"]]
    assert len(variants) == len({v["p"] for v in variants}) == 409
    assert len({g["i"] for g in games}) == 398
    assert set(order) <= {g["i"] for g in games}
    assert all(v["p"].startswith("Roms/") and ".." not in Path(v["p"]).parts for v in variants)
    print("PASS: release source hashes, 398 entries and 409 relative paths")
    if (ROOT / ".deps").is_dir():
        sys.path.insert(0, str(ROOT / ".deps"))
    from PIL import Image, ImageFont
    candidates = [args.font] if args.font else [
        Path("C:/Windows/Fonts/msyhbd.ttc"),
        Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"),
        Path("/System/Library/Fonts/PingFang.ttc"),
        Path("/mnt/vendor/bin/default.ttf"),
    ]
    font = next((p.resolve() for p in candidates if p.is_file()), None)
    if not font:
        parser.error("Use --font with an installed CJK TTF or TTC file")
    cwd = Path.cwd()
    with tempfile.TemporaryDirectory(prefix="rg35xx-") as tmp:
        folder = Path(tmp) / "Aurora"
        art = folder / "art"
        art.mkdir(parents=True)
        for f in ("ui.py", "check.py", "settings.py", "display.py", "wireless.py", "render.py",
                  "console.py", "desk.py", "quickmenu.py","jobs.py","preferences.py","session.py","pipeline.py"):
            shutil.copyfile(source / f, folder / f)
        os.environ['AURORA_TEST_FONT']=str(font)
        (folder/'db.json').write_text(json.dumps([order,games]),'utf8')
        # Use neutral fixtures instead of shipping the user's cover collection.
        for game in games:
            Image.new("RGB", (90, 120), "#345060").save(art / f"{game['i']}.jpg")
        try:
            os.chdir(tmp)
            sys.path[:0]=[str(folder),str(source)]
            import ui
            ui.font = lambda size: ImageFont.truetype(str(font), size)
            real_save=ui.save
            runpy.run_path(str(folder / "check.py"))
            ui.save=real_save
            for sample in [("07:10", "up", 4, 82, "Charging"),
                           ("23:59", "down", 0, 12, "Discharging"),
                           ("--:--", "", None, None, "")]:
                ui.status = sample
                for tab in range(len(ui.tabs)):
                    ui.tab = tab
                    assert ui.draw().size == (640, 480)
            print("PASS: 12 status/tab renders using temporary artwork")
            import display, settings, wireless, time
            ui.tab = ui.pos = 0
            ui.mode = ""
            ui.key("start")
            assert ui.mode == "settings"
            import console, quickmenu
            assert sum(len(rows) for _,rows in console.GROUPS) == 34
            for group,(_,rows) in enumerate(console.GROUPS):
                assert ui.panel_ui.group == group
                for index in range(len(rows)):
                    ui.panel_ui.index = index
                    assert ui.draw().size == (640,480)
                ui.key('r2')
            for k in ('l2','down','a','b','down','a','b','down','a','b'):
                assert not ui.key(k)
            assert ui.mode == 'settings' and ui.panel_ui.page == 'main'
            ui.key('r2')
            sample_config = folder / 'retroarch.cfg'
            sensitive = b'savefile_directory = "unchanged"\ninput_save_state_btn = "5"\n'
            sample_config.write_bytes(b'menu_driver = "ozone"\n' + sensitive)
            assert quickmenu.apply({},folder) == 1
            assert sensitive in sample_config.read_bytes()
            assert b'menu_timedate_enable = "false"' in sample_config.read_bytes()
            assert b'quick_menu_show_savestate_submenu = "false"' in sample_config.read_bytes()
            first = sample_config.read_bytes()
            assert quickmenu.apply({},folder) == 1 and sample_config.read_bytes() == first
            print("PASS: seven settings groups, 34 selections, confirmation cancellation and Ozone patch")
            ui.prefs.pop("screen_timeout", None)
            for duration in (120, 60, 30, 0, 1800, 900, 600, 300):
                ui.key("left")
                assert settings.timeout(ui.prefs) == duration
                ui.draw()
            ui.key("b")
            ui.key("b")
            assert ui.key("a") == "exit"
            panel = ui.panel_ui
            panel.page = "wifi"
            panel.row = 0
            panel.nets = [wireless.Network(b"Example", "WPA", 90, "/test", "", False)]
            ui.key("a")
            assert panel.page == "password" and set("".join(settings.PAGES)) == set(map(chr, range(32,127)))
            for _ in range(8):
                ui.key("a")
            ui.draw()
            ui.key("start")
            assert panel.page == "confirm"
            ui.key("b")
            assert not panel.secret and not panel.worker.busy
            ui.key("b")
            ui.key("b")
            assert not ui.mode
            assert ui.clock_label(time.time()) == time.strftime("%H:%M")
            assert ui.clock_label(0) == "--:--"
            from unittest.mock import Mock, patch
            manager = wireless.Manager.__new__(wireless.Manager)
            manager.dbus = Mock(DBusException=RuntimeError, ObjectPath=str, ByteArray=bytes)
            manager.dbus.Dictionary = lambda obj, signature: obj
            manager.dev = "/device"
            manager.manager = Mock()
            manager.manager.AddAndActivateConnection2.return_value = ("/new", "/active", {})
            manager.interface = Mock()
            manager.address=Mock(return_value=b'192.0.2.1')
            manager.prop = Mock(side_effect=["/other", "/current", "/previous", 2, "/active", False])
            with patch.object(time, "sleep"):
                assert manager.connect(panel.nets[0], "x"*8)[0] == "已连接并保存"
                manager.interface.return_value.Save.assert_called_once()
                manager.prop = Mock(side_effect=["/other", "/current", "/previous", 4, "/"])
                assert manager.connect(panel.nets[0], "x"*8)[0].startswith("连接失败")
                manager.interface.return_value.Delete.assert_called_once()
                manager.manager.ActivateConnection.assert_called_once_with("/previous", "/device", "/")
                manager.prop = Mock(side_effect=["/other", "/current", "/previous", 4, "/external"])
                assert manager.connect(panel.nets[0], "x"*8)[0].startswith("连接失败")
                manager.manager.ActivateConnection.assert_called_once()
            print("PASS: simulated wireless profile save and failure recovery")
            with patch.object(display, "power_device", return_value=None):
                monitor = display.Display()
                assert not monitor.press(1, 1)
                assert monitor.press(0, 3) == "shutdown"
                assert monitor.consume()
            from test_foundations import verify
            verify(ui)
            print("PASS: timeout choices, stock exit, password cancellation, clock and power guard")
        finally:
            os.chdir(cwd)


if __name__ == "__main__":
    main()
