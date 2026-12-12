# -*- coding: utf-8 -*-
"""lab/run_life.py —— 在 lab 里单独跑，不动主库

    py -3.15 lab\run_life.py
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for sub in ('', 'core', 'geo', 'society', 'plugins'):
    p = os.path.join(ROOT, sub)
    if p not in sys.path:
        sys.path.insert(0, p)

from template import Loader, load_tables       # noqa: E402
from plugin import Ctx                          # noqa: E402

sys.path.insert(0, HERE)
import life                                     # noqa: E402

ld = Loader(os.path.join(ROOT, 'defs'))
ld.t.update(load_tables(os.path.join(ROOT, 'data')))
ld.t.update(load_tables(HERE))

ctx = Ctx(ld, None, None, None)
ctx.seed = 20261208
life.Life().run(ctx)