# -*- coding: utf-8 -*-
"""生成"别人可以下载"的素龙安装包(zip):
    dist/素龙_安装包_LS-x.y.z.zip
内容(发布规范:包内只放程序+用户文档,不放需求/开发文档):
    素龙.exe(PyInstaller onefile,单文件免安装)
    + 使用说明.txt(功能介绍)
    + 更新日志.txt(本版本更新了什么,来自仓库根 更新日志.md)
前提:先运行 tools/build_exe.py 生成 dist/素龙.exe
版本号:单一来源 core/version.py;发布前先在 更新日志.md 顶部补本版内容
"""
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from core.version import VERSION_TAG  # noqa: E402

DIST = ROOT / "dist"

README = """罗曼城·素龙 —— 使用说明
============================

【这是什么】
一只吃文件的桌面小素龙:把文件/文件夹拖到它身上,它会演出一段"吃文件"
动画,然后文件进入【回收站】(随时可还原,不会真删)。

【怎么运行】
双击"素龙.exe"即可,无需安装 Python 或任何运行库。
- 系统要求:Windows 10 / 11 x64
- 若 Windows SmartScreen 弹出"未知发布者"提示:点"更多信息" -> "仍要运行"
  (程序未做数字签名,属正常提示)
- 若提示"已被策略阻止/智能应用控制":说明这台电脑开启了智能应用控制
  (新装 Win11 常见)。路径:设置 -> 隐私和安全性 -> Windows 安全中心
  -> 应用和浏览器控制 -> 智能应用控制设置 -> 关闭(注意:该功能关闭后
  无法重新开启,请自行权衡;Win10 和多数升级安装的 Win11 没有此开关)
- 配置数据(位置/大小/开关)保存在 exe 旁边的 config.json,删掉即恢复默认

【功能速览】
- 投喂:拖文件/文件夹到素龙身上 -> 吃掉 -> 进回收站(被占用会吐回);
  因料而食:图片/音视频/代码/压缩包/文件夹的台词与咀嚼节奏各不相同
- 单击互动:点头部=摸头(爱心);点肚皮=挠痒痒;2.5秒内连点5次=打滚彩蛋
- 待机小动作:趴窝时每15~40秒做个小动作(呼吸/Zzz/伸懒腰/啃吐司…)
- 贴边隐藏:拖到屏幕左/右/上/下边缘自动吸附;鼠标离开1秒左右藏进去,
  鼠标贴边唤出;拖着文件碰到它也会滑出来接住
- 隐身(开会/投屏):**托盘图标左键单击**即可隐身/恢复;PowerPoint 放映
  等演示模式会自动躲起来(托盘可关)
- 音效:咀嚼/吞咽/打嗝/摸头等轻柔音效,托盘"音效"可一键静音
- 首次启动素龙会举牌欢迎你;每次出现按时间问候(早安/午安/晚安…)
- 其它程序全屏或切到别的虚拟桌面时,素龙会自动躲起来
- 托盘图标(屏幕右下角):重置位置 / 大小三档 / 贴边吸附开关 /
  全屏隐藏开关 / 隐身 / 自动隐身开关 / 开机自启 / 音效开关 / 退出
- 自定义台词:exe 旁边新建 texts.json 即可改写素龙的全部台词(缺键回退默认)

【常见问题】
Q: 关掉窗口怎么退出?       A: 右键托盘图标 -> 退出
Q: 文件去哪了?             A: 回收站,右键"还原"即可放回原处
Q: 换电脑/重装后数据在哪?   A: 全在 exe 旁边的 config.json,拷走即带走
Q: 玩游戏全屏时素龙还在?    A: 会自动躲起来;若个别老游戏未识别全屏,
                               可在托盘临时关闭"贴边吸附"或退出
Q: 开会投屏不想被看到?      A: 左键点托盘图标一键隐身,再点恢复

罗曼城 · 素龙 {ver}
"""


def read_version() -> str:
    return VERSION_TAG


def main():
    ver = read_version()
    exe = DIST / "素龙.exe"
    if not exe.exists():
        raise SystemExit("dist/素龙.exe 不存在,请先运行 tools/build_exe.py")
    out = DIST / f"素龙_安装包_{ver}.zip"
    readme = README.format(ver=ver)
    # 更新日志:单一来源 仓库根/更新日志.md(发布前先在顶部补本版内容)
    changelog_path = ROOT / "更新日志.md"
    changelog = changelog_path.read_text(encoding="utf-8") \
        if changelog_path.exists() else None
    if changelog is None:
        print("[zip] 警告: 仓库根没有 更新日志.md,包内将不含更新日志")
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        z.write(exe, "素龙.exe")
        z.writestr("使用说明.txt", readme)
        if changelog:
            z.writestr("更新日志.txt", changelog)
    size_mb = out.stat().st_size / 1024 / 1024
    exe_mb = exe.stat().st_size / 1024 / 1024
    print(f"[zip] 完成: {out}")
    print(f"[zip] 体积 {size_mb:.1f} MB(zip内exe约{exe_mb:.1f}MB,解压后使用)")


if __name__ == "__main__":
    main()
