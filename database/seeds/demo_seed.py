#!/usr/bin/env python3
"""Demo data seed script for local development."""

from __future__ import annotations

import asyncio

from app.seed import seed_demo_data


if __name__ == "__main__":
    asyncio.run(seed_demo_data())
