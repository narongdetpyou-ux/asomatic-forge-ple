# Copyright 2026 Asomatic Forge contributors. Apache License 2.0.
"""Pictures for the model: a drawing, a scan, a photo or a chart, one page of a
PDF, or a picture inside an office file; the whole of it, or one region enlarged.

In the dev runs of 22 Dec 2026 three of five tasks gave drawings or records as
pictures. The harness could not show one, so the model wrote scripts that decode
them pixel by pixel. That took a third of what the five tasks cost.

`view` runs in the harness and hands the file to a process of its own, this same
file as a script: a broken or a huge picture costs one tool call, never the
harness, which may serve several tasks at a time.
"""

import asyncio
import base64
import dataclasses
import io
import json
import math
import os
import re
import sys
import tempfile
import zipfile
from typing import Any

TYPES = (".png", ".jpg", ".jpeg", ".tif", ".tiff", ".gif", ".bmp", ".webp")  # files that are nothing but a picture
FORMATS = ("PNG", "JPEG", "GIF", "BMP", "TIFF", "WEBP", "PPM", "JPEG2000")  # what may be opened, whatever the file's name says
# A picture as the model gets it. Gemini reads one with at most 1,120 tokens and
# Claude with one for each 750 pixels, so more pixels would not show more.
LONG, AREA = 1920, 2_600_000
GROWN, TIMES = 1200, 4.0  # a small region is enlarged up to this many pixels, and this many times
DPI = 600  # the finest a PDF page is drawn
MOST_PIXELS = 250_000_000  # of a picture that is opened
MEMORY, SECONDS = 3 << 30, 40  # of the process that opens it
_turns = asyncio.Semaphore(1)  # one at a time: the container of the second stage has 4 GB


class Unshown(Exception):  # pylint: disable=g-bad-exception-name
  """A picture that cannot be shown. The text is for the model."""


@dataclasses.dataclass
class Picture:
  """A picture in the form a request needs, and what it shows in words."""

  data: str  # base64
  mime: str
  size: tuple[int, int]  # in pixels, as it is sent
  about: str

  @property
  def url(self) -> str:
    return f"data:{self.mime};base64,{self.data}"


def region_of(region: Any) -> list[float]:
  """The region as [left, top, right, bottom] in percent, or Unshown."""
  if region in (None, [], ""):
    return [0.0, 0.0, 100.0, 100.0]
  if isinstance(region, str):  # some models send the list as text
    region = [x for x in re.split(r"[\s,;\[\]()]+", region) if x]
  try:
    box = [float(x) for x in region]
  except (TypeError, ValueError):
    box = []
  if len(box) == 4 and all(0 <= x <= 1 for x in box):  # shares instead of percent
    box = [100 * x for x in box]
  if len(box) != 4 or not (0 <= box[0] < box[2] <= 100 and 0 <= box[1] < box[3] <= 100):
    raise Unshown("region must be [left, top, right, bottom] in percent of the whole picture, each from 0 to 100, such as [50, 0, 100, 40]")
  return box


async def view(file: bytes, name: str, page: Any = 1, region: Any = None) -> Picture:
  """The picture in `file`, ready for the model. Raises Unshown when there is none."""
  box = region_of(region)
  try:
    page = int(page or 1)
  except (TypeError, ValueError):
    raise Unshown("page must be a whole number") from None
  with tempfile.TemporaryDirectory(prefix="picture_") as folder:
    source, target = os.path.join(folder, "in"), os.path.join(folder, "out")
    with open(source, "wb") as f:
      f.write(file)
    async with _turns:
      # it needs no key, so it gets none
      process = await asyncio.create_subprocess_exec(
          sys.executable, "-I", os.path.abspath(__file__), source, target, str(page), *map(str, box),
          stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
          env={"PATH": os.environ.get("PATH", ""), "LANG": "C.UTF-8"}, cwd=folder)
      try:
        said, _ = await asyncio.wait_for(process.communicate(), SECONDS)
      except asyncio.TimeoutError:
        raise Unshown(f"opening it took longer than {SECONDS} s") from None
      finally:
        if process.returncode is None:
          process.kill()
          await process.wait()
    try:
      told = json.loads(said)
    except ValueError:
      raise Unshown("it could not be opened: it is damaged or too large") from None
    if told.get("error"):
      raise Unshown(told["error"])
    with open(target, "rb") as f:
      data = base64.b64encode(f.read()).decode()
  return Picture(data, told["mime"], tuple(told["size"]), words(name, told, page, box))


