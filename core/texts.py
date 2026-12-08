# -*- coding: utf-8 -*-
"""台词包(P1-4):全部台词集中在 texts.json,缺失键/坏文件回退内置默认。
config["texts_file"] 指定台词包文件名(默认 texts.json,放 exe/项目根旁边,
源码模式=项目根,frozen=exe旁)。台词只在启动时读一次(改包重启生效)。

值约定:列表 = 随机取一句;字符串 = 固定一句。模板占位符:
  {n}      文件数(打嗝/错误台词)
  {reason} 失败原因(错误台词)
字段含义见 功能说明.md "台词包" 一节,用户可照抄默认值改写玩梗。
"""
import json
import random

from core import config as cfgmod

DEFAULTS = {
    # —— 单击互动(P0-6) ——
    "head_pat": ["呼噜呼噜~", "摸摸头,好开心~", "耳朵后面也要摸~"],
    "belly_tickle": ["哈哈哈,好痒!", "噗哈哈哈~别挠啦!", "肚子不是这么挠的啦!"],
    "roll_combo": ["看我的打滚绝技!", "转~圈~圈~", "晕了晕了…"],
    # —— 投喂演出 ——
    "hover_prompt": ["松手喂给素龙~"],
    "flight_word": ["啊呜!"],
    "chew_wait": ["嚼…嚼…嚼…"],
    "pat_after": ["摸摸小肚子,好饱呀~"],
    "burp_lines": ["嗝~ {n}个文件进回收站啦,可反悔哦",
                   "嗝~ 稳稳收进回收站了,{n}个,随时可反悔~",
                   "嗝~ {n}个都进回收站咯,后悔了可以还原~",
                   "嗝~ 收好啦!回收站里躺着{n}个,可反悔哦~"],
    # —— 因料而食(P1-8):按食料类型 / 超大文件 ——
    "food_image": ["咔嚓咔嚓,脆脆的~"],
    "food_media": ["好大一口,嚼了好久~"],
    "food_code": ["有点涩……不过挺有嚼劲"],
    "food_archive": ["嘎嘣脆!"],
    "food_empty": ["唔,没味道……"],
    "food_folder": ["套餐!好吃!"],
    "big_bite": ["好大一坨!多嚼几下~"],
    # —— 拒绝 / 失败 ——
    "reject_usb": ["U盘/网络盘的文件素龙不敢吃,怕真删~"],
    "reject_nonlocal": ["素龙只吃本地文件~"],
    "error_none": ["呸!吃不下…"],
    "error_all": ["呸!没吃下去:{reason}"],
    "error_some": ["噗~{n}个没吃下去:{reason}"],
    # —— 待机呓语(P1-1) ——
    "idle_murmur": ["呼…呼…", "唔…好饱…", "梦到好多好吃的…",
                    "zzz…", "嗯…再睡一会儿…"],
    # —— 首次欢迎 / 问候(P1-7) ——
    "welcome_line1": ["我是素龙~把文件拖给我,帮你收进回收站!"],
    "welcome_line2": ["点我的头可以摸摸~"],
    "welcome_back": ["你回来啦~"],
    "greeting_morning": ["早上好~今天也元气满满哦!"],
    "greeting_noon": ["午安~记得按时吃饭呀!"],
    "greeting_afternoon": ["下午好~要不要来点下午茶?"],
    "greeting_evening": ["晚上好~今天辛苦啦!"],
    "greeting_night": ["这么晚还不睡?早点休息好不好~"],
    # —— 托盘提示 ——
    "tray_reset": ["挪回右下角啦~"],
    "tray_dock_on": ["贴边吸附开启,拖到边上试试~"],
    "tray_dock_off": ["贴边吸附已关闭"],
    "tray_presence_on": ["全屏时会躲起来啦~"],
    "tray_presence_off": ["全屏隐藏已关闭"],
    "tray_size_small": ["变小一只啦~"],
    "tray_size_same": ["还是原来大小~"],
    "tray_size_large": ["变大一只啦~"],
    "tray_autostart_on": ["开机自启已开启~"],
    "tray_autostart_off": ["开机自启已关闭"],
    "tray_autostart_fail": ["自启设置失败,权限不足?"],
    "tray_sound_on": ["音效开启,处处有声音啦~"],
    "tray_sound_off": ["音效已静音,安静睡觉~"],
}


def load(cfg: dict) -> dict:
    """读台词包(启动时一次):exe/项目根旁的 texts.json 按键覆盖内置默认;
    文件缺失/写坏 JSON/类型不对 → 整包回退内置默认,绝不抛异常。"""
    merged = {k: list(v) for k, v in DEFAULTS.items()}
    name = (cfg or {}).get("texts_file") or "texts.json"
    path = cfgmod.ROOT / str(name)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            for k, v in data.items():
                if isinstance(v, list):
                    merged[k] = [str(x) for x in v]
                elif v is not None:
                    merged[k] = [str(v)]
    except (OSError, ValueError, AttributeError):
        pass
    return merged


def fmt(line: str, n=None, reason=None) -> str:
    """模板占位符替换"""
    if n is not None:
        line = line.replace("{n}", str(n))
    if reason is not None:
        line = line.replace("{reason}", str(reason))
    return line


def pick(texts: dict, key: str, n=None, reason=None, rng=None) -> str:
    """随机取一句并替换占位符;键缺失回退内置默认"""
    lines = texts.get(key) or DEFAULTS.get(key) or [""]
    line = (rng or random).choice(lines)
    return fmt(line, n=n, reason=reason)
