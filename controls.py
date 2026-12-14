"""Session-local acceptance register. No filesystem or model access."""
from __future__ import annotations

import csv
import hashlib
import io
import json
import posixpath
import stat
import zipfile
import zlib
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from graphlib import TopologicalSorter
from pathlib import PurePosixPath


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def safe_name(name):
    return (isinstance(name, str) and 0 < len(name) <= 512
            and not name.startswith("/") and "\\" not in name
            and all(part not in ("", ".", "..") for part in name.split("/"))
            and all(ord(c) >= 32 for c in name))


def unpack(data: bytes) -> dict[str, bytes]:
    """Bounded in-memory inspection. Never extract an archive on the host."""
    files = {}
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        if len(z.filelist) > 512 or sum(i.file_size for i in z.filelist) > 32_000_000:
            raise ValueError("ZIP exceeds inspection budget")
        for i in z.filelist:
            if i.is_dir():
                continue
            if (not safe_name(i.filename) or i.filename in files
                    or stat.S_ISLNK(i.external_attr >> 16) or i.flag_bits & 1):
                raise ValueError("unsafe or duplicate member")
            files[i.filename] = z.read(i)
    if not files or not all(v.strip() for v in files.values()):
        raise ValueError("empty archive/member")
    return files


def pack(files: dict[str, bytes]) -> bytes:
    buff = io.BytesIO()
    with zipfile.ZipFile(buff, "w") as z:
        for name, data in sorted(files.items()):
            if not safe_name(name):
                raise ValueError("unsafe member")
            z.writestr(zipfile.ZipInfo(name), data, compress_type=zipfile.ZIP_DEFLATED)
    data = buff.getvalue()
    unpack(data)
    return data


def reject_constant(value):
    raise ValueError("invalid numeric literal")


def strict_object(items):
    result = dict(items)
    if len(result) != len(items):
        raise ValueError("ambiguous duplicate JSON field")
    return result


def rows(name, data):
    if name.lower().endswith(".csv"):
        reader = csv.DictReader(io.StringIO(data.decode("utf-8-sig")), strict=True)
        fields = reader.fieldnames or []
        if not fields or len(set(fields)) != len(fields) or any(not k.strip() for k in fields):
            raise ValueError("invalid header")
        records = list(reader)
        if not records or any(None in r or None in r.values() for r in records):
            raise ValueError("missing or ragged rows")
        return records
    if name.lower().endswith(".json"):
        obj = json.loads(data, parse_float=Decimal, parse_constant=reject_constant, object_pairs_hook=strict_object)
        if not isinstance(obj, (dict, list)) or not obj:
            raise ValueError("expected nonempty JSON object or array")
        return obj if isinstance(obj, list) else [obj]
    raise ValueError("unsupported table")


def check_file(name, data):
    if not data.strip():
        raise ValueError("empty file")
    ext = PurePosixPath(name).suffix.lower()
    if ext in (".json", ".csv"):
        rows(name, data)
    elif ext in (".xlsx", ".docx", ".pptx"):
        if "[Content_Types].xml" not in unpack(data):
            raise ValueError("invalid Office package")
    elif ext == ".pdf" and not data.startswith(b"%PDF-"):
        raise ValueError("invalid PDF header")
    elif ext == ".py":
        compile(data, "<candidate>", "exec")  # syntax only, never execute
    elif ext in (".txt", ".md"):
        data.decode("utf-8-sig")


@dataclass(frozen=True)
class Link:
    """A handoff between keyed tables. Match keys or reconcile values."""
    upstream: str
    downstream: str
    key: str
    foreign: str
    value: str = ""
    other: str = ""

    def check(self, files):
        left = rows(self.upstream, files[self.upstream])
        right = rows(self.downstream, files[self.downstream])
        index = {}
        for r in left:
            key = tag(r[self.key])
            if key in index:
                raise ValueError("duplicate source id")
            index[key] = r
        for r in right:
            source = index[tag(r[self.foreign])]
            if self.value or self.other:
                a, b = Decimal(str(source[self.value])), Decimal(str(r[self.other]))
                if not a.is_finite() or not b.is_finite() or a != b:
                    raise ValueError("inconsistent numeric value")


def tag(x):
    if x is None or not str(x).strip():
        raise ValueError("missing id")
    return str(x).strip()


@dataclass(frozen=True)
class Contract:
    instruction: str
    target: str
    parts: tuple[str, ...]
    requirements: tuple[str, ...]
    edges: tuple[tuple[str, str], ...] = ()
    links: tuple[Link, ...] = ()
    unresolved: tuple[str, ...] = ()

    def __post_init__(self):
        if not self.target or not self.instruction.strip():
            raise ValueError("unknown target or empty instruction")
        if len(set(self.parts)) != len(self.parts) or not all(map(safe_name, self.parts)):
            raise ValueError("non-canonical member list")
        if not self.archive and self.parts != (posixpath.basename(self.target),):
            raise ValueError("single-file contract mismatch")
        if any(n not in self.parts for e in self.handoffs for n in e):
            raise ValueError("unbound interface")

    @property
    def archive(self):
        return self.target.lower().endswith(".zip")

    @property
    def handoffs(self):
        return self.edges + tuple((x.upstream, x.downstream) for x in self.links)

    def order(self):
        # Cyclic handoffs require a joint pass. They stay connected in the register.
        graph = {p: set() for p in self.parts}
        for src, dst in self.handoffs:
            graph[dst].add(src)
        try:
            return tuple(TopologicalSorter(graph).static_order())
        except ValueError:
            return self.parts