# A picture and a PDF page of a few dots, to see whether this container can open any.
PROOFS = {
    "png": base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg=="),
    "pdf": b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n"
           b"3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 72 72]>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF\n",
}
_proved: dict[str, str] = {}


async def proved() -> dict[str, str]:
  """What opening one of each kind says here: "ok", or what is wrong. Tried once."""
  for kind, file in PROOFS.items():
    if kind not in _proved:
      try:
        await view(file, kind)
        _proved[kind] = "ok"
      except (Unshown, OSError) as exc:
        _proved[kind] = str(exc)
  return _proved


def words(name: str, told: dict[str, Any], page: int, box: list[float]) -> str:
  """What a picture shows: the file, its size, the region and the scale."""
  text = name
  if told["pages"] > 1 or told["kind"] != "picture":
    text += {"pdf": ", page ", "picture": ", page ", "office": ", picture "}[told["kind"]] + f"{page} of {told['pages']}"
  text += f" ({told['full']})"
  if box != [0.0, 0.0, 100.0, 100.0]:
    text += ", the region " + ", ".join(f"{x:g}" for x in box) + " (left, top, right, bottom in percent)"
  if told["scale"] < 0.67:
    text += f", scaled down to {told['scale']:.0%} (view one region at a time to read small text)"
  return text


# --- the process that opens the file ---------------------------------------------


def scale_of(w: float, h: float) -> float:
  """How much w x h grows, or shrinks, to fit into what a model reads."""
  return min(LONG / max(w, h), math.sqrt(AREA / (w * h)))


def pdf_page(path: str, page: int, box: list[float]) -> tuple[Any, dict[str, Any]]:
  import pypdfium2  # pylint: disable=g-import-not-at-top
  pdf = pypdfium2.PdfDocument(path)
  if not 1 <= page <= len(pdf):
    raise Unshown(f"it has {len(pdf)} page(s): there is no page {page}")
  try:
    pdf.init_forms()  # what is filled into a form shows as well
  except Exception:  # pylint: disable=broad-except
    pass
  leaf = pdf[page - 1]
  w, h = leaf.get_size()
  left, top, right, bottom = (x / 100 for x in box)
  scale = min(scale_of(w * (right - left), h * (bottom - top)), DPI / 72)
  image = leaf.render(scale=scale, crop=(w * left, h * (1 - bottom), w * (1 - right), h * top)).to_pil()
  # 150 dots an inch show 8-point text; a sheet drawn coarser needs a closer look
  return image, {"kind": "pdf", "pages": len(pdf), "full": f"{w / 72:.3g} x {h / 72:.3g} inches", "scale": scale * 72 / 150}


