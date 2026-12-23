# Copyright 2026 Asomatic Forge contributors. Apache License 2.0.
"""A file from the task's container is opened in a process of its own: a broken
or a huge one costs one call, never the harness, which may serve several tasks
at a time. One such process runs at a time, because the container of the second
stage has 4 GB."""

import asyncio
import importlib
import os
import sys

MEMORY = 3 << 30  # of such a process
_turns = asyncio.Semaphore(1)


async def run(module: str, args: list[str], folder: str, seconds: float) -> bytes | None:
  """What `main(args)` of one of our modules prints in a process that works in
  `folder`, or None when it had not ended after `seconds`. It needs no key, so
  it gets none."""
  async with _turns:
    process = await asyncio.create_subprocess_exec(
        sys.executable, "-I", os.path.abspath(__file__), module, *args,
        stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
        env={"PATH": os.environ.get("PATH", ""), "LANG": "C.UTF-8"}, cwd=folder)
    try:
      return (await asyncio.wait_for(process.communicate(), seconds))[0]
    except asyncio.TimeoutError:
      return None
    finally:
      if process.returncode is None:
        process.kill()
        await process.wait()


def main() -> None:
  import resource  # pylint: disable=g-import-not-at-top
  resource.setrlimit(resource.RLIMIT_AS, (MEMORY, MEMORY))
  sys.path.append(os.path.dirname(os.path.abspath(__file__)))  # last, so that no name of ours hides a library's
  importlib.import_module(sys.argv[1]).main(sys.argv[2:])


if __name__ == "__main__":
  main()