@dataclass(frozen=True)
class Review:
    revision: str
    verdict: str
    reason: str


@dataclass(frozen=True)
class Inspection:
    revision: str
    problems: tuple[str, ...]
    passed: tuple[str, ...]
    invalidated: tuple[str, ...]
    observed: tuple[str, ...]
    unknown: tuple[str, ...]
    pending: tuple[str, ...]

    @property
    def status(self):
        return "FAIL" if self.problems else "NOT EVALUATED" if self.unknown else "PASS"


@dataclass(frozen=True)
class Candidate:
    source: str
    data: bytes
    report: Inspection
    review: Review | None

    @property
    def reviewed(self):
        r = self.review
        return bool(r and r.revision == self.report.revision and r.verdict == "PASS"
                    and r.reason.strip() and self.report.status == "PASS")

    @property
    def rank(self):
        # No invented proxy for the official grade. Prefer complete, reviewed work.
        return (self.reviewed, self.report.status == "PASS", not self.report.problems,
                len(self.report.passed), -len(self.report.problems))


class Register:
    def __init__(self, plan: Contract, source: str):
        self.plan = plan
        self.source = source
        self.hashes = {}
        self.accepted = {}
        self.best = None
        self.current = None
        self.history = []
        self.recheck = set()

    def observe(self, files):
        now = {k: digest(v) for k, v in files.items()}
        dirty = {k for k in self.hashes.keys() | now.keys() if self.hashes.get(k) != now.get(k)}
        changed = dirty.copy()
        while True:
            downstream = {b for a, b in self.plan.handoffs if a in dirty}
            if downstream <= dirty:
                break
            dirty.update(downstream)
        invalid = sorted(dirty.intersection(self.accepted))
        # A syntax pass cannot re-establish a dependency after its producer changed.
        # Fresh content, re-production against current inputs, or an exact
        # return to a known revision is required for downstream components.
        self.recheck.update(set(invalid) - changed)
        self.recheck.difference_update(changed)
        for k in invalid:
            del self.accepted[k]
        self.hashes = now
        return tuple(invalid)

    def inspect(self, data: bytes, source: str, produced=None) -> Inspection:
        self.current = None
        problems, passed, unknown = [], [], list(self.plan.unresolved)
        if source != self.source:
            self.best = None
            self.accepted.clear()
            problems.append("source revision changed or unreadable")
        files = {}
        if data:
            try:
                files = unpack(data) if self.plan.archive else {self.plan.parts[0]: data}
            except (ValueError, RuntimeError, zipfile.BadZipFile, zlib.error, OSError, EOFError):
                problems.append("invalid archive")
        if not files:
            problems.append("missing deliverable")
        invalidated = self.observe(files)
        if produced in self.plan.parts and produced in files:
            self.recheck.discard(produced)
        if self.best and source == self.best.source and data == self.best.data:
            self.recheck = set(self.best.report.pending)
        unknown.extend("recheck " + name for name in sorted(self.recheck))
        if not self.plan.parts or not self.plan.requirements:
            unknown.append("incomplete acceptance plan")
        if self.plan.archive and files.keys() - set(self.plan.parts):
            unknown.append("members outside plan need review")
        for name in self.plan.parts:
            if name not in files:
                problems.append("missing " + name)
                continue
            try:
                check_file(name, files[name])
                passed.append(name)
            except (ValueError, SyntaxError, csv.Error, RuntimeError, zipfile.BadZipFile,
                    InvalidOperation, zlib.error, EOFError, OSError):
                problems.append("invalid " + name)
        blocked = (set(self.plan.parts) - set(passed)) | self.recheck
        for link in self.plan.links:
            try:
                link.check(files)
            except (KeyError, ValueError, TypeError, InvalidOperation, csv.Error):
                problems.append(f"reconcile {link.upstream} -> {link.downstream}")
                blocked.add(link.downstream)
        for _ in self.plan.parts:
            blocked.update(b for a, b in self.plan.handoffs if a in blocked)
        if source == self.source:
            self.accepted = {k: self.hashes[k] for k in passed if k not in blocked}
        revision = digest((digest(repr(self.plan).encode()) + source + digest(data)).encode())
        record = Inspection(revision, tuple(problems), tuple(passed), invalidated,
                            tuple(sorted(files)), tuple(unknown), tuple(sorted(self.recheck)))
        self.history.append(record)
        self.current = record
        return record

    def checkpoint(self, data, source, review=None):
        report = self.current
        expected = digest((digest(repr(self.plan).encode()) + source + digest(data)).encode())
        if (not report or expected != report.revision or not report.observed
                or source != self.source or not report.passed):
            return None
        candidate = Candidate(source, data, report, review)
        # Do not erase a recorded review by checkpointing identical bytes.
        if self.best and self.best.data == data and self.best.review and not review:
            return self.best
        if self.best is None or candidate.rank >= self.best.rank:
            self.best = candidate
        return candidate

    def restore(self, source):
        return self.best if self.best and self.best.source == source == self.source else None