def office_picture(path: str, page: int) -> tuple[Any, int]:
  """(the page-th picture inside an office file, how many there are)"""
  with zipfile.ZipFile(path) as z:
    inside = [i for i in z.infolist() if re.search(r"/media/[^/]+$", i.filename)]
    inside.sort(key=lambda i: [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", i.filename)])
    found = [i for i in inside if i.filename.lower().endswith(TYPES)]
    if not 1 <= page <= len(found):
      raise Unshown(f"it is an archive or office file with {len(found)} picture(s) that can be shown" + (
          f", and {len(inside) - len(found)} in other formats" if len(inside) > len(found) else ""))
    if found[page - 1].file_size > 200 << 20:
      raise Unshown("the picture in it is too large")
    return io.BytesIO(z.read(found[page - 1])), len(found)


def picture(source: Any, page: int, box: list[float]) -> tuple[Any, dict[str, Any]]:
  from PIL import Image, ImageFile, ImageOps  # pylint: disable=g-import-not-at-top
  Image.MAX_IMAGE_PIXELS = None  # checked here instead
  ImageFile.LOAD_TRUNCATED_IMAGES = True  # a scan without its last bytes still shows the rest
  image = Image.open(source, formats=FORMATS)
  pages, full = getattr(image, "n_frames", 1), image.size
  if not 1 <= page <= pages:
    raise Unshown(f"it has {pages} page(s): there is no page {page}")
  if page > 1:
    image.seek(page - 1)
    full = image.size
  if full[0] * full[1] > MOST_PIXELS:
    raise Unshown(f"it has {full[0]} x {full[1]} pixels, too many to open; cut or shrink it with a script first")
  image = ImageOps.exif_transpose(image)
  w, h = full = image.size
  left, top = math.floor(w * box[0] / 100), math.floor(h * box[1] / 100)
  right, bottom = max(left + 1, math.ceil(w * box[2] / 100)), max(top + 1, math.ceil(h * box[3] / 100))
  image = image.crop((left, top, right, bottom))
  w, h = image.size
  scale = scale_of(w, h)
  if scale > 1:
    scale = max(1.0, min(scale, TIMES, GROWN / max(w, h)))
  if image.mode.startswith(("I", "F")):  # more than 8 bits a pixel: the range that is used becomes 0 to 255
    if image.mode.startswith("I;"):
      image = image.convert("I")  # Pillow has no range for each byte order of 16 bits
    low, high = image.getextrema()
    image = image.convert("F").point(lambda v: v * (255 / ((high - low) or 1)) + (-low * 255 / ((high - low) or 1))).convert("L")
  elif image.mode == "1":
    image = image.convert("L")
  elif image.mode not in ("L", "RGB", "RGBA"):
    image = image.convert("RGBA" if "A" in image.mode or "transparency" in image.info else "RGB")
  size = max(1, round(w * scale)), max(1, round(h * scale))
  if size != (w, h):
    image = image.resize(size, Image.Resampling.LANCZOS, reducing_gap=3.0)
  return image, {"kind": "picture", "pages": pages, "full": f"{full[0]} x {full[1]} pixels", "scale": scale}


def packed(image: Any) -> tuple[bytes, str]:
  """(its bytes, their type): on white, grey when it has no colour, and as PNG
  unless a JPEG is much smaller."""
  from PIL import Image, ImageChops  # pylint: disable=g-import-not-at-top
  if image.mode == "RGBA":
    white = Image.new("RGBA", image.size, "white")
    white.alpha_composite(image)
    image = white
  if image.mode != "L":
    image = image.convert("RGB")
    red, green, blue = image.split()
    if max(ImageChops.difference(red, green).getextrema()[1], ImageChops.difference(green, blue).getextrema()[1]) <= 8:
      image = green
  png, jpeg = io.BytesIO(), io.BytesIO()
  image.save(png, "PNG")
  if png.tell() > 400_000:
    image.save(jpeg, "JPEG", quality=85, subsampling=0)
    if jpeg.tell() < 0.7 * png.tell():
      return jpeg.getvalue(), "image/jpeg"
  return png.getvalue(), "image/png"


def show(source: str, target: str, page: int, box: list[float]) -> dict[str, Any]:
  with open(source, "rb") as f:
    head = f.read(1024)
  if b"%PDF-" in head:
    image, told = pdf_page(source, page, box)
  elif head[:4] == b"PK\x03\x04":
    data, count = office_picture(source, page)
    image, told = picture(data, 1, box)
    told.update(kind="office", pages=count)
  else:
    image, told = picture(source, page, box)
  data, mime = packed(image)
  with open(target, "wb") as f:
    f.write(data)
  return {**told, "size": list(image.size), "mime": mime}


def main() -> None:
  import resource  # pylint: disable=g-import-not-at-top
  resource.setrlimit(resource.RLIMIT_AS, (MEMORY, MEMORY))
  source, target, page, *box = sys.argv[1:]
  try:
    told = show(source, target, int(page), [float(x) for x in box])
  except Unshown as exc:
    told = {"error": str(exc)}
  except ImportError as exc:
    told = {"error": f"this harness cannot open such a file here ({exc})"}
  except MemoryError:
    told = {"error": "it is too large to open"}
  except Exception as exc:  # pylint: disable=broad-except
    what = str(exc).replace(source, "the file")[:200]
    told = {"error": "it is no picture, PDF or office file that can be opened" if type(exc).__name__ == "UnidentifiedImageError"
                     else f"it could not be opened ({type(exc).__name__}: {what})"}
  print(json.dumps(told))


if __name__ == "__main__":
  main()
