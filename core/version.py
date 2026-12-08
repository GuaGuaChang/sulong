# -*- coding: utf-8 -*-
"""版本号单一来源(发布规范见 发布规范.md):
- VERSION     : 数字版本号(major.minor.patch)
- VERSION_TAG : 对外标签(LS-x.y.z,LS=罗曼城)
所有打包产物(exe版本资源/绿色包名/安装包名/托盘提示)一律从本文件取值,
改版本只改这里,然后依次跑 build_exe.py -> build_zip.py / build_installer.py。
"""
VERSION = "1.1.0"
VERSION_TAG = f"LS-{VERSION}"
APP_NAME = "罗曼城·素龙"
