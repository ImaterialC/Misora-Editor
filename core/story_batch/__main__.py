#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Module entry point for `python -B -m core.story_batch`."""
from __future__ import annotations

import sys

from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())
