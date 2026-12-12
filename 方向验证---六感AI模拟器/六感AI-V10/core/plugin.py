# -*- coding: utf-8 -*-
"""插件协议 · 让数据、逻辑、入口三件事互不认识

一条硬规矩：**插件之间不许 import 彼此。**
要交换东西，只走 ctx.shared。想加一块新领域（宗门、傀儡、丹药、阵法），
就在 plugins/ 下扔一个文件，run_all.py 自己会捡起来。

    plugins/
      agriculture.py   —— 种地
      sect.py          —— 宗门与灵脉
      qi.py            —— 灵力折算
      (你下次想加的傀儡.py，不用改任何既有文件)

数据在 data/ 与 defs/，都是纯文本表，改完不用碰代码。
"""

import importlib
import os
import sys


class Plugin:
    """所有插件的爹。继承它，填三个类属性，就完事。"""

    NAME = ''        # 唯一名，用于 --off 关掉它
    TITLE = ''       # 打印用的中文名
    ORDER = 100      # 越小越先跑
    NEEDS = ()       # 需要哪几张表，缺了就不跑

    def prepare(self, ctx):
        """可选。拿数据、算前置。"""
        pass

    def run(self, ctx):
        """必做。返回一个 dict 给人看，也给下一个插件看（进 ctx.out）。"""
        return {}


class Ctx:
    """一次运行的全部上下文。插件只许从这里拿东西。"""

    def __init__(self, defs, world, book, geo):
        self.defs = defs
        self.world = world
        self.book = book
        self.geo = geo
        self.shared = {}   # 插件之间唯一的通信方式
        self.out = {}      # 每个插件的返回值

    def rows(self, tbl):
        return self.defs.rows(tbl)

    def table(self, tbl):
        return {r.s('项'): r.f('值') for r in self.defs.rows(tbl)}


class Registry:
    def __init__(self):
        self.plugins = []

    def discover(self, folder):
        folder = os.path.abspath(folder)
        if folder not in sys.path:
            sys.path.insert(0, folder)
        before = set(sys.modules)
        for fn in sorted(os.listdir(folder)):
            if not fn.endswith('.py') or fn.startswith('_'):
                continue
            mod = importlib.import_module(fn[:-3])
            for obj in vars(mod).values():
                if (isinstance(obj, type) and issubclass(obj, Plugin)
                        and obj is not Plugin):
                    self.plugins.append(obj())
        self.plugins.sort(key=lambda p: (p.ORDER, p.NAME))
        return self

    def off(self, names):
        self.plugins = [p for p in self.plugins if p.NAME not in names]
        return self

    def only(self, names):
        self.plugins = [p for p in self.plugins if p.NAME in names]
        return self

    def run(self, ctx, quiet=False):
        for p in self.plugins:
            missing = [t for t in p.NEEDS if t not in ctx.defs.t]
            if missing:
                print('  [跳过] %s：缺表 %s' % (p.NAME, '、'.join(missing)))
                continue
            if not quiet:
                print()
                print('─' * 78)
                print('  ▸ %s' % (p.TITLE or p.NAME))
                print('─' * 78)
            p.prepare(ctx)
            ctx.out[p.NAME] = p.run(ctx)
        return ctx.out