# Copyright 2026 Asomatic Forge contributors. Apache License 2.0.
"""What the task asks for, what was really read, and what the files say.

Code takes the requirements from the task's own words, follows which project
files the agent's commands read, and compares both with the saved deliverables.
Nothing here calls a model, opens a file or runs a command: the harness hands in
the text. What code cannot decide is `not_checked`, never passed or failed, and
the model's word is not a check.

The parts share the IDs of `Evidence`: R1.. requirements, S1.. sources, F1..
findings. A finding belongs to one version of a file and goes when it changes.
"""

from __future__ import annotations

import bisect
import collections
import csv
import functools
import io
import itertools
import json
import math
import posixpath
import re
from dataclasses import dataclass, field, replace
from fnmatch import fnmatch
from typing import Any, Collection, Iterator

import crosscheck
import forge
import guards
import owncheck
import reader
from guards import xl_cells as _xl_cells
from quantities import (NOT_OK, VALUE, WORD, Claim, about, apart, case, claims, clean, comparable, compare, dims, key_unit, key_words,
                        measure, number, recompute, ridden, unit_of, untrue)


@dataclass
class Requirement:
  id: str
  kind: str  # file, folder, type, member, part, formulas, limit, given, calc or format
  quote: str  # the task's exact words
  at: int  # where they start in the instruction
  file: str = ""  # the file it is about, as an absolute path or an archive member
  what: str = ""  # the part's kind and name, the quantity or the file type
  op: str = ""  # <= or >= of a limit
  value: float | None = None
  unit: str = ""
  tolerance: str = ""  # only when the task states one
  said: str = ""  # the whole sentence, when what it asks for depends on more than the words quoted


@dataclass
class SourceRef:
  """A project file. `state` says what the commands prove, not what the model says."""
  id: str
  path: str
  sig: str = ""  # size and time of the version seen
  state: str = "listed"  # listed, unknown, opened, extracted, or own (the agent wrote it anew); cited once a deliverable names it too
  parts: list[str] = field(default_factory=list)  # what was read, when it was not all
  how: str = ""  # the command that proves the state
  cited_in: list[str] = field(default_factory=list)
  score: float = 0.0  # how much of the task's vocabulary its text has, for its length

  def unread(self) -> bool:
    """Whether nothing speaks for its having been read."""
    return self.state == "listed" or self.state == "unknown" and not self.how


@dataclass
class Finding:
  id: str
  rank: int  # 0 missing, 1 changes a verdict or breaks a value, 2 method, 3 source, 4 wording
  kind: str
  status: str  # confirmed, uncertain, resolved or not_checked
  problem: str
  file: str = ""
  where: str = ""
  requirement: str = ""  # the requirement's ID
  task_quote: str = ""
  file_quote: str = ""
  other_quote: str = ""  # the other side of a conflict
  method: str = ""  # how it was checked
  version: str = ""  # the file version it holds for
  topic: str = ""  # what it is about, when that stays the same while its words change
  others: tuple[str, ...] = ()  # the other files it rests on

  def key(self) -> tuple[str, ...]:
    return (self.kind, self.topic) if self.topic else (self.kind, self.file, self.requirement, self.where, self.problem)


# --- the task's own words ---------------------------------------------------------

READ = 60_000  # characters of an instruction that are read for what it asks; the public ones have at most 15,000

_EXT = ("docx|doc|xlsx|xlsm|xls|csv|tsv|pdf|md|txt|json|geojson|zip|tar\\.gz|tgz|dxf|dwg|ifc|step|stp|stl|pptx|xml|html?|ya?ml"
        "|ipynb|py|png|jpe?g|svg|tex|eml|msg|log")
_FILE = re.compile(r"[`'\"\u201c\u2018]([^`'\"\u201d\u2019\n\\]{1,160}?\.(?:" + _EXT + r"))[`'\"\u201d\u2019]"
                   r"|(?<![\w.\-/])((?:\.{0,2}/)?(?:[\w.\-]{1,80}/){0,12}[\w\-][\w.\-]{0,120}\.(?:" + _EXT + r"))(?![\w\-/])", re.I)
_FOLDER = re.compile(r"[`'\"\u201c]((?:/|\./)?(?:[\w.\-]{1,80}/){1,12})[`'\"\u201d]"
                     r"|[`'\"\u201c]([\w.\-]{1,80})[`'\"\u201d]\s+(?:sub)?(?:folder|directory)\b"
                     r"|\b(outputs?|deliverables?|submissions?|results)\s+(?:sub)?(?:folder|directory)\b", re.I)
_JUDGE_HEAD = re.compile(r"\b(?:judged|graded|grading|scor(?:ed|ing)|evaluat\w+|assess\w+|marking|rubric)\b", re.I)
_OUT_HEAD = re.compile(r"\b(?:deliverables?|outputs?|what (?:to|you) (?:\w+ ){0,4}(?:submit|deliver|produce|hand in|write|return)"
                       r"|submission|where to (?:put|save|write)|to (?:be )?(?:submit|deliver|produce)\w*)\b", re.I)
_OUT_LABEL = re.compile(r"\W*(?:(?:expected|required)\s+)?(?:deliverables?|outputs?)\b[^.:\n]{0,40}:", re.I)  # "Deliverables: a memo and ..."
_IN_HEAD = re.compile(r"\b(?:inputs?|provided|given|sources?|references?|data ?room|documents?|materials?|background|situation"
                      r"|context|files? (?:you have|supplied|in the)|what you (?:have|are given))\b", re.I)
# the verb nearest before a name decides: only the forms that ask for the file
_MAKES = re.compile(r"\b(?:save|write|produce|create|deliver|submit|export|generate|prepare|upload|place|put|update|revise|issue"
                    r"|return|name|call|title|hand in|build|compile|draft|fill (?:in|out)|complete|send|goes? (?:in|into|to|under)"
                    r"|saved|written|writes|produced|delivered|submitted|placed|named|called|titled|returned|uploaded|exported"
                    r"|expects?|(?:outputs?|deliverables?|results?)(?: files?)?(?= ?:| is| are| to| must| shall| should))\b", re.I)
_TAKES = re.compile(r"\b(?:per|like|matching|match(?:es)?|against|compar\w+|respond\w*|template|(?:copy|contents?|cells|tabs?|part) of"
                    r"|(?:listed|given|shown|defined|described|stated|set out) (?:in|by)|as in|according to|follow\w*"
                    r"|agree\w* with|consistent with|based on|next to|alongside|read|open|use|using|provided|supplied|issued"
                    r"|attached|from|see|review|load|refer\w*)\b", re.I)
# "save the review memo to X": a word of what is saved, not what is done with X
_THING = re.compile(r"review|load|template|following|references?|provided|supplied|issued|attached|open|use", re.I)
_OWNED = re.compile(r"\b(?:the|an?|your|this|its|each|every|our)\s+(?:[\w\-]+\s+){0,2}$", re.I)
_TO = re.compile(r"\b(?:to|as|into|named|called|titled)\s+[`'\"\u201c*(]*$", re.I)
# "do not write X", "everything except X and Y": right before a name; \ue003\ue002... stands for a file named before it
_NOT_THIS = re.compile(r"(?:\b(?:not|never|no need (?:to|for)|without|instead of|rather than|except(?: for)?|exclud(?:e|es|ing)|other than|apart from"
                       r"|avoid|skip|omit|leave out|drop|delete|remove)\b|n['\u2019]t\b)\s+(?:(?:also|even|just|simply|\w+ing)\s+)?"
                       r"(?:(?:write|save|create|produce|submit|deliver|make|overwrite|edit|modify|change|alter|touch|send|add|include|use|put|return|issue|need|want)\s+)?"
                       r"(?:(?:anything|it|them|this|results?|the|an?|any|your|my|its|in|into|to|over|as|for|separate|new|old|extra|file|copy|called|named)\s+){0,4}"
                       r"(?:\ue003\ue002*[`'\"\u201d*)]*\s*(?:,\s*(?:and\s|or\s)?|and\s|or\s|nor\s)\s*(?:(?:the|an?)\s+)?[`'\"\u201c*(]*)*[`'\"\u201c*(]*$", re.I)
_NOT_NEEDED = re.compile(r"[`'\"\u201d*)]*\s+(?:is|are)\s+(?:not|no longer)\s+(?:\w+\s+)?(?:required|needed|wanted|necessary)\b", re.I)
_NEGATED = re.compile(r"\b(?:not|never|no|cannot)\b|n['\u2019]t\b", re.I)
# "a colleague will write X"
_THEY_MAKE = re.compile(r"\b(?:colleagues?|clients?|contractors?|owners?|vendors?|suppliers?|team|department|office|they|he|she|someone(?: else)?|others?|we|i)\s+"
                        r"(?:\w+\s+){0,2}?(?:will|is going to|are going to|plans? to)\s+(?:\w+\s+)?(?:write|produce|prepare|send|make|issue|provide|create|supply"
                        r"|draft|compile|return|add|submit|deliver)\b[^,;:]*$", re.I)
_TURNED = re.compile(r"\b(?:convert\w*|transform\w*|turn\w*|translate\w*|merge\w*|combin\w+|zip|pack\w*|bundle\w*|compress\w*|collect\w*)\b"
                     r"[^;]*\b(?:in)?to\s+(?:an?\s+|the\s+)?(?:\w+\s+){0,2}?[`'\"\u201c*(]*$", re.I)
# "report them in X", "record your assumptions in X", but not "summarise the data in X"
_NOTED = re.compile(r"(?:^|[.;:,!?]\s|\b(?:and|then|also|please|must|should|shall|to|or)\s)\W*(?:\w+ly\s+)?"
                    r"(?:(?:report|record|document|log|store|capture|present)\s+(?:the|them|it|this|these|those|all|everything|your)"
                    r"|(?:summari[sz]e|list|describe|explain|note|state|give|show)\s+(?:them|it|this|these|those|everything|your))\b"
                    r"[^;]*\b(?:in|into|to|as)\s+(?:an?\s+|the\s+)?(?:\w+\s+){0,2}?[`'\"\u201c*(]*$", re.I)
_PLACED = re.compile(r"\b(?:in|into|under|inside|at|on)\s+(?:the\s+)?[`'\"\u201c*(]*$", re.I)
_OPTIONAL = re.compile(r"\b(?:optional(?:ly)?|not required|if you (?:like|want|wish|choose)"
                       r"|may (?:also )?(?:write|add|include|save|provide|submit))\b", re.I)
# such a file may rightly be missing: wide on purpose, for it only keeps a finding from being sure
_DEPENDS = re.compile(r"\b(?:if|unless|in case|as needed|where needed|optional\w*|may|can|could|(?:not?|never|without)|(?:later|future|next|subsequent) (?:phase|stage|step|revision|date)"
                      r"|(?:clients?|contractors?|owners?|vendors?|suppliers?|manufacturers?|checkers?|reviewers?|inspectors?|others?|they|he|she)\s+(?:\w+\s+){0,3}?"
                      r"(?:will|must|shall|should|has to|have to|is to|are to))\b", re.I)
_EXAMPLE = re.compile(r"(?:\bdefault(?:s to)?|\be\.g\.|\bfor example,?|\bsuch as)\W{0,4}$", re.I)
_OUT_FOLDER = re.compile(r"^(?:\./)?(?:outputs?|out|deliverables?|submissions?|results?|exports?|answers?)/", re.I)
_ARCHIVE_TALK = re.compile(r"\b(?:contain(?:s|ing)?|(?:zip|pack|bundle) (?:them|it|these|the|your)|at (?:its|the) (?:root|top)|at the archive root|inside"
                           r"|(?:these|following|exactly)\s+(?:\w+\s+)?files?)\b", re.I)
_TYPES = {"docx": r"word", "xlsx": r"excel|spreadsheet", "pdf": r"pdf", "pptx": r"power ?point|slide deck", "csv": r"csv",
          "dxf": r"dxf", "md": r"markdown"}
_AS_TYPE = re.compile(r"\b(?:give|send|submit|deliver|issue|provide|produce|write|prepare|return|save|export|hand|put|format)\w*\b"
                      r"[^.;\n]{0,60}?\b(?:as|in|into)\s+an?\s+(?:\w+\s+){0,2}?(?:" + "|".join(f"(?P<{k}>{v})" for k, v in _TYPES.items())
                      + r")\b(?:\s+(?:document|doc|file|memo\w*|report|letter|workbook|format|table|deck))?", re.I)
_OF_TYPE = re.compile(r"\b(?:an?|one)\s+(?:[\w\-]+\s+){0,2}?(?:" + "|".join(f"(?P<{k}>{v})" for k, v in _TYPES.items())
                      + r")\s+(?:[\w\-]+\s+)?(?:document|doc|file|memo\w*|report|letter|workbook|summary|table|deck|spreadsheet)\b", re.I)
# a name in quotes, backticks or bold; \ue001\ue002... stands for one while patterns look around it
_ONE = re.compile(r"`([^`\n]{1,80})`|\"([^\"\n]{1,80})\"|\u201c([^\u201d\n]{1,80})\u201d|\*\*([^*\n]{1,80})\*\*")
_LIST = r"(\ue001\ue002*(?:\s*(?:,\s*and|,|and|&|or|/|;)\s*\ue001\ue002*)*)"
_KIND_WORDS = {"sheet": r"(?:work)?sheets?|tabs?", "column": r"columns?|column headers?|headers?|fields?",
               "section": r"sections?|headings?|chapters?", "layer": r"layers?", "key": r"keys?"}
_PART = [(kind, re.compile(r"\b(?:" + words + r")\b(?:\s+(?!per\b|as\b|from\b|in\b)[\w-]+){0,3}?[\s:(]*" + _LIST, re.I),
          re.compile(r"(\ue001\ue002*)\s+(?:" + words + r")\b", re.I),
          re.compile(r"\b(?i:" + words + r")\b[^.:\ue001]{0,30}:\s*((?:[A-Z][A-Z0-9_\-]+|[a-z]+(?:_[a-z0-9]+)+)"
                     r"(?:,\s*(?:and\s+)?(?:[A-Z][A-Z0-9_\-]+|[a-z][a-z0-9_]+))+)"))
         for kind, words in _KIND_WORDS.items()]
_BOLD_ITEM = re.compile(r"\W{0,6}(\ue001\ue002*)(?=\s*(?:[:(\u2013\u2014-]|\ue001|$))\s*:?\s*" + _LIST + "?")
_OF_FORMAT = re.compile(r"\[Content_Types\]|(?:.*/)?_rels/|(?:word|xl|ppt|docProps)/")  # what a .docx, .xlsx or .pptx is made of
_PART_FILES = {"sheet": ("xlsx", "xlsm", "xls"), "column": ("xlsx", "xlsm", "xls", "csv", "tsv", "docx", "md", "pdf"),
               "section": ("docx", "md", "pdf", "txt", "html", "tex"), "layer": ("dxf", "dwg", "ifc", "geojson"),
               "key": ("json", "geojson", "yaml", "yml", "xlsx", "csv")}
# A part, a type, a length or formulas are read only from a plain demand: a miss costs less than a demand turned
# around. With one of these words a sentence may say the opposite of what it seems to say, and nothing is read from it.
_TURNS = re.compile(r"\b(?:not|no|nor|never|none|nothing|neither|without|cannot|except\w*|exclud\w+|other than|apart from|aside from|but|instead|rather|unlike"
                    r"|unless|if|only when|whether|otherwise|avoid\w*|omit\w*|skip\w*|drop\w*|remov\w+|delet\w+|strip\w*|leav(?:e|es|ing)|left|gone|replac\w+"
                    r"|renam\w+|merg\w+|hid(?:e|den)|obsolete|supersed\w+|optional\w*|you (?:may|can|could|might)|reject\w*|fail\w*|penal\w+|los(?:e|es|ing)"
                    r"|deduct\w*|unnecessary|incomplete|out of scope)\b|n['\u2019]t\b", re.I)
# somebody else's file, or a report on one
_THEIRS = re.compile(r"\w['\u2019]s\b|s['\u2019]\s|\b(?:their|his|her|existing|original|old|older|previous|former|current|received|sent|gave|given|provided|supplied"
                     r"|attached|submitted|clients?|vendors?|contractors?|suppliers?|designers?|whether|why|how|where|explain\w*|review\w*|audit\w*|compar\w+"
                     r"|comment\w*|critique\w*|from)\b", re.I)
_DEMAND = re.compile(r"(?:^\W*|[;,:]\s+|\b(?:and|then|also|please|to)\s+)(?:save|write|produce|create|deliver|submit|export|generate|prepare|provide|make|build|compile"
                     r"|draft|return|put|place|add|insert|include|use|keep|give|send|issue|set up|convert|turn|transform|record|report)\b"
                     r"|\b(?:must|shall|should|needs?|requires?|required|has to|have to|is to|are to|expects?|wants?|asks? for)\b", re.I)
_FILL = (r"(?:(?:an?|the|these|those|its|own|following|at least|exactly|also|both|one|two|three|four|five|six|seven|eight|\d+|separate|second|third|final|additional|extra"
         r"|new|output|required|mandatory|named|called|titled)\s+)*")
_AS_NOUN = re.compile(r"export|issue|place|return|name|title|draft|build|update|call|upload", re.I)  # "the SCADA export"
_WHOSE = re.compile(r"\b(?:the|an?|this|its|their|our|your|last|latest|previous)\s+(?:[\w\-]+\s+)?$", re.I)
_INSIDE = re.compile(r"[^.;:\n]{0,40}?\b(?:in|of|from|to|into)\s+(?:the\s+)?(?:\w+\s+){0,2}?[`'\"\u201c*]*", re.I)  # "sheet X of" x.xlsx
# what may stand right before the words that name a part. \ue003 is a file's name and \ue001 another name, both masked.
_PART_LEADS = re.compile(
    # "must have the columns", "needs a sheet", "add a sheet"
    r"(?:\b(?:must|shall|should|has to|have to|needs? to|is to|are to|will)\s+(?:also\s+|each\s+|all\s+)?(?:have|contain|include|carry|hold|list|use|show|provide)"
    r"|\b(?:needs?|requires?)|(?:^\W*|[;,:]\s+|\b(?:and|then|also|please|to)\s+)(?:add|insert|include|create|provide|set up))\s+" + _FILL + "$"
    # "r.csv with the columns", "b.xlsx, sheet", "r.csv (columns", and "sheet A with columns"
    r"|(?P<after>[\ue001\ue003])\ue002*[\s*)]*(?:[,:;(\u2014\u2013-]+\s*)?(?:(?:and|plus)\s+)?"
    r"(?:(?:(?!(?:on|of|about|for|in|to|from|against|at|by)\b)[\w-]+\s+){0,4}?(?:with|containing|including|having)\s+)?" + _FILL + "$"
    # "write a workbook with sheets"
    r"|(?:^\W*|[;,:]\s+|\b(?:and|then|also|please|to)\s+)(?:save|write|produce|create|deliver|submit|export|generate|prepare|provide|make|build|compile|draft)\s+"
    r"(?:an?|one)\s+(?:[\w-]+\s+){0,3}(?:workbook|spreadsheet|table|file|csv|json|drawing|register|schedule|report|memo|document),?\s+(?:with|containing|including|having)\s+"
    + _FILL + "$", re.I)
_PART_FIRST = re.compile(r"[\W_]*(?:(?:required|the|output|mandatory)\s+)*", re.I)  # "Sheets `A`, `B`", "Required layers: ..."
_PASTED = re.compile(r"\b(?:not|no|never|don['\u2019]t)\s+(?:be\s+)?(?:hard-?\s?cod\w+|past\w+)(?:\s+(?:values?|numbers?|results?|totals?))?", re.I)
_LIVE = re.compile(r"\b(?:live|working|native|real|traceable|visible)\s+(?:excel\s+)?formulas?\b|\bformulas?\s+(?:must|should|shall)\s+(?:be|stay|remain)\s+(?:live|visible|intact|traceable)\b"
                   r"|\b(?:with|use|using|keep|include)\s+(?:the\s+)?(?:excel\s+)?formulas\b(?!\s+(?:in|from|of|given|on|per|shown|below|above|for|that|which)\b)", re.I)
_SIZE = re.compile(r"\b(?:at most|no more than|not more than|maximum(?: of)?|max\.?|up to|under|not exceed(?:ing)?|within)\s+"
                   r"(?P<n>\d[\d,]*(?:\.\d+)?)\s*(?P<u>MB|words?|pages?|files?)\b(?!\s+of\s+(?:the|its|your)\b)", re.I)
# what may stand beside a length that is the whole file's: anything else names a part of it, and code does not measure parts
_OF_ALL = frozenset("""a an the it its this that your of be is in at to and with must should shall may not exceed exceeding keep limit limited longer more than long length
total overall whole entire complete short brief concise one single page word design technical final write prepare produce save deliver submit provide give send issue draft
as or less fewer max maximum most up no memo memorandum report document file note narrative paper text findings result results""".split())
_CALC = re.compile(r"\b(?:calculate|compute|determine|derive|estimate|evaluate|work out|recalculate|recompute)(?:\s+and\s+\w+(?:\s+available)?)?\s+"
                   r"(?:the\s+|an?\s+|each\s+|its\s+)?(?!which\b|what\b|how\b|whether\b|if\b|all\b|every\b)([A-Za-z][\w'\-]*(?:\s+[A-Za-z][\w'\-]*){0,7}?)"
                   r"(?=\s*[.,;:()]|\s+(?:for|at|of the|using|per|from|under|by|with|in|on|and|that|which|to|over|against)\b|\s*$)", re.I)
_GIVEN = re.compile(r"\b(?:use|using|assum\w+|take|taken as|given|adopt|design for|specified)\s[^.;\n]{0,60}$"
                    r"|(?:\b(?:is|are)\b|[=:])\s*[^.;\n]{0,30}$", re.I)
_AT_MOST = re.compile(r"(?:\b(?:not (?:be )?(?:exceed|greater than|more than|larger than)|at most|no more than|not more than|no greater than"
                      r"|maximum(?: of)?|limit(?:ed)? (?:to|of)|less than|below|up to|capped at)|[\u2264<])\s*$", re.I)
_AT_LEAST = re.compile(r"(?:\b(?:at least|no less than|not less than|not be less than|minimum(?: of)?|no fewer than|greater than|above)|[\u2265>])\s*$", re.I)
_GRADED = re.compile(r"\b(?:toleranc\w*|score\w*|credit\w*|grader|graded|reward\w*|accuracy)\b", re.I)
_VAGUE = frozenset("following quantity number thing item everything make available data answer output file task".split())
_FIXED = re.compile(r"\b(?:answer|respond|reply|return|output|final (?:answer|message|reply))\b[^.\n]{0,60}?\b(?:only|exactly|nothing else|just)\b"
                    r"[^.\n]{0,60}?\b(?:json|number|word|letter|line|value|yes or no|option|list|sentence|format)\b"
                    r"|\b(?:json only|no (?:other|extra|additional) text|no (?:commentary|explanations?|prose|preamble)|without any (?:other|additional|extra) text)\b"
                    r"|\b(?:answer|respond|reply|return|response|message|output)\b(?:\s+(?:must|should|shall|has to|is to|will))?\s+(?:be|with|in|as|contain)\s+"
                    r"(?:just\s+|only\s+|exactly\s+)?(?:an?|one|the)\s+(?:single\s+|one\s+)?(?:[\w\-]+\s+)?(?:number|integer|value|word|letter|line|json|sentence|list|option)\b"
                    r"(?!\s+(?:document|doc|file|memo\w*|report|format)\b)"
                    r"|\bformat (?:your|the) (?:\w+\s+)?(?:answer|response|reply|output) as\b"
                    r"|\b(?:end|finish|close|conclude) (?:your|the) (?:\w+\s+)?(?:answer|response|reply|message)\b[^.\n]{0,40}\bwith\b"
                    r"|\banswer\b[^.\n]{0,20}\b(?:as|in)\s+(?:\\\\?boxed\b|[`'\"](?![^`'\"\n]*\.[A-Za-z]{2,4}[`'\"]))"
                    r"|\b(?:answer|respond|reply|return|message)\b[^.\n]{0,80}\bnothing else\b", re.I)
_BREAK = re.compile(r"(?<!e\.g)(?<!i\.e)(?<!\bno)(?<!\bfig)(?<!\bsec)(?<!approx)(?<!\bvs)(?<!\bcf)[.!?;]\s+", re.I)


@dataclass
class _Block:
  at: int
  text: str  # line ends read as blanks, so that places stay the same
  kind: str  # head, item, row, text or code
  section: str
  role: str  # output, input or judging, from the headings above it


def _blocks(text: str) -> list[_Block]:
  """The instruction as headings, list items, table rows and paragraphs."""
  out, at, fence, stack, grows = [], 0, False, [], False
  lines = text[:READ].splitlines(keepends=True)
  for i, line in enumerate(lines):
    s, flat = line.strip(), re.sub(r"[\r\n]", " ", line)
    head = re.match(r"(#{1,6})\s+(.*)", s)
    lone = (not head and 3 < len(s) <= 70 and s[0].isupper() and not re.search(r"[.!?,;|]$", s)
            and (i == 0 or not lines[i - 1].strip()) and i + 1 < len(lines) and not lines[i + 1].strip())
    if s.startswith(("```", "~~~")):
      fence, kind = not fence, "code"
    elif fence:
      kind = "code"
    elif not s:
      kind = ""
    elif head or lone or re.fullmatch(r"\*\*[^*]{3,70}\*\*:?", s):
      level = len(head[1]) if head else 7
      stack = [h for h in stack if h[0] < level] + [(level, head[2] if head else s.strip("*: "))]
      kind = "head"
    elif s.startswith("|"):
      kind = "row"
    else:
      kind = "item" if re.match(r"(?:[-*+\u2022]|\(?\d{1,2}[.)]|\(?[a-z][.)])\s+\S", s) else "text"
    label = kind == "text" and not grows and _OUT_LABEL.match(s)
    if kind == "text" and grows:
      out[-1].text += flat
    elif kind:
      role = ""
      for _, title in stack:  # the last heading that says so
        role = ("judging" if _JUDGE_HEAD.search(title) else "output" if _OUT_HEAD.search(title)
                else "input" if _IN_HEAD.search(title) else role)
      out.append(_Block(at, flat, "item" if label else kind, stack[-1][1] if stack else "", "output" if label else role))
    grows = kind in ("item", "text")
    at += len(line)
  return out


@dataclass
class Named:
  """A file or folder the task names, and what the task does with it."""
  name: str
  at: int
  end: int
  role: str  # output, member, optional, unwanted, input or "" when the text does not say
  folder: bool = False


def _last_ask(before: str, pattern: re.Pattern[str]) -> re.Match[str] | None:
  """The last word that asks for something, but no noun such as "the export"."""
  return next((m for m in reversed(list(pattern.finditer(before)))
               if not (_AS_NOUN.fullmatch(m[0]) and _WHOSE.search(before[max(0, m.start() - 60):m.start()]))), None)


@functools.lru_cache(maxsize=512)
def _masked(text: str) -> str:
  """The text with each file name as \ue003\ue002... and any other name in quotes as
  \ue001\ue002..., so that no pattern reads a name as words; places stay the same."""
  out = list(text)
  for pattern, mark in ((_FILE, "\ue003"), (_ONE, "\ue001")):
    for m in pattern.finditer(text):
      if not any("\ue001" <= c <= "\ue003" for c in out[m.start():m.end()]):
        out[m.start():m.end()] = mark + "\ue002" * (m.end() - m.start() - 1)
  return "".join(out)


def _plain(sentence: str) -> bool:
  """Whether nothing in a sentence turns or bounds what it asks for. One of pages is not plain."""
  return len(sentence) <= 2000 and not _TURNS.search(_PASTED.sub(" ", _SIZE.sub(" ", sentence)))


def _asked(sentence: str, start: int, stop: int, kind: str, listed: bool, chained: bool) -> bool:
  """Whether a sentence, its names masked, plainly asks for the parts that its words
  from `start` to `stop` name. `listed` when it stands under a heading such as
  "Deliverables", `chained` when the part named right before was asked for."""
  before = sentence[:start]
  if not _plain(sentence) or _THEIRS.search(before):
    return False
  m = _PART_LEADS.search(before)
  if m and m["after"] == "\ue001":
    return chained
  if m or kind == "layer" and before.endswith("on "):
    return listed or bool(_DEMAND.search(before))
  return bool(_PART_FIRST.fullmatch(before)) and (listed or ":" in sentence[start:stop])


@functools.lru_cache(maxsize=4)  # asked for several times with the same instruction
def named(text: str) -> tuple[Named, ...]:
  """Every file and folder the instruction names, in its order."""
  blocks, out = _blocks(text), []
  for b in blocks:
    if b.kind == "code":
      continue
    spots = [(m, False) for m in _FILE.finditer(b.text)] + [(m, True) for m in _FOLDER.finditer(b.text)]
    stops = [x.span() for x in _BREAK.finditer(b.text)] if spots else []
    for m, folder in sorted(spots, key=lambda x: x[0].start()):
      group = next(i for i, g in enumerate(m.groups(), 1) if g)
      name, start, end = m[group].strip(), m.start(group), m.end(group)
      if re.match(r"(?i)https?:|www\.", name) or re.search(r"[<>{}*?\u2026]|\.\.\.", name) or _OF_FORMAT.match(name):
        continue
      # the sentence around the name, as far as it can matter
      before = b.text[max([start - 600, 0] + [x for _, x in stops if x <= start]):start]
      after = b.text[end:min([end + 300] + [x for x, _ in stops if x >= end])]
      makes = max((x.start() for x in (_last_ask(before, _MAKES), _NOTED.search(before)) if x), default=-1)
      to = _TO.search(before)
      takes = max((x.start() for x in _TAKES.finditer(before)
                   if not (to and _THING.fullmatch(x[0]) and _OWNED.search(before[max(0, x.start() - 60):x.start()]))), default=-1)
      turned = _NOT_THIS.search(_masked(before))
      spared = _NOT_NEEDED.match(after) or _THEY_MAKE.search(before) or turned and not _NEGATED.search(before[:turned.start()])
      lead = start < 60 and not re.sub(r"^(?:[-*+\u2022|#]+|\(?\w{1,2}[.)]|\s)*[*`'\"\u201c|]*", "", b.text[:start])
      if _OUT_FOLDER.match(name + "/" * folder):
        role = "output"
      elif makes > takes or _TURNED.search(before):
        role = "unwanted" if spared else "output"
      elif lead and (b.kind != "text" and b.role == "output" or b.kind == "head" and b.role != "input"
                     or re.match(r"[`'\"*]*\s+(?:must|shall|should|is to)\b", after)):
        role = "output"
      elif takes >= 0 or b.role == "input" or _PLACED.search(before):
        role = "input"
      elif b.role == "output" and b.kind in ("item", "row"):  # "1. **Memo** (`memo.docx`)"
        role = "" if spared else "output"
      else:
        role = ""
      if role == "output" and (_OPTIONAL.search(before) or _EXAMPLE.search(before)
                               or re.match(r"[`'\"\s,(]*(?:optional|not required|if (?:needed|useful|you))\b", after, re.I)):
        role = "optional"
      out.append(Named(name, b.at + start, b.at + end, role, folder))
  packs = {posixpath.basename(n.name).lower(): n for n in out if n.role == "output" and n.name.lower().endswith(forge.ARCHIVES)}
  if packs:
    talk = [b.text for b in blocks if b.role == "output" or any(p in b.text.lower() for p in packs)]
    first = min(n.at for n in out if posixpath.basename(n.name).lower() in packs)
    later = any(re.search(r"\b(?:zip|pack|bundle) (?:them|these|the|your)\b", t, re.I) for t in talk)
    if any(_ARCHIVE_TALK.search(t) for t in talk):
      for n in out:
        if (n.role == "output" and not n.folder and "/" not in n.name.strip("./") and (later or n.at > first)
            and not n.name.lower().endswith(forge.ARCHIVES)):
          n.role = "member"
    for pack in packs.values():  # "zip these files into x.zip: a.py, b.md"
      m = re.match(r"[`'\"\u201d*)]*\s*(?::|with|containing|holding)\s[^\n;]*?(?=[.!?](?:\s|$)|[\n;]|$)", text[pack.end:pack.end + 600])
      for n in out if m else []:
        if (pack.end < n.at < pack.end + m.end() and n.role in ("", "output") and not n.folder
            and not _MAKES.search(_masked(text[pack.end:pack.end + 600])[:n.at - pack.end])):
          n.role = "member"
  return tuple(out)


def base_folder(text: str, workdir: str) -> str:
  """The folder relative names are in: the one the task says it works in."""
  m = re.search(r"\b(?:working (?:in|directory(?: is)?|folder(?: is)?)|workspace(?: is)?)\s*:?\s*[`'\"]?(/[\w./\-]+)", text)
  return (m[1].rstrip("./") if m else workdir.rstrip("/")) or "/"


def output_folders(text: str, workdir: str) -> list[tuple[str, str]]:
  """The folders the task wants files in: (absolute path, quote)."""
  base, out = base_folder(text, workdir), []
  for n in named(text):
    path = posixpath.normpath(posixpath.join(base, n.name))
    if n.folder and n.role == "output" and path != posixpath.normpath(base) and path not in [p for p, _ in out]:
      out.append((path, text[n.at:n.end]))
  return out


def deliverables(text: str, workdir: str) -> list[tuple[str, str]]:
  """The files to produce that `forge.scope_paths` does not find: (absolute path, quote).

  These are bare names, paths such as `output/memo.docx` and full paths whose
  sentence misled it, but no archive member, no example and no file the task
  only reads. The caller drops those that exist at the start.
  """
  base, out, names = base_folder(text, workdir), [], named(text)
  known = [posixpath.normpath(p) for p in forge.scope_paths(text)]
  folders = [p for p, _ in output_folders(text, workdir)]
  bare = {posixpath.basename(p): p for p in forge.bare_paths(text, base)}
  bare = {k: v for k, v in bare.items() if not any(n.name == k and n.role in ("member", "optional", "unwanted") for n in names)}
  found = [(n.name, text[n.at:n.end]) for n in names if n.role == "output" and not n.folder] + [(k, k) for k in bare]
  for name, quote in sorted(found, key=lambda f: "/" not in f[0].strip("./")):  # a name with its folder tells more
    if "/" in name.strip("./"):
      path = posixpath.normpath(posixpath.join(base, name))
    else:
      path = bare.get(name) or posixpath.join(folders[0] if len(folders) == 1 else base, name)
    if not any(p == path or p.endswith("/" + name.lstrip("./")) for p in known):
      known.append(path)
      out.append((path, quote))
  return out


def find_quote(quote: str, text: str) -> tuple[int, int] | None:
  """Where the task says these words, or None. Blanks, quote marks and Markdown
  marks may differ; nothing else."""
  words = re.findall(r"\w+|[^\w\s`*\"'\u201c\u201d\u2018\u2019]", str(quote or ""))[:80]
  if len("".join(words)) < 4:
    return None
  m = re.search(r"(?<!\w)" + r"[\s`*\"'\u201c\u201d\u2018\u2019]*".join(map(re.escape, words)) + r"(?!\w)", text, re.I)
  return m.span() if m else None


def _ext(name: str) -> str:
  return posixpath.splitext(name)[1].lower().lstrip(".")


def _parts(b: _Block, book: bool) -> list[tuple[str, str, int, int, int, int]]:
  """The parts a block names: (kind, name, start, end, start and end of the words
  that name them). `book` when it is about a workbook."""
  tokens, mask = {}, list(b.text)
  for m in _ONE.finditer(b.text):
    tokens[m.start()] = (next(g for g in m.groups() if g).strip(" :"), m.end())
    mask[m.start():m.end()] = "\ue001" + "\ue002" * (m.end() - m.start() - 1)
  masked, out, used = "".join(mask), [], set()

  def take(kind, start, end, whole):
    for at in range(start, end):
      if at in tokens and at not in used:
        used.add(at)
        out.append((kind, tokens[at][0], at, tokens[at][1], *whole))

  if book and b.kind == "item":  # "* **Zones**: `zone_id`, `x0_ft`": a sheet and its columns
    m = _BOLD_ITEM.match(masked)
    if m and b.text.startswith("**", m.start(1)):
      take("sheet", *m.span(1), m.span())
      if m[2]:
        take("column", *m.span(2), m.span())
  for kind, after, ahead, plain in _PART:
    for m in list(after.finditer(masked)) + list(ahead.finditer(masked)):
      take(kind, *m.span(1), m.span())
    for m in plain.finditer(masked):
      for one in re.finditer(r"[\w\-]+", m[1]):
        if one[0] != "and":
          out.append((kind, one[0], m.start(1) + one.start(), m.start(1) + one.end(), *m.span()))
  # `id, document, clause` between one pair of marks are three columns
  out = [(kind, one.strip(" `"), *more) for kind, name, *more in out for one in (name.split(",") if kind in ("column", "key") else [name])]
  return [p for p in out if not _FILE.fullmatch(p[1]) and not re.search("[/`]", p[1]) and WORD.search(p[1]) and (p[0] != "sheet" or len(p[1]) <= 31)]


@functools.lru_cache(maxsize=256)
def _pattern(name: str, text: str) -> str:
  """The file names that a name in the task stands for: in LOADS_W.xlsx "for each
  wing W" the W is another word in each file."""
  plain = re.sub(r"[*`]", "", text)
  each = lambda word: re.fullmatch(r"[A-Z]|N+|X+|ID|NAME", word) and re.search(rf"\b(?:each|every|per|all|any)\b[^.\n]{{0,80}}?(?<![\w.-]){word}(?![\w.-])", plain)
  return "".join(r"[\w\-]+" if each(word) else re.escape(word) for word in re.split(r"([^A-Za-z0-9]+)", posixpath.basename(name)))


def requirements(text: str, workdir: str = "/", more: list[dict[str, Any]] | None = None) -> list[Requirement]:
  """The requirements code can read in the instruction, in its order, once each.

  `more` holds items from an extractor (none is called today). Each needs a
  quote that is really in the instruction: an item without one is dropped alone.
  """
  found: list[Requirement] = []

  def add(kind, at, end, **fields):
    found.append(Requirement("", kind, " ".join(text[at:end].split()), at, **fields))

  for path in forge.scope_paths(text):
    add("file", text.find(path), text.find(path) + len(path), file=path)
  for path, quote in deliverables(text, workdir):
    add("file", text.find(quote), text.find(quote) + len(quote), file=path)
  for path, quote in output_folders(text, workdir):
    add("folder", text.find(quote), text.find(quote) + len(quote), file=path)
  names = named(text)
  for n in names:
    if n.role == "member":
      add("member", n.at, n.end, file=n.name)

  outputs = [n for n in names if n.role in ("output", "member") and not n.folder and not n.name.lower().endswith(forge.ARCHIVES)]
  blocks = _blocks(text)
  headed = any(b.role == "output" for b in blocks)

  def owner(kind, start, end, until, added=None):
    """The output a part belongs to: "in x.csv" after its name, else the last one
    before it that can hold it, a table first; None when it is in another file."""
    for n in names:
      if start <= n.at < end + 80 and _INSIDE.fullmatch(text[min(end, n.at):n.at]):
        return n.name if n in outputs or added else None
    fit = [n for n in outputs if _ext(n.name) in _PART_FILES[kind] and n.at < until]
    fit = [n for n in fit if _ext(n.name) in _PART_FILES["sheet"] + ("csv", "tsv")] or fit if kind == "column" else fit
    return next((n.name for n in reversed(fit) if n.at < start), fit[0].name if fit else "")

  for b in blocks:
    if b.kind == "code" or b.role == "judging":
      continue
    asks, until = b.role != "input", b.at + len(b.text)  # what describes the inputs may give a value, and asks for nothing
    listed, stops, plain = b.role == "output", list(_BREAK.finditer(b.text)), _masked(b.text)

    def sentence(at):
      """Where the sentence around a place of this block starts and ends."""
      return max([0] + [x.end() for x in stops if x.end() <= at]), min([len(b.text)] + [x.start() for x in stops if x.start() >= at])

    def said(at, end, kind, **fields):
      first, stop = sentence(at)
      add(kind, b.at + at, b.at + end, said=" ".join(b.text[first:stop].split()), **fields)

    def near(first, stop):
      """The files named in a stretch of this block."""
      return [n for n in names if b.at + first <= n.at < b.at + stop and not n.folder]

    last, before = next((n for n in reversed(outputs) if n.at < until), None), (-1, -1)
    parts = _parts(b, last is not None and _ext(last.name) in _PART_FILES["sheet"]) if asks and (listed or not headed) else []
    for kind, name, start, end, first, stop in sorted(parts, key=lambda p: (p[4], p[2])):
      lead, close = sentence(first)
      if (first, stop) != before:  # each name of one list stands as the first
        chained = lead <= before[1] <= first and "\ue001" not in plain[before[1]:first]
        if not _asked(plain[lead:close], first - lead, stop - lead, kind, listed, chained):
          continue
      added = re.search(r"\b(?:add|insert)\s+" + _FILL + "$", plain[lead:first], re.I)
      file = owner(kind, b.at + first, b.at + stop, until, added)
      if file is None or not added and near(lead, first) and near(lead, first)[-1] not in outputs:
        continue
      before = (first, stop)
      said(start, end, "part", file=file, what=f"{kind} {name}")
    for m in [m for pattern in (_AS_TYPE, _OF_TYPE) for m in pattern.finditer(b.text)] if asks else ():
      ahead = plain[sentence(m.start())[0]:m.start()]
      if (m.re is _AS_TYPE or listed or _DEMAND.search(ahead)) and _plain(ahead + m[0]) and not _THEIRS.search(ahead):
        said(*m.span(), "type", what=next(k for k in _TYPES if m[k]))
    for m in [m for pattern in (_LIVE, _PASTED) for m in pattern.finditer(b.text)] if asks else ():
      first, stop = sentence(m.start())
      if ((listed or _DEMAND.search(plain[first:stop])) and _plain(plain[first:stop]) and not _THEIRS.search(plain[first:stop])
          and (not near(first, stop) or any(_ext(n.name) in _PART_FILES["sheet"] for n in near(first, stop)))):
        said(*m.span(), "formulas", file=owner("sheet", b.at + m.start(), b.at + m.end(), until) or "")
        break
    for m in _SIZE.finditer(b.text) if asks else ():
      first, stop = sentence(m.start())
      paper = ([n for n in near(first, m.start()) if n in outputs] or [n for n in near(m.end(), stop) if n in outputs]
               or [n for n in near(0, first) if n in outputs])[-1:]
      since = max([first] + [n.end - b.at for n in near(first, m.start())])
      beside = plain[since:m.start()] + " " + re.split(r"[,;.()](?:\s|$)", plain[m.end():stop])[0]
      own = {w for n in outputs for w in re.findall(r"[a-z]+", posixpath.splitext(n.name)[0].lower())}
      odd = [w for w in re.findall(r"[a-z]+", beside.lower()) if w not in _OF_ALL and w not in own]
      said(*m.span(), "limit", file=paper[0].name if paper else "", op="<=", what=" ".join(odd[:4]), value=number(m["n"])[0],
           unit=m["u"].lower().rstrip("s"))
    for m in _CALC.finditer(b.text) if asks else ():
      words = about(m[1])[0] - _VAGUE
      if words:
        add("calc", b.at + m.start(1), b.at + m.end(1), what=" ".join(m[1].split()))
    at = 0
    for c in claims(b.text):
      spot = b.text.find(c.text, at)
      if spot < 0 or not c.unit or not c.name:
        continue
      at, before = spot + len(c.text), b.text[max(0, spot - 80):spot]
      first = max([spot - 600, 0] + [x.end() for x in stops if x.end() <= spot])
      if _GRADED.search(b.text[first:min([at + 300] + [x.start() for x in stops if x.start() >= at])]):
        continue
      op = "<=" if _AT_MOST.search(before) else ">=" if _AT_LEAST.search(before) else ""
      if op and asks or not op and _GIVEN.search(before):
        add("limit" if op else "given", b.at + spot, b.at + at, what=" ".join(sorted(c.name)), op=op, value=c.value, unit=c.unit)
  m = _FIXED.search(text)
  if m:
    add("format", *m.span())
  for item in more or []:
    span = find_quote(item.get("quote", ""), text) if isinstance(item, dict) else None
    if span and item.get("kind") in ("file", "member", "part", "formulas", "limit", "given", "calc", "type", "format"):
      add(item["kind"], *span, file=str(item.get("file") or ""), what=str(item.get("what") or "")[:200])
  out, seen = [], set()
  for r in sorted(found, key=lambda r: (r.at, r.kind)):
    key = (r.kind, r.file.lower(), r.what.lower(), r.op, r.value, r.unit)
    if key not in seen:
      seen.add(key)
      r.id = f"R{len(out) + 1}"
      out.append(r)
  return out


# --- what the commands showed ------------------------------------------------------

RUN = 4  # words in a row that show a text was seen
_WORDS = re.compile(r"[^\W\d_]+|\d+(?:\.\d+)?")
_BLANK = frozenset(("none", "nan", "null", "nat"))
_PART_MARK = re.compile(r"^(?:### member: (?P<member>.+) \(\d+ bytes\)|## Sheet: (?P<sheet>.+)|--- page (?P<page>\d+) ---"
                        r"|## (?P<slide>slide\d+)\.xml)$", re.M)
_CUT = re.compile(r"^\[(?:truncated: kept|further (?:text|cells|slides|members) not read|sheet .* not read|not extracted|not shown"
                  r"|could not read)", re.M)
_NO_TEXT = re.compile(r"\A\s*\[(?:binary file|binary DXF|no PDF text reader|not extracted|not shown|could not read|missing)")
_LISTS = re.compile(r"^\s*(?:sudo\s+|time\s+)?(?:ls|find|tree|stat|du|file|echo|printf|mkdir|touch|basename|dirname|realpath|test|\[+"
                    r"|unzip\s+-\w*[lZ]\w*|zipinfo|tar\s+-?\w*t\w*|rm|chmod|cd|pwd|which|if|do|done|fi|then|exit)\b")
SHELLS = (".sh", ".bash")
SCRIPTS = SHELLS + (".py", ".js", ".ts", ".r", ".m", ".jl", ".pl", ".rb", ".awk", ".sql", ".ipynb")
_HERE = re.compile(r"(?<!<)<<-?[ \t]*(['\"]?)([\w-]+)\1")
_SAVED_TO = re.compile(r">>?[ \t]*['\"]?([^\s'\"<>|&;]+)|\btee[ \t]+(?:-a[ \t]+)?['\"]?([^\s'\"<>|&;]+)")  # the file an output goes to
_READS_ON = re.compile(r"\s-exec\b|\bxargs\b|`|\$\(")
_INLINE = re.compile(r"(\b(?:python3?|node|perl|Rscript)\s+(?:-\w+\s+)*-[ce]\s+)(?:\"((?:[^\"\\]|\\.)*)\"|'([^']*)')", re.S)
# a call in a script that may read the file named beside it
_READS = re.compile(r"(?<![a-z_])(?:open|read(?:[_.]?\w{1,20})?|load(?:s|txt|_workbook|_json|_yaml|_file|_text|_data|_csv|_pdf)?|i?glob|parse|run|call"
                    r"|check_output|check_call|popen|system|getoutput|document|presentation|\w{0,12}(?:reader|file)|extract_\w{1,12}|convert_from_path)\(", re.I)
_WRITES = re.compile(r"['\"][wax][bt]?\+?['\"]")  # the mode of an open() that does not read
_PREFIX = re.compile(r"(?m)^(?:==> )?(?:[^\n:]*/)?([^\n:/]+\.\w{1,5})(?=:\S| <==$)")  # the file that grep, or head for several, puts before its text
# "rev B" is a revision; "R1", "v2" and "issue 1" may be one, or a tag
_EDITION = re.compile(r"[\s_\-.(]+(?:(?:rev(?:ision)?|ver(?:sion)?|amend(?:ment)?)[\s_\-.]*(?P<sure>\d{1,3}(?:\.\d+)*|[A-Z])"
                      r"|(?:r|v|issue[\s_\-]?)(?P<maybe>\d{1,2}(?:\.\d+)?))(?=$|[\s_\-.)])", re.I)
# project/*/notes.md, *.pdf: a pattern of file names, not a product of two numbers
_WILD = re.compile(r"(?:[\w.\-*?\[\]]+/)+[\w.\-?\[\]]*\*?[\w.\-*?\[\]]*|(?<![\w)*])[\w.\-?\[\]]*\*[\w.\-?\[\]*]*\.[A-Za-z]\w{1,4}\b")
_CODE = re.compile(r"[A-Z0-9]{2,}(?:-[A-Z0-9]+)+")


def _words(text: str) -> list[str]:
  """The words and numbers of a text. Layout, marks and trailing zeros do not
  count, so printed cells match the sheet they came from."""
  return [word.rstrip("0").rstrip(".") if "." in word else word for word in _WORDS.findall(text.lower()) if word not in _BLANK]


def _grams(text: str) -> list[int]:
  """Each run of RUN words or numbers in a text, as hashes."""
  words = _words(text)
  return [hash(tuple(words[i:i + RUN])) for i in range(len(words) - RUN + 1)]


def _sections(text: str) -> list[tuple[str, str]]:
  """An extracted text by member, sheet, page or slide: (its name, its text)."""
  marks = list(_PART_MARK.finditer(text))
  if not marks:
    return [(f"page {i + 1}" if "\f" in text else "", page) for i, page in enumerate(text.split("\f")) if page.strip()]
  out = [("", text[:marks[0].start()])] if text[:marks[0].start()].strip() else []
  member = ""
  for m, after in zip(marks, marks[1:] + [None]):
    if m["member"]:
      member, name = m["member"], m["member"]
    else:
      name = (member + " " if member else "") + (m["sheet"] and f"sheet {m['sheet']}" or m["page"] and f"page {m['page']}" or m["slide"])
    out.append((name, text[m.end():after.start() if after else len(text)]))
  return out


def edition(path: str) -> tuple[str, str, bool]:
  """A file name without its revision mark, the mark, and whether it surely is one: ("s-101.pdf", "B", True)."""
  stem, ext = posixpath.splitext(posixpath.basename(path))
  marks = list(_EDITION.finditer(stem))
  if not marks:
    return stem.lower() + ext.lower(), "", False
  m = marks[-1]
  return (stem[:m.start()] + stem[m.end():]).lower().strip(" _-.") + ext.lower(), (m["sure"] or m["maybe"]).upper(), bool(m["sure"])


def _newer(a: str, b: str) -> bool:
  """Whether revision `a` comes after `b`; False when they are of two kinds."""
  if a[:1].isdigit() and b[:1].isdigit():
    return [int(x) for x in a.split(".")] > [int(x) for x in b.split(".")]
  return a.isalpha() and b.isalpha() and a > b


def _typed(command: str) -> tuple[str, str]:
  """The shell's part of a command and its scripts. The text of a heredoc that
  only goes to a document is in neither."""
  scripts: list[str] = []
  command = _INLINE.sub(lambda m: scripts.append(m[3] or re.sub(r"\\(.)", r"\1", m[2] or "")) or m[1], command)
  lines, out, i = command.split("\n"), [], 0
  ends: dict[str, list[int]] = {}
  for n, line in enumerate(lines):
    ends.setdefault(line.strip(), []).append(n)
  while i < len(lines):
    line, i = lines[i], i + 1
    out.append(line)
    here = _HERE.search(line)
    at = ends.get(here[2], []) if here else []
    stop = bisect.bisect_left(at, i)
    if stop == len(at):
      continue  # no heredoc, or one without an end
    takes = re.split(r"[|;&]", line[:here.start()])[-1]  # the command that gets the text
    to = _SAVED_TO.search(line) if re.search(r"\b(?:cat|tee)\b", takes) else None
    name = (to[1] or to[2]).lower() if to else ""
    if name.endswith(SHELLS) or not to and re.search(r"\b(?:ba|z)?sh\b", line):
      out += lines[i:at[stop]]
    elif not to or name.endswith(SCRIPTS):
      scripts += lines[i:at[stop]]
    i = at[stop] + 1
  return "\n".join(out), "\n".join(scripts)


def uses(command: str, script: bool = False) -> list[str]:
  """The parts of a command, or of a script, that may read a file. Without those
  that only list names, and without what a script says of a file: one named in a
  list of sources or in the text of a memo was not read."""
  shell, code = ("", command) if script else _typed(command)
  out = []
  for part in re.split(r"[;\n]|&&|\|\|?", shell):
    if part.strip() and (not _LISTS.match(part) or _READS_ON.search(part)):
      out.append(part.strip()[:2000])
  for line in code.split("\n"):
    if _READS.search(re.sub(r"\bopen\s*\(", "", line) if _WRITES.search(line) else line):
      out.append(line.strip()[:2000])
  return out


def _long_lines(text: str) -> frozenset[int]:
  """The lines of a text that have enough words to be known again, each as a hash."""
  return frozenset(hash(tuple(found)) for found in (guards.words(line)[:40] for line in text.split("\n") if len(line) >= 60) if len(found) >= 12)


TASK_TEXT = reader.TASK  # its file holds the same words as the instruction


class Sources:
  """The project files, and what the tools' output showed of each.

  The proof that a file was read is its own words in an output the model got.
  A name in a command proves less (`unknown`), a name in a listing nothing.
  """

  def __init__(self, task: str = ""):
    self.refs: dict[str, SourceRef] = {}
    self.commands: list[str] = []
    self.used: list[tuple[str, int]] = []  # parts of commands that may read a file
    self.seen: dict[int, int] = {}  # a run of words -> the number of the command that showed it
    self.words: dict[str, int] = {}  # a word or number -> the same
    self.heads: set[str] = set()  # the files whose names an output puts before their text
    self.readable: set[str] = set()  # the sources whose text could be compared
    self.texts: dict[str, str] = {}  # what `read` was given last
    self.shown: list[tuple[frozenset[int], list[float]]] = []  # of each output: its long lines, as hashes, and its numbers
    self.printed: set[str] = set()  # those whose text the harness itself gave the model
    self.own: set[str] = set()  # those that the agent has written anew to hand them in
    self.named: set[str] = set()  # those that a command names as something to read, of `used` as far as `counted`
    self.counted = 0
    self.task = set(_grams(task))
    self.task_words = {word for word in _words(task) if len(word) >= 5 and word.isalpha()}
    self.turn = 0  # see Evidence.stop

  def go_on(self, turn: int) -> None:
    """Ends work that began in an earlier turn."""
    if turn != self.turn:
      raise TimeoutError("this comparison was given up")

  def list(self, stats: dict[str, str], own: Collection[str] = ()) -> None:
    """The files in the work folder: path -> size and time. A file that changed
    since it was read has not been read in its new version. `own`: those that the
    agent hands in. One that it changed, such as a stub, is no document any more."""
    for path, sig in stats.items():
      ref = self.refs.get(path)
      if ref is None:
        self.refs[path] = SourceRef(f"S{len(self.refs) + 1}", path, sig)
      elif ref.sig != sig:
        ref.sig, ref.state, ref.parts, ref.how = sig, "listed", [], ""
        self.printed.discard(path)
        (self.own.add if path in own else self.own.discard)(path)

  def saw(self, command: str, output: str, tool: str = "bash") -> None:
    """One tool call: what was asked for and the output the model got."""
    n = len(self.commands)
    self.commands.append(" ".join(command.split())[:200])
    parts = uses(command, tool == "script") if tool in ("bash", "script") else [f'"{command}"']
    self.used += [(part, n) for part in parts]
    if not parts:
      return  # a listing: its names are in the text of an index or a transmittal too
    self.heads.update(_PREFIX.findall(output))
    self.shown.append((_long_lines(output), sorted(set(guards.numbers(output)))[:5000]))
    for gram in _grams(output):
      self.seen.setdefault(gram, n)
    for word in _words(output):
      self.words.setdefault(word, n)

  def unopened(self) -> int:
    """How many project files no command has named so far; quick, for use between two commands."""
    since, self.counted = self.counted, len(self.used)
    self.named |= {p for p in self.refs if p not in self.named and self._named(p, since) is not None}
    return len(self.refs.keys() - self.named - self.printed - self.own)

  def _named(self, path: str, since: int = 0) -> int | None:
    """The command that names the file, or a pattern it fits, as a path."""
    name = posixpath.basename(path)
    for part, n in self.used[since:]:
      for m in re.finditer(re.escape(name) + r"(?![\w.])", part):
        start = re.search(r"[\w./~${}\-]*$", part[:m.start()]).start()
        quoted = part[start - 1:start] in ("'", '"') and part[m.end():m.end() + 1] in ("'", '"')
        shell = re.match(r"\s*(?:\w+=\S*\s+)*[\w./\-]+(?:\s|$)", part) and part[start - 1:start] in (" ", "", "=", "<") and not re.search(
            r"['\"]", part[:start]) and len(part) < 600
        if quoted or shell:
          return n
      for m in _WILD.finditer(part):
        if "*" in m[0] and (fnmatch(path, "*/" + m[0].lstrip("./")) or "/" not in m[0] and fnmatch(name, m[0])):
          return n
    return None

  def read(self, texts: dict[str, str]) -> None:
    """Sets each source's state from its own text (as a script extracted it) and
    what the tools showed. A source without a text is judged by the commands."""
    marks, first, bags, given, turn = {}, {}, {}, set(), self.turn
    self.texts = texts
    for path, text in texts.items():
      self.go_on(turn)
      if path not in self.refs or _NO_TEXT.match(text):
        continue
      twin = first.setdefault(hash(text), path)  # a second copy of a file is the same source
      if twin in marks:
        marks[path], bags[path] = marks[twin], bags[twin]
        given |= {path} if twin in given else set()
        continue
      parts, total, bags[path], same = {}, 0, set(), 0
      for name, body in _sections(text):
        body = re.sub(r"(?m)^R\d+: .*$", lambda m: " ".join(v or f for _, v, f, _ in _xl_cells(m[0].split(": ", 1)[1])), body)
        grams = set(_grams(body))
        bags[path].update(_words(body))
        hits = {g for g in grams if g in self.seen}
        total, same = total + len(grams), same + len(grams & self.task)
        old = parts.get(name, (set(), 0))
        parts[name] = (old[0] | hits, old[1] + len(grams))
      if total:
        marks[path] = (parts, total)
      if total and same >= 0.8 * total:
        given.add(path)
    common = collections.Counter(word for bag in bags.values() for word in self.task_words & bag)
    shown = {}
    for path, (parts, _) in marks.items():
      for g in set().union(*(hits for hits, _ in parts.values())):
        shown.setdefault(g, set()).add(id(parts))
    self.readable = set(marks)
    for path, ref in self.refs.items():
      self.go_on(turn)
      n = self._named(path)
      ref.state, ref.parts, ref.how = "listed" if n is None else "unknown", [], "" if n is None else self.commands[n]
      if path in bags:
        ref.score = sum(math.log(1 + len(bags) / common[word]) for word in self.task_words & bags[path]) / math.sqrt(50 + len(bags[path]))
      if path in self.own:
        ref.state = "own"
        continue
      if path in given or path in self.printed:
        ref.state, ref.how = ("extracted", TASK_TEXT) if path in given else ("opened", "the harness gave its text")
        continue
      if path not in marks:
        continue
      parts, total = marks[path]
      seen = set().union(*(hits for hits, _ in parts.values()))
      own = [g for g in seen if len(shown[g]) == 1]
      # where nothing names the file, a phrase or two of a trade is no proof
      if len(own) >= min(3, total) and (n is not None or posixpath.basename(path) in self.heads or len(own) >= min(40, 0.05 * total)):
        ref.how = self.commands[min(self.seen[g] for g in own)]
        ref.state = "extracted" if len(seen) >= 0.8 * total else "opened"
        if ref.state == "opened" and len(parts) > 1:
          ref.parts = [name for name, (hits, of) in parts.items() if name and of and len(hits) >= 0.3 * of]
      elif own or len(seen) >= 0.5 * total:
        ref.state = "unknown"  # a few words, or the same words from another edition
      elif len(bags[path]) >= 5 and sum(word in self.words for word in bags[path]) >= 0.7 * len(bags[path]):
        ref.state = "unknown"  # its words in another order: a table printed row by row

  def documents(self) -> list[SourceRef]:
    """The files that tell something new: neither the task's own text nor a form to fill in, nor what the agent wrote."""
    return [ref for ref in self.refs.values() if ref.path in self.readable and ref.path not in self.own and ref.how != TASK_TEXT and not _FORM.search(ref.path)]

  def editions(self) -> list[tuple[SourceRef, SourceRef, bool]]:
    """(older edition that was read, newest edition that was not, whether the names surely say so)."""
    groups: dict[tuple[str, bool], list[tuple[str, SourceRef]]] = {}
    for ref in self.refs.values():
      name, mark, sure = edition(ref.path)
      if mark:
        groups.setdefault((name, sure), []).append((mark, ref))
    out = []
    for (_, sure), group in groups.items():
      mark, last = group[0]
      for other, ref in group[1:]:
        if _newer(other, mark):
          mark, last = other, ref
      older = [ref for other, ref in group if ref is not last and _newer(mark, other) and ref.state in ("opened", "extracted")]
      # the words that two editions share prove nothing about the later one
      if older and last.path in self.readable and last.unread():
        out.append((older[-1], last, sure))
    return out


_low = functools.lru_cache(maxsize=64)(str.lower)


def cites(text: str, path: str) -> str:
  """The line of a text that names this file: by its name, by a document number
  in it, or by all the words of its name in other clothes. "" when none does."""
  stem, low = posixpath.splitext(posixpath.basename(path))[0], _low(text)
  codes = [c for c in _CODE.findall(stem)[:1] if len(c) >= 7 and re.search(r"\d", c)]
  forms = [[x for x in re.split(r"[ _\-]+", name.lower()) if x] for name in [posixpath.basename(path)] + ([stem] if len(stem) >= 8 else []) + codes]
  forms = [r"[\s_\-]+".join(map(re.escape, form)) for form in forms if all(x in low for x in form)]
  m = re.search(r"(?<![\w-])(?:" + "|".join(forms) + r")(?![\w-])", low) if forms else None
  if not m:
    words = [w for w in re.findall(r"[a-z]{3,}|\d+", re.sub(r"([a-z])([A-Z])", r"\1 \2", stem).lower()) if w not in ("rev", "the", "and", "pkg")]
    if sum(w.isalpha() for w in words) >= 3 and all(w.lstrip("0") in low for w in words):
      # the same words in the same order, a word or two apart
      m = re.search(r"[^\n|]{0,24}?".join(r"(?<![a-z])" + w if w.isalpha() else r"(?<!\d)0*" + w.lstrip("0") + r"(?!\d)" for w in words), low)
  if not m:
    return ""
  # lower case may be longer than the text by a letter or so: the place is found by its line
  line = low.count("\n", 0, m.start())
  return " ".join((text.split("\n", line + 1)[line:line + 1] or [""])[0].split())


# --- what the files say ------------------------------------------------------------

NUMBERS = 20_000  # numbers read from one file, at most
_SAME_TYPE = {"docx": ("docx", "doc"), "xlsx": ("xlsx", "xlsm", "xls"), "md": ("md", "markdown")}
_ITEM = re.compile(r"^\s*\(?\d{1,2}[.)]\s+(?=\S)")  # the "2." of a list is no value
_VALUE_HEAD = re.compile(r"\W*(?:(?:calculated|computed|design|adopted|final|governing|numerical)\s+)?(?:values?|results?|amount|quantity|magnitude)\b", re.I)
_TITLE_UNIT = re.compile(r"[(\[,]\s*([^()\[\],]{1,8})\s*[)\]]?\s*$")  # "Drift (in)", "Load, kip"
_INDEX_HEAD = re.compile(r"\W*(?:no|nos|nr|num(?:ber)?|id|item|row|ref|s/?n|index|line|seq|rev)?\W*", re.I)
_UNIT_HEAD = re.compile(r"\W*units?\W*$", re.I)
_SUMS = re.compile(r"^\[calculated, (\w+): (.*)\]\n?", re.M)  # a line of the text extraction, no part of the file
ERROR_CELL = " [error value]"  # as the text extraction marks a cell that is one and has no formula
_ERROR = re.compile(r"#(?:REF!|DIV/0!|VALUE!|NAME\?|N/A|NUM!|NULL!|SPILL!|CALC!)|\bErr:5\d\d\b")
# a formula in symbols, or a calculation in words
_METHOD = re.compile(r"[\w)\]}'\"]\s*=\s*[^=\n]*(?:[*/^]|\bsqrt\b)|\b(?:times|multiplied by|divided by|product of|squared|sum of)\b", re.I)
_ARITHMETIC = re.compile(r"\d[\w\s.,()\[\]'\"$%-]*[*/\u00d7\u00f7^+\u2212][^=\n]*\d[^=\n]*=\s*[^=\n]*\d")
_ALL_VERIFIED = re.compile(r"\b(?:all|every|each|fully|completely|100 ?%)\b[^.\n|]{0,60}\b(?:verified|validated|double-?checked|independently checked)\b", re.I)
_GARBLED = re.compile(r"\t(?:ext\{|(?:imes|heta|au|frac)\b)|\x0crac\{|\x08(?:ar|eta|oldsymbol)\b|\x07(?:lpha|pprox)\b|\x0b(?:ec|arepsilon)\b")
# a source named only to say that it does not count
_SET_ASIDE = re.compile(r"\b(?:supersed\w+|cancel\w+|withdrawn|obsolete|outdated|inapplicable|not (?:applicable|used|adopted|relevant|reviewed|opened|read)"
                        r"|excluded|out of scope|no longer)\b", re.I)
_OLD = re.compile(r"archiv|supersed|cancel|obsolete|withdrawn|outdated|(?:^|/)old(?=[/_])", re.I)  # a file set aside by its path
# a file to be filled in, which holds no facts
_FORM = re.compile(r"(?:^|[/_\-. ])(?:templates?|blank|skeleton|schemas?)(?=[/_\-. ]|$)", re.I)
_ASSUMED = re.compile(r"\bassum\w+|\btaken as\b|\bconservatively\b", re.I)
_SAYS_OK = re.compile(r"\b(?:ok|okay|pass(?:es|ed)?|satisf\w+|compl(?:y|ies|iant)|adequate|acceptable|within (?:the )?(?:limit|allowable|tolerance)s?)\b|[\u2713\u2714\u2705]", re.I)


@dataclass
class Unit:
  """One readable file: a deliverable, or a member of an archive."""
  key: str  # the path, or path::member
  text: str
  version: str = ""
  cut: bool = False  # a part of it was not extracted: nothing in it is called missing
  sums: dict[str, str] = field(default_factory=dict)  # what calculating a workbook's formulas showed: "errors", "zeros"

  def __post_init__(self) -> None:
    self.sums = {m[1]: m[2] for m in _SUMS.finditer(self.text)}
    if self.sums:
      self.text = _SUMS.sub("", self.text)

  @property
  def name(self) -> str:
    return posixpath.basename(self.key.rsplit("::", 1)[-1])

  @property
  def ext(self) -> str:
    return posixpath.splitext(self.name)[1].lower().lstrip(".")


def no_text(text: str) -> bool:
  """Whether the text extraction gave only the reason why there is none."""
  return bool(_NO_TEXT.match(text))


def partly_read(text: str) -> bool:
  """Whether an extracted text lacks a part of its file."""
  return bool(_CUT.search(text) or _NO_TEXT.match(text))


def units(path: str, text: str, version: str = "") -> list[Unit]:
  """A file's extracted text as readable units; an archive gives its members."""
  cut = bool(_CUT.search(text))
  marks = [m for m in _PART_MARK.finditer(text) if m["member"]]
  if not path.lower().endswith(forge.ARCHIVES) or not marks:
    return [Unit(path, text, version, cut)]
  return [Unit(f"{path}::{m['member']}", text[m.end() + 1:after.start() if after else len(text)], version, cut)
          for m, after in zip(marks, marks[1:] + [None])]


def _setting(title: str) -> dict[str, frozenset[str]]:
  """The case, axis and place that a heading, a sheet or a file name gives for the
  numbers under it. "Final" and "total" there speak of the paper, not of a value."""
  around = about("", re.sub(r"\b(?:final|initial)\b", " ", title.replace("_", " "), flags=re.I))[1]
  return {k: v for k, v in around.items() if k not in ("stat", "side")}


def _row(cells: list[str], head: list[str], where: str, table: str = "") -> list[Claim]:
  """The numbers in one table row. A value is named by its column, or by the
  row's first cell under a heading such as "Value"."""
  out: list[Claim] = []
  cells = cells[:200]  # a wider row is data, not a table to read
  marks = " ~\u2248=\u00b1*<>\u2264\u2265"
  plain = [bool(VALUE.fullmatch(clean(cell).strip(marks))) for cell in cells]
  label = next((c for c, p in zip(cells, plain) if c.strip() and not p), "")[:200]
  unit = next((unit_of(clean(c).strip()) for c, h in zip(cells, head) if _UNIT_HEAD.match(h)), "")
  titles = [(t[:200], _TITLE_UNIT.search(clean(t[:200]))) for t in head[:len(cells)]] + [("", None)] * (len(cells) - len(head))
  lead, key = next((i for i, c in enumerate(cells) if c.strip()), 0), ""
  if sum(bool(c.strip()) for c in cells) > 1 and plain[lead] and not _VALUE_HEAD.match(titles[lead][0]):
    # "15 ft | 18": a number in the first column says which row it is, but for a running number beside a name
    m, sign = VALUE.search(clean(cells[lead])), re.match(r"[\s~\u2248=\u00b1*]*([<>\u2264\u2265]?)", clean(cells[lead]))[1]
    if not (label and _INDEX_HEAD.fullmatch(titles[lead][0])):
      key = sign + (measure(m) if m[1] or m[3] else f"{number(m[2])[0]:g} {titles[lead][1][1] if titles[lead][1] else ''}".strip())
  names = []  # the cells before the first value: what the row is called
  for i, cell in enumerate(cells):
    if key and i == lead:
      names.append(f"{titles[i][0]} {cell}")
    elif cell.strip() and not plain[i]:
      short = not names and re.fullmatch(r"\W*[A-Za-z]{1,2}\W*", cell) and re.fullmatch(r"\W*[A-Za-z]{3,20}\W*", titles[i][0])
      names.append(f"{titles[i][0]} {cell}" if short else cell)  # "Segment | A" is "Segment A"
    elif cell.strip() and not (i == lead and label):
      break
  names = [" ".join(n.split())[:80] for n in names[:4]]
  texts: list[Claim] = []
  values: list[Claim] = []
  for i, cell in enumerate(cells):
    if not cell.strip() or key and i == lead:
      continue
    title, m = titles[i]
    here = unit_of(m[1]) if m else ""
    if not here and "_" in title:  # "settlement_in"
      parts, own = key_unit(title.strip().split("_"))
      if own:
        title, here, m = " ".join(parts), own, None
    row = " ".join([label] + [c for c, p in zip(cells[:i], plain) if not p and c[:200] != label and len(c) < 40][:3])
    first, column = cell[:200] == label, title[:m.start()] if here and m else title
    if not VALUE.match(clean(cell).lstrip(marks)):
      found = claims(cell, where, extra="" if first else row)
    elif _VALUE_HEAD.match(title) or not title:
      found = claims(cell, where, label=label, extra=f"{title} {row}", unit=unit or here)
      place = (table, "", " | ".join(names))
    else:
      found = claims(cell, where, label=column, extra=row, unit=here or unit)
      place = (table, " | ".join(names), column)
    if plain[i] and len(found) == 1 and any(place[1:]):
      found[0].cell = place
    (texts if not plain[i] else values).extend(found)
    words = about(row)[0] if found and not first else frozenset()
    for c in found:
      left = words - c.name
      if left:  # which row it is: "Slab on grade" beside a thickness
        c.context["row"] = left
      if key:
        c.context["at"] = frozenset((key,))
    out += found
  for some, others in ((texts, values), (values, texts)):  # "pressure 8 m below grade | 50 kPa"
    measures = frozenset((dims(c), c.base) for c in others if c.unit)
    for c in some if measures else []:
      c.beside |= measures
  return out


def _tree(node: Any, path: list[str], out: list[Claim]) -> None:
  """The numbers in JSON data: the key names the value, its last part the unit."""
  if len(out) >= NUMBERS or len(path) > 60:
    return
  if isinstance(node, dict):
    own = next((str(node[k]) for k in ("id", "name", "tag", "mark", "label", "zone_id", "case") if isinstance(node.get(k), str)), "")
    for key, value in node.items():
      _tree(value, path + ([own[:40]] if own else []) + [str(key)], out)
  elif isinstance(node, list):
    for item in node:
      _tree(item, path, out)
  elif isinstance(node, (int, float)) and not isinstance(node, bool) and path and math.isfinite(node):
    words, unit = key_unit(key_words(path[-1]))
    if unit is None:
      return
    name, context = about(" ".join(words), " ".join(path[:-1]).replace("_", " "))
    left = about(" ".join(path[:-1]).replace("_", " "))[0] - name
    if left:
      context["row"] = left
    value, step = number(repr(node).removesuffix(".0")) if abs(node) < 1e15 else (float(node), 0.0)
    out.append(Claim(repr(node), value, step, unit, name, context, where=".".join(path), line=f"{path[-1]}: {node!r}",
                     cell=(" ".join(path[:-2]), path[-2] if len(path) > 1 else "", " ".join(words))))
  elif isinstance(node, str):
    out += claims(node, ".".join(path), extra=" ".join(path))


def statements(unit: Unit) -> list[Claim]:
  """The numbers a file states, with what each is about and where it stands; of
  a file that is data the first `NUMBERS`."""
  out: list[Claim] = []
  name = _setting(re.sub(r"\b([a-z])\b", lambda m: m[1].upper(), posixpath.splitext(unit.name)[0].replace("_", " ")))
  try:
    if unit.ext in ("json", "geojson"):
      _tree(json.loads(unit.text), [], out)
      for c in out:
        c.context = {**name, **c.context}
      return out
    if unit.ext in ("csv", "tsv"):
      rows = csv.reader(io.StringIO(unit.text), delimiter="\t" if unit.ext == "tsv" else ",")
      head = next(rows, [])
      for n, row in enumerate(rows, 2):
        out += _row(row, head, f"row {n}")  # the whole file is one table
        if len(out) >= NUMBERS:
          break
      for c in out:
        c.context = {**name, **c.context}
      return out
  except (ValueError, RecursionError, csv.Error):
    out = []  # not what its name says: read as text
  where, head, last, sheet, inside = "", [], 0, {}, False
  titles: list[tuple[int, dict[str, frozenset[str]]]] = []  # the headings above a line: (level, what each says)
  for n, line in enumerate(unit.text.splitlines()):
    if len(out) >= NUMBERS:
      break
    mark, xl, found = _PART_MARK.match(line), re.match(r"R(\d+): (.*)$", line), []
    title = None if mark or len(line) >= 120 else re.match(r"(#{1,6})\s+\S|((?:\d+\.)+\d*)\s+[A-Z]|(\*\*)[^*]+\*\*:?$", line)
    if mark:
      where, head, sheet, last, inside = line.strip("# ")[:80], [], {}, 0, False
      if not mark["page"]:
        titles = [(0, _setting(mark["sheet"] or ""))]
      continue
    if title and not (title[2] and VALUE.search(clean(line[title.end():]))):  # "2. The drift is 0.4 in" is no heading
      level = len(title[1]) if title[1] else 6 + len(re.findall(r"\d+", title[2])) if title[2] else 12
      titles = [t for t in titles if t[0] < level] + [(level, _setting(line))]
      where, head, inside = line.strip("#* ")[:80], [], False
    if xl:
      cells = _xl_cells(xl[2])
      if int(xl[1]) > last + 1 and last:
        sheet = {}
      last = int(xl[1])
      if not any(f or VALUE.fullmatch(clean(v).strip()) or len(v) > 60 for _, v, f, _ in cells):
        if len(cells) > 1:
          sheet = {c: v for c, v, _, _ in cells}
          continue
        titles = [t for t in titles if t[0] < 1] + [(1, _setting(cells[0][1]))] if cells else titles
      found = _row([v for _, v, _, _ in cells], [sheet.get(c, "") for c, _, _, _ in cells], f"{where} row {last}", where.removeprefix("Sheet: "))
      for c in found:
        c.method = c.method or any(f and re.search(r"(?<![\d.,])" + re.escape(c.text) + r"(?!\d)", v) for _, v, f, _ in cells)
    elif line.lstrip().startswith("|"):
      cells = [c.strip() for c in line.strip().strip("|").split("|")]
      if not inside:
        head = cells
      elif not all(re.fullmatch(r":?-{2,}:?", c) for c in cells if c):
        found = _row(cells, head, where, where)
    elif line.strip():
      found = claims(_ITEM.sub("", line), where)
    inside = line.lstrip().startswith("|")
    around = dict(name)
    for _, setting in titles if found else []:
      around.update(setting)
    for c in found:
      c.context, c.row = {**around, **c.context}, n
    out += found
  return out


def _lines(unit: Unit) -> Iterator[tuple[str, str, str]]:
  """(text, place, whole line) of each line of prose and each cell."""
  where = ""
  for line in unit.text.splitlines():
    mark, xl = _PART_MARK.match(line), re.match(r"R(\d+): (.*)$", line)
    if mark:
      where = line.strip("# ")[:80]
    elif xl:
      yield from ((v, f"{where} {col}{xl[1]}", line) for col, v, _, _ in _xl_cells(xl[2]) if v)
    elif line.lstrip().startswith("|"):
      yield from ((c, where, line) for c in line.split("|") if c.strip())
    elif line.strip():
      yield line, where, line


def _flat(text: str) -> str:
  return " " + " ".join(re.findall(r"[^\W_]+", text.lower())) + " "


def _has_part(unit: Unit, kind: str, name: str) -> bool | None:
  """Whether a file holds a sheet, column, section, layer or key of that name;
  None when its words are there but not as such a part."""
  flat, want = _flat(unit.text), _flat(name)
  heads: list[str] = []
  if kind == "sheet":
    heads = re.findall(r"^## Sheet: (.+)$", unit.text, re.M) + re.findall(r"^\[sheet (.+?) not read", unit.text, re.M)
  elif kind == "layer":
    heads = [x for m in re.findall(r"^Layers: (.*)$", unit.text, re.M) for x in m.split(", ")]
  elif kind == "section":
    heads = [x for x in unit.text.splitlines() if x.strip() and len(x) < 140]
    if any(all(f" {w}" in _flat(h) for w in want.split()) for h in heads):
      return True
  elif kind == "key":
    heads = re.findall(r"\"([^\"\n]{1,80})\"\s*:", unit.text)
  elif kind == "column":
    heads = [c for x in unit.text.splitlines()[:4000] for c in (
        [v for _, v, _, _ in _xl_cells(x.split(": ", 1)[1])] if re.match(r"R\d+: ", x) else x.split("|") if "|" in x else x.split(",") if "," in x else [])]
    heads += re.findall(r"\"([^\"\n]{1,80})\"\s*:", unit.text)
  if any(want == _flat(h) or kind != "key" and want.strip() and want in _flat(h) and len(_flat(h)) < 2 * len(want) + 12 for h in heads):
    return True
  return None if want in flat else False


SHOWN = 8  # findings in one message, at most
NEWS, AGAIN = 5, 3  # points told with one command's result, and checks until one that stays is told again
# What is told as soon as a file shows it. The rest waits until the files should be whole.
SECOND = frozenset(("rule", "point"))  # what the second reader found (reader.py)
EARLY = frozenset(("error value", "no saved value", "working", "untrue", "garbled", "record", *guards.RANK, *SECOND))
HOLLOW = frozenset(("thin", "one row", "no rows", "same rows"))  # a file or a table that is there and, where that is sure, holds next to nothing
COUNTED = frozenset(("error value", "no saved value", *HOLLOW, "register", "open", "blank", "rule", "record"))  # their words say how much is left
_WHOLE = re.compile(r"(?:buildings?|blocks?|towers?|sites?|phases?|options?|alternatives?|schemes?) ")  # what a whole task may be about
FINAL = "(final message)"
READER_SAYS = ("[harness] A second engineer has read the saved files against the task and the project's documents, without seeing how you worked. This"
               " reader can be mistaken: for each point open the source at the quoted place and decide. Then change the files, or keep your work and"
               " say in one line of your summary why. The most important first:")


class Evidence:
  """One run's requirements, sources and findings, over the versions of its files."""

  def __init__(self, task: str, workdir: str = "/", more: list[dict[str, Any]] | None = None):
    self.task, self.workdir = task, workdir
    self.requirements = requirements(task, workdir, more)
    # the task's own values, as numbers a file's can be compared with
    self.given = [(r, Claim(r.quote, r.value, number(re.sub(r"[^\d.,]", "", r.quote).strip(".,") or "0")[1], r.unit,
                            frozenset(r.what.split()), about(r.quote)[1]))
                  for r in self.requirements if r.kind == "given" and r.value is not None]
    # a task about one building: "Building B" beside a value then says nothing more
    places = about(task)[1].get("point", frozenset())
    self.subject = frozenset(p for p in places if _WHOLE.match(p) and sum(q.split()[0] == p.split()[0] for q in places) == 1)
    self.sources = Sources(task)
    self.findings: dict[tuple[str, ...], Finding] = {}
    self.sent: list[Finding] = []
    self.recalc = ""  # the command in the container that computes a workbook's formulas
    self.cache: dict[str, tuple[str, list[Finding], list[Claim]]] = {}  # unit -> version, findings, numbers
    self.checked = 0  # readable files in the last check
    self.standing: dict[str, int] = {}  # how many of their numbers are given, derived, assumed or only stated
    self.unread: list[str] = []  # files whose text could not be read
    self.library = guards.Library()
    # unit -> version and library, signs, its tables' numbers, and how many rows each of them has
    self.signs: dict[str, tuple[tuple[str, int], list[guards.Sign], tuple[float, ...], dict[str, int]]] = {}
    self.told: dict[tuple[str, ...], tuple[str, int, tuple[str, ...]]] = {}  # what the model was told: the words, the checks since, the files
    self.found: list[Unit] = []  # the files as the last check saw them
    self.final = ""  # and the answer
    self.records: dict[str, str] = {}  # the agent's own records (guards.RECORDS): name -> text
    self.own: tuple[int, str] | None = None  # what its own check of its files said last: take_own()
    self.reports: dict[str, str] = {}  # what a program says of the building models among the files, by path
    self.stubs: dict[str, str] = {}  # those of them that hold next to nothing, and what they hold
    self.looked_up: dict[str, tuple[tuple[str, int], guards.Record]] = {}  # record -> its text and the library, what was found
    self.points: list[reader.Point] = []  # what the second reader holds against them
    self.rules: list[reader.Rule] = []  # and the rules it wants counted
    self.counted: set[tuple[str, ...]] = set()  # those that the last check could count
    self.quick = False  # whether the last check left out the comparisons between the files and with the sources
    self.compared: set[tuple[str, ...]] = set()  # what they found when they were last made
    self.read_versions: dict[str, str] = {}  # the files that it read

  def stop(self) -> None:
    """Gives up a comparison that runs in a thread: it ends at its next step."""
    self.sources.turn += 1

  @property
  def fixed_format(self) -> bool:
    return any(r.kind == "format" for r in self.requirements)

  # one file at a time; kept until the file changes

  def _alone(self, unit: Unit) -> tuple[list[Finding], list[Claim]]:
    """What one file shows by itself: broken values, false statements, workings."""
    out: list[Finding] = []

    def add(rank, kind, status, problem, where="", quote="", method=""):
      out.append(Finding("", rank, kind, status, problem, unit.key, where, file_quote=" ".join(quote.split())[:240],
                         method=method, version=unit.version, topic=unit.key if kind in ("error value", "no saved value") else ""))

    errors, unsaved, formulas = [], 0, 0
    for text, where, line in _lines(unit):
      if len(text) < 12 or unit.ext in ("py", "json", "geojson"):
        continue
      for left, stated, value, how in recompute(text):
        add(1, "working", "confirmed" if how == "wrong" else "uncertain",
            f"shows {left} = {stated}, which gives {value:.4g}", where, text, "recomputed")
      for a, op, b in [] if NOT_OK.search(line) else untrue(text):
        add(1, "untrue", "confirmed", f"says {a.text} {op} {b.text}, which does not hold", where, text, "compared")
      if _GARBLED.search(text) and unit.ext not in ("csv", "tsv"):
        add(4, "garbled", "confirmed", "holds a formula broken by a lost backslash (write such text as a raw string)", where, text)
      elif _ALL_VERIFIED.search(text):
        add(4, "blanket", "uncertain", "says that everything was verified; say what was checked and how", where, text)
    if unit.ext in ("xlsx", "xlsm"):
      for line in unit.text.splitlines():
        row = re.match(r"R(\d+): (.*)$", line)
        for col, value, formula, empty in _xl_cells(row[2]) if row else []:
          formulas, unsaved = formulas + bool(formula), unsaved + empty
          if (formula or value.endswith(ERROR_CELL)) and _ERROR.search(value) and len(value) < 60:  # not a text about errors
            errors.append(f"{col}{row[1]} {value.removesuffix(ERROR_CELL).strip()}")
      if errors or "errors" in unit.sums:
        add(1, "error value", "confirmed", unit.sums.get("errors") or f"{len(errors)} cells hold an error value: {', '.join(errors[:5])}")
      if unsaved or "zeros" in unit.sums:
        add(1, "no saved value", "confirmed", (f"{unsaved} of {formulas} formula cells have no saved value, so a reader that does"
                                               " not recalculate sees them empty" if unsaved else unit.sums["zeros"])
            + (f"; run the command: {self.recalc} {posixpath.basename(unit.key.split('::')[0])} (it computes the formulas, saves the values"
               " and lists the errors)" if self.recalc else "; recalculate the workbook and save it, for example with LibreOffice"))
    numbers = statements(unit)
    for c in numbers:
      if self.subject & c.context.get("point", frozenset()):
        c.context = {k: v for k, v in {**c.context, "point": c.context["point"] - self.subject}.items() if v}
      c.status = ("derived" if c.method else "given" if any(self._is_given(c, want) for _, want in self.given)
                  else "assumed" if _ASSUMED.search(c.line) else "stated")
    return out, numbers

  @staticmethod
  def _is_given(c: Claim, want: Claim) -> bool:
    return dims(c) == dims(want) and bool(c.name & want.name) and compare(c, want) == "same"

  # the requirements

  def _owners(self, r: Requirement, found: list[Unit]) -> list[Unit]:
    """The files a requirement is about."""
    if r.file:
      return [u for u in found if re.fullmatch(_pattern(r.file, self.task), u.name, re.I)]
    kind = r.what.split(" ", 1)[0]
    return [u for u in found if u.ext in _PART_FILES.get(kind, _PART_FILES["sheet"])]

  def _depends(self, path: str) -> bool:
    """Whether every sentence of the task that names a file leaves open that it is due."""
    spots = [m.start() for m in re.finditer(re.escape(posixpath.basename(path)), self.task)]
    before = [re.split(r"[.;!?](?=\s)|\n", self.task[max(0, at - 400):at])[-1] for at in spots]
    return bool(before) and all(_DEPENDS.search(b) for b in before)

  def _wanted(self, found: list[Unit], files: dict[str, str], problems: dict[str, list[str]],
              guessed: set[str]) -> Iterator[Finding]:
    """What the task asks for and the files do not have."""
    names = {u.name.lower() for u in found}
    archives = [p for p in files if p.lower().endswith(forge.ARCHIVES) and not _NO_TEXT.match(files[p])]

    def finding(r, rank, kind, status, problem, file="", quote=""):
      return Finding("", rank, kind, status, problem, file, requirement=r.id if r else "", task_quote=(r.said or r.quote) if r else "",
                     file_quote=quote, version=self._version(file), topic=f"{r.id} {file}" if r else file)

    asked = {posixpath.normpath(r.file): r for r in self.requirements if r.kind == "file"}
    for path, faults in problems.items():
      if not faults or faults[0].startswith("unreadable"):
        continue
      r = asked.get(path)
      gone = faults[0] in ("missing", "empty")
      # a name with no folder may rightly be saved elsewhere, and a file asked for "if ..." may not be due
      status = "uncertain" if faults[0] == "missing" and (path in guessed or self._depends(path)) else "confirmed"
      yield finding(r, 0 if forge.broken(faults) else 1, "file" if forge.broken(faults) else "content", status,
                    f"is {faults[0]}" if gone else "has this problem: " + "; ".join(faults), path)
    for r in self.requirements:
      if (r.kind == "member" and archives and not any(re.fullmatch(_pattern(r.file, self.task), name, re.I) for name in names)
          and not self._inside(_pattern(r.file, self.task), files, archives)):
        yield finding(r, 0, "member", "uncertain" if any(_CUT.search(files[a]) for a in archives) else "confirmed",
                      f"has no member {r.file}", archives[0])
      elif r.kind == "type" and found and not any(u.ext in _SAME_TYPE.get(r.what, (r.what,)) for u in found):
        yield finding(r, 0, "type", "uncertain", f"no {r.what} file is among the deliverables: {', '.join(sorted(names))[:200]}")
      elif r.kind == "part":
        kind, name = r.what.split(" ", 1)
        owners = [u for u in self._owners(r, found) if not _NO_TEXT.match(u.text)]
        answers = [_has_part(u, kind, name) for u in owners]
        if owners and not any(answers):
          sure = (kind != "section" and None not in answers and not any(u.cut for u in owners)
                  and not any(_has_part(u, kind, name) for u in found if u not in owners and u.ext in _PART_FILES[kind]))
          yield finding(r, 0, "part", "confirmed" if sure else "uncertain", f"has no {kind} \"{name}\"", owners[0].key)
      elif r.kind == "formulas":
        for u in self._owners(r, found):
          if "[=" not in u.text and not u.cut and u.ext in ("xlsx", "xlsm"):
            yield finding(r, 1, "formulas", "confirmed", "has no formula in any cell", u.key)
      elif r.kind == "limit" and r.unit in ("word", "page") and r.what:
        yield finding(r, 2, "length", "not_checked", f"has a limit for a part of it ({r.what}), which this check does not measure", r.file)
      elif r.kind == "limit" and r.unit in ("word", "page"):
        papers = [u for u in (self._owners(r, found) if r.file else found) if u.ext in ("docx", "pdf", "md", "txt") and not u.cut]
        if len(papers) == 1:
          size = (len(re.findall(r"[^\W_][\w'.,/-]*", papers[0].text)) if r.unit == "word"
                  else max(papers[0].text.rstrip("\f\n ").count("\f") + 1, len(_PART_MARK.findall(papers[0].text))) if papers[0].ext == "pdf" else 0)
          if not size:
            yield finding(r, 2, "length", "not_checked", "has no page count that this check can read", papers[0].key)
          elif size > r.value:
            yield finding(r, 2, "length", "confirmed" if r.unit == "page" or size > 1.2 * r.value else "uncertain",
                          f"is about {size} {r.unit}s long, and the limit is {r.value:g}", papers[0].key)

  @staticmethod
  def _inside(pattern: str, files: dict[str, str], archives: list[str]) -> bool:
    return any(re.search(r"^### member: (?:.*/)?" + pattern + r" \(", files[a], re.M | re.I) for a in archives)

  # numbers across files

  def _crossed(self, numbers: dict[str, list[Claim]], told: set[int]) -> Iterator[Finding]:
    """Numbers of a table that another file gives otherwise, though it agrees with
    those around them. `told` takes the numbers this has spoken of."""
    turn = self.sources.turn
    for clash in crosscheck.clashes(numbers, lambda: self.sources.go_on(turn)):
      key, a, (_, b) = clash.file, clash.claim, clash.others[0]
      told |= {id(c) for c in [a] + [c for _, c in clash.others]}
      limit = next((c.limit for c in (a, b) if c.limit is not None), None)
      verdict = compare(a, b, limit) == "verdict"
      names = list(dict.fromkeys("another place in it" if k == key else self._short(k) for k, _ in clash.others))[:3]
      values = list(dict.fromkeys(c.text for _, c in clash.others)) if len(names) == 1 else [b.text]
      yield Finding("", 1 if verdict else 2, "conflict", "confirmed" if clash.sure else "uncertain",
                    f"gives {a.text} for {clash.what}, and {' and '.join(names)} {'gives' if len(names) == 1 else 'give'} {', '.join(values)};"
                    f" the {clash.same} other numbers they share agree" + (f"; the limit {limit.text} lies between them" if verdict else ""),
                    key, a.where, file_quote=a.line[:240], other_quote=b.line[:240], method="compared with its neighbours",
                    version=self._version(key), topic=f"{clash.what} {key}", others=tuple(k for k, _ in clash.others))

  def _compared(self, numbers: dict[str, list[Claim]], told: set[int]) -> Iterator[Finding]:
    """Values of one quantity that differ between files. A conflict only when
    both name the same case; else it is put down as not checked."""
    table: dict[tuple, dict[tuple, dict[str, list[Claim]]]] = {}
    for key, found in sorted(numbers.items()):
      for c in found:
        if c.name and not c.aside and not c.loose:
          table.setdefault((dims(c), c.name), {}).setdefault(case(c), {}).setdefault(key, []).append(c)
    unclear = 0
    own = {key: {w[:5] for c in found for w in c.name} for key, found in numbers.items()}
    for cases in table.values():
      # a file that gives several values for one name and case means several things by it
      single = {at: [(key, v[0]) for key, v in files.items() if all(compare(v[0], other) == "same" for other in v[1:])]
                for at, files in cases.items()}
      for given in single.values():
        sides: list[list[tuple[str, Claim]]] = []  # the files that agree, side by side
        for one in given:
          limit = next((c.limit for _, c in given if c.limit is not None), None)
          side = next((x for x in sides if compare(one[1], x[0][1], limit) in ("same", "last digit")), None)
          if side is None:
            sides.append([one])
          else:
            side.append(one)
        sides.sort(key=len)
        # a file that has the other value too, under this name in another case, may be the other's source
        both = [(sides[0], sides[-1][0][1]), (sides[-1], sides[0][0][1])] if len(sides) > 1 and comparable(sides[0][0][1], sides[-1][0][1]) != "same" else []
        if any(compare(v, c) == "same" for side, c in both for key, _ in side for files in cases.values() for v in files.get(key, ())):
          continue
        if (len(sides) > 1 and comparable(sides[0][0][1], sides[-1][0][1]) in ("same", "likely")
            and not apart(sides[0][0][1], sides[-1][0][1]) and not ridden(sides[0][0][1], sides[-1][0][1])
            and not {id(sides[0][0][1]), id(sides[-1][0][1])} <= told
            and not crosscheck.two_cases(sides[0][0][0], sides[-1][0][0], own[sides[0][0][0]] | own[sides[-1][0][0]],
                                         *[tuple((x[0][1].cell or ("",))[0] for x in (sides[0], sides[-1]))])):
          yield self._conflict(sides[0][0], sides[-1], limit)
      alone = [(key, c) for files in cases.values() for key, v in files.items() for c in v]
      for (a_key, a), (b_key, b) in itertools.combinations(alone[:4], 2) if len(alone) <= 4 else []:
        if a_key != b_key and comparable(a, b) == "unclear" and compare(a, b) == "different" and unclear < 5:
          unclear += 1
          yield Finding("", 2, "conflict", "not_checked", f"gives {a.text} for {self._about(a)}, and {self._short(b_key)} gives {b.text}"
                        f" for {self._about(b)}; the files do not say whether both are of one case", a_key, a.where,
                        file_quote=a.line[:240], other_quote=b.line[:240], method="compared", version=self._version(a_key),
                        others=(b_key,))

  def _conflict(self, odd: tuple[str, Claim], others: list[tuple[str, Claim]], limit: Claim | None) -> Finding:
    (key, a), (_, b) = odd, others[0]
    verdict = compare(a, b, limit) == "verdict"
    names = " and ".join(self._short(k) for k, _ in others[:3])
    return Finding("", 1 if verdict else 2, "conflict", "confirmed" if comparable(a, b) == "same" else "uncertain",
                   f"gives {a.text}, and {names} {'gives' if len(others) == 1 else 'give'} {b.text} for {self._about(a)}"
                   + (f"; the limit {limit.text} lies between them" if verdict else ""),
                   key, a.where, file_quote=a.line[:240], other_quote=b.line[:240], method="compared", version=self._version(key),
                   topic=f"{self._about(a)} {dims(a)}", others=tuple(k for k, _ in others))

  @staticmethod
  def _about(c: Claim) -> str:
    return " ".join(sorted(c.name)) + "".join(f", {'/'.join(sorted(v))}" for _, v in sorted(c.context.items()))

  def _given(self, numbers: dict[str, list[Claim]]) -> Iterator[Finding]:
    """The task's own values, and the ones it wants calculated."""
    for r, want in self.given:
      for key, found in numbers.items():
        same = [c for c in found if c.name == want.name and dims(c) == dims(want)]
        used = next((c for c in same if not c.loose), None)
        if used and not any(compare(c, want) in ("same", "last digit") for c in same):
          yield Finding("", 1, "given", "uncertain", f"uses {used.text} for {r.what}; the task gives {r.quote}", key, used.where,
                        r.id, r.quote, used.line[:240], method="compared", version=self._version(key))
    wanted = [(r, about(r.what)[0]) for r in self.requirements if r.kind == "calc"]
    if not wanted:
      return
    made = [c for found in numbers.values() for c in found if c.method][:2000]
    lines = {key: text.splitlines() for key, text in self.texts.items()}
    for r, words in wanted:
      same = [(key, c) for key, found in numbers.items() for c in found if words and words <= c.name and len(c.name) <= len(words) + 1][:50]
      if not same or self._scripted(words) or any(self._worked(lines.get(key, []), c, made) for key, c in same):
        continue
      key, c = same[0]
      yield Finding("", 5, "no method", "uncertain",  # for the record: prose can show a method in ways that code does not see
                    f"states {c.text} for {r.what} and shows no calculation of it", key, c.where, r.id, r.quote,
                    c.line[:240], version=self._version(key))

  @staticmethod
  def _worked(lines: list[str], claim: Claim, made: list[Claim]) -> bool:
    """Whether a value stands in or near a calculation, or is one's result elsewhere."""
    near = lines[max(0, claim.row - 8):claim.row + 9] if claim.row >= 0 else []
    return (any("[=" in line or _ARITHMETIC.search(clean(line)) or _METHOD.search(clean(line)) for line in near)
            or any(compare(claim if m.unit else replace(claim, unit=""), m) in ("same", "last digit")
                   for m in made if not m.unit or dims(m) == dims(claim)))

  def _scripted(self, words: frozenset[str]) -> bool:
    """Whether a script among the deliverables works on that quantity."""
    return any(all(f" {w}" in flat for w in words) for key, text in self.texts.items() if key.endswith((".py", ".ipynb", ".m"))
               for flat in [_flat(text.replace("_", " "))])

  # sources

  def _read(self, found: list[Unit], final: str) -> Iterator[Finding]:
    """Files the deliverables or the task name that no command has shown."""
    refs = self.sources.refs
    own = {unit.name for unit in found}  # named in the answer or a list, such a name means the saved file
    # a file's text says only the name: any file of that name may be the one that was read
    shown, turn = {posixpath.basename(ref.path) for ref in refs.values() if ref.state in ("opened", "extracted")}, self.sources.turn
    for ref in refs.values():
      self.sources.go_on(turn)
      ref.cited_in, first, name = [], "", posixpath.basename(ref.path)
      for unit in found + [Unit(FINAL, final)]:
        line = "" if unit.ext == "py" or name in own else cites(unit.text, ref.path)
        if line and not _SET_ASIDE.search(line):
          ref.cited_in.append(unit.key)
          first = first or line
      if first and name not in shown and ref.path in self.sources.readable:
        yield Finding("", 3, "unread", "confirmed" if ref.state == "listed" else "uncertain",
                      f"names {name}, but no command has shown any of its text", ref.cited_in[0],
                      file_quote=first[:240], version=self._version(ref.cited_in[0]), topic=name)
    for n, ref in self._pointed():
      if ref.state == "listed" and ref.path in self.sources.readable:
        yield Finding("", 3, "unread", "confirmed", f"the task points to {ref.path}, but no command has shown any of its text",
                      task_quote=self.task[n.at:n.end])
    left = [(self._bears(ref.path, found), ref.path) for ref in refs.values()
            if ref.state == "listed" and ref.path in self.sources.readable and not ref.cited_in
            and not _SET_ASIDE.search(ref.path.replace("_", " "))]
    left = [path for score, path in sorted(left, key=lambda x: (-x[0], x[1])) if score >= 2][:5]
    if left:
      yield Finding("", 3, "unopened", "uncertain", "these project files share words with the task and were never opened: " + ", ".join(left))
    for older, newest, sure in self.sources.editions():
      yield Finding("", 3, "old edition", "confirmed" if sure else "uncertain", f"{posixpath.basename(older.path)} was read, but not the later"
                    f" {newest.path}", method="revision marks in the file names")

  def _pointed(self) -> Iterator[tuple[Named, SourceRef]]:
    """The project files that the task itself names as input."""
    refs = self.sources.refs
    for n in named(self.task):
      path = posixpath.normpath(posixpath.join(base_folder(self.task, self.workdir), n.name))
      ref = refs.get(path) or next((x for x in refs.values() if n.name and x.path.endswith("/" + n.name.lstrip("./"))), None)
      if n.role == "input" and not n.folder and ref is not None:
        yield n, ref

  def first_reads(self) -> list[SourceRef]:
    """What to read when the work was done without the project's files, the most
    telling first. [] when the commands opened enough of them.

    Enough is little, as a run may need two files of forty: more than a tenth, or
    four. Fewer are enough too while neither the task nor the files name an
    unopened one, but none at all never is.
    """
    docs = self.sources.documents()
    left = [ref for ref in docs if ref.unread()]
    pointed = {ref.path for _, ref in self._pointed()}
    opened = len(docs) - len(left)
    if not left or opened > min(3, len(docs) // 10) or opened and not any(ref.cited_in or ref.path in pointed for ref in left):
      return []
    order = sorted(left, key=lambda ref: (ref.path not in pointed, bool(_OLD.search(ref.path)), not ref.cited_in, -ref.score, ref.path))
    n = sum(ref.path in pointed for ref in left)
    forms = [ref for ref in self.sources.refs.values() if ref.path in self.sources.readable and _FORM.search(ref.path) and ref.unread()]
    return order[:n] + forms + order[n:]

  def _bears(self, path: str, found: list[Unit]) -> int:
    """How many words of a file's name the task or the deliverables use."""
    words = {w for w in re.findall(r"[a-z]{4,}", re.sub(r"([a-z])([A-Z])", r"\1 \2", posixpath.splitext(posixpath.basename(path))[0]).lower())}
    text = (self.task + "\n" + "\n".join(u.text for u in found if u.ext != "py")).lower()
    return sum(bool(re.search(r"\b" + w, text)) for w in words - {"report", "package", "record", "records", "data", "file"})

  # signs of work that was not done

  def _signs(self, found: list[Unit]) -> Iterator[Finding]:
    """What guards.py finds: one point for each thing, however many files show it."""
    sources, turn = self.sources, self.sources.turn
    texts = {TASK_TEXT: self.task, **{path: text for path, text in sources.texts.items() if not _NO_TEXT.match(text)}}
    partial = [path for path, text in texts.items() if partly_read(text)]
    self.library.take(texts, all(path in sources.readable for path in sources.refs) and not partial, partial)
    papers = [u for u in found if u.ext in guards.PROSE]
    pools: list[list[float]] | None = None
    signs: dict[tuple[str, str], list[tuple[Unit, guards.Sign]]] = {}
    prints: dict[tuple[str, tuple[float, ...]], list[Unit]] = {}
    rows: dict[tuple[str, str], tuple[Unit, int]] = {}  # (file, sheet) -> how many rows it has; a file and its copy in an archive count once
    for u in found:
      if u.ext in ("py", "sql", "log"):
        continue
      sources.go_on(turn)
      stamp, kept = (u.version, self.library.edition), self.signs.get(u.key)
      if kept is None or kept[0] != stamp or not u.version:
        tables = guards.tables(u.ext, u.text)
        own = [x for x in (*map(guards.same_rows, tables), guards.no_rows(u.ext, u.text), guards.thin(u.name, u.ext, u.text)) if x]
        own += list(guards.left_open(u.ext, u.text))
        own += [] if partly_read(u.text) else [x for t in tables for x in guards.wrong_total(t)]  # not of rows that were left out
        own += [x for x in (guards.register(t, self.library, lambda: sources.go_on(turn)) for t in tables[:20]) if x]
        own += [x for x in (guards.signed(u.text, self.library),) if x]
        if u in papers:
          own += list(itertools.islice(guards.misquoted(u.text, self.library, lambda: sources.go_on(turn)), 6))
          own += list(itertools.islice(guards.misnamed(u.text, self.library), 6))
        kept = self.signs[u.key] = (stamp, own, guards.prints(tables), guards.sizes(u.ext, u.text))
      for x in kept[1]:
        signs.setdefault((x.kind, x.topic or x.quote), []).append((u, x))
      if kept[2]:
        prints.setdefault((u.ext, kept[2]), []).append(u)
      rows.update({(u.name, sheet): (u, n) for sheet, n in kept[3].items()})
    if single := guards.one_row({key: n for key, (_, n) in rows.items()}):
      signs[(single.kind, single.topic)] = [(next(u for u, n in rows.values() if n == 1), single)]
    for path, said in self.stubs.items():
      yield Finding("", guards.RANK["thin"], "thin", "confirmed", said, path, method="opened with IfcOpenShell", version=self._version(path), topic=f"thin {path}")
    for same in prints.values():
      names = list(dict.fromkeys(u.name for u in same))
      if len(names) > 1:  # one name twice is a file and its copy in an archive
        signs[("same files", names[0])] = [(same[0], guards.Sign("same files", "holds the same numbers as " + ", ".join(names[1:5]) + ", under another name:"
                                                                 " work each file out from its own inputs, or say why they are the same", topic=names[0]))]
    stems: set[str] = set()
    for u in papers:
      stem = posixpath.splitext(u.name)[0]
      if stem in stems:
        continue  # the same paper as .md, .docx and .pdf
      stems.add(stem)
      sources.go_on(turn)
      if pools is None:
        own_lines = frozenset().union(*(_long_lines(p.text) for p in papers))
        pools = [self.library.numbers(), sorted(n for d in found if d.ext not in guards.PROSE for n in guards.numbers(d.text)),
                 # an output that shows the paper itself proves nothing about its numbers
                 sorted(n for lines, numbers in sources.shown if len(lines & own_lines) < 2 for n in numbers)]
      sign = guards.unshown(u.text, pools)
      if sign:
        signs[(sign.kind, u.key)] = [(u, sign)]
    for (kind, topic), same in signs.items():
      same = sorted(same, key=lambda it: not it[1].sure)  # the place where it is sure stands for the others
      u, x = same[0]
      also = [n for n in dict.fromkeys(v.name for v, _ in same[1:]) if n != u.name][:3]
      yield Finding("", guards.RANK[kind], kind, "confirmed" if x.sure else "uncertain", x.problem + (f" (the same in {' and '.join(also)})" if also else ""),
                    u.key, x.where, file_quote=x.quote[:300], other_quote=x.source[:300], method="signs of unfinished work", version=u.version,
                    topic=f"{topic} {u.key if x.topic else ''}".strip(), others=tuple(v.key for v, _ in same[1:]))

  def _recorded(self) -> Iterator[Finding]:
    """What is not right, or still open, in the agent's own records."""
    turn = self.sources.turn
    for name, text in self.records.items():
      stamp, kept = (text, self.library.edition), self.looked_up.get(name)
      if kept is None or kept[0] != stamp:
        kept = self.looked_up[name] = (stamp, guards.record(name, text, self.library, lambda: self.sources.go_on(turn)))
      found = kept[1]
      few = lambda items: "; ".join(items[:5]) + (f"; and {len(items) - 5} more" if len(items) > 5 else "")
      if found.wrong:
        yield Finding("", 2, "record", "confirmed", f"has {len(found.wrong)} of {found.lines} lines whose quote does not stand in the document that they name: "
                      f"{few(found.wrong)}. Read those places again, and where a value was wrong correct what was made with it", name,
                      method="looked up", topic=f"{name} quotes")
      if found.other:
        yield Finding("", 3, "record", "uncertain", f"has {len(found.other)} of {found.lines} lines whose value is not in their quote: {few(found.other)}", name,
                      method="looked up", topic=f"{name} values")
      if found.open:
        yield Finding("", 3, "record open", "uncertain", f"has {len(found.open)} of {found.lines} lines without {'a value' if 'inputs' in name else 'a yes'}: "
                      f"{few(found.open)}. The deliverables have to say the same: neither a value nor a pass where the record is open", name,
                      method="counted", topic=f"{name} open")

  # the second reader

  def take_reading(self, points: list[dict[str, Any]], rules: list[dict[str, Any]], cut: Collection[str] = ()) -> dict[str, Any]:
    """Takes what the second reader says of the files as the last check saw them:
    the points whose quotes are there, and the rules that rows break. `cut`: the files
    that it did not see to their end. Returns what to trace of it."""
    docs, files = self.library.flat(), {u.key: self._flat(u) for u in self.found}
    self.read_versions = dict(self.versions)
    tables = {u.key: guards.tables(u.ext, u.text) for u in self.found}
    registers = [u for u in self.found if guards.has_register(u.text)]  # only a register can lack a requirement, and only one that was read whole
    listed = registers and not any(u.key.split("::")[0] in cut for u in registers)
    rows = [row for u in registers for t in tables[u.key] for row in guards.rows_of(t, self.library)]
    self.points, gone = reader.sift([p for p in points if listed or p.get("verdict") != "unlisted"], docs, files, lambda said, path: guards.registered(said, path, rows),
                                    {FINAL: reader.flat("", self.final)})
    self.rules, uncounted = reader.rules(rules, docs, files)
    uncounted += [f"no table has its columns: {r.row[:80]}" for r in self.rules if not reader.counted(r, tables)]
    verdicts = [str(p.get("verdict")).lower()[:12] for p in points]
    n = max([int(f.id[1:]) for f in [*self.findings.values(), *self.sent] if f.id] or [0])
    for f in self._second(self.found):
      if f.key() not in self.findings:
        n += 1
        f.id, self.findings[f.key()] = f"F{n}", f
    return {"verdicts": {v: verdicts.count(v) for v in dict.fromkeys(verdicts)}, "points": reader.listed(f"{p.verdict}: {p.problem}" for p in self.points),
            "left_out": reader.listed(gone + uncounted), "rules": len(self.rules), "broken": reader.listed(f.problem for f in self.findings.values() if f.kind == "rule")}

  def _flat(self, unit: Unit) -> str:
    """What the second reader's quotes of a file are looked up in."""
    return reader.flat(unit.name, unit.text + "\n" + self.reports.get(unit.key, ""))

  def _second(self, found: list[Unit]) -> Iterator[Finding]:
    """The second reader's points that the files still show, and its rules, counted anew."""
    by_key = {u.key: u for u in found}
    tables = {u.key: guards.tables(u.ext, u.text) for u in found} if self.rules else {}
    self.counted = set()
    for rule in self.rules:
      for key, (of, broken) in reader.counted(rule, tables).items():
        topic = f"{key} {rule.row} {rule.only}"
        self.counted.add(("rule", topic))
        if broken:
          yield Finding("", 1, "rule", "uncertain", reader.told(rule, of, broken, self._path(key)), key, file_quote=rule.words, method="counted by code",
                        version=by_key[key].version, topic=topic)
    for p in self.points:
      u = by_key.get(p.file)
      if p.says and not reader.stands(p.says, self._flat(u) if u else reader.flat("", self.final) if p.file == FINAL else ""):
        continue  # the file does not say it any more
      # whether something that was missing is there now, this cannot tell once a file has changed
      seen = p.says or self.versions == self.read_versions
      yield Finding("", 1 if p.verdict != "not shown" else 2, "point", "uncertain" if seen else "not_checked", reader.line(p, self._path), p.file,
                    file_quote=p.says, other_quote=p.needs, method="read by a second reader", version=self._version(p.file) if p.file else "",
                    topic=f"{p.file} {p.says or p.needs}")

  # the agent's own check

  def take_own(self, own: tuple[int, str] | None) -> None:
    """Takes what the agent's own check says of the files as they are now: how many
    misses, and the first of them. None when that is not known."""
    self.own = own
    old = next((f for f in self.findings.values() if f.kind == "own"), None)
    self.findings = {key: f for key, f in self.findings.items() if f.kind != "own"}
    for f in self._own():
      f.id = old.id if old else f"F{1 + max([int(x.id[1:]) for x in [*self.findings.values(), *self.sent] if x.id] or [0])}"
      self.findings = {f.key(): f, **self.findings}

  def _own(self) -> Iterator[Finding]:
    if self.own and self.own[0]:
      n, lines = self.own
      yield Finding("", 1, "own", "confirmed", f"{owncheck.SCRIPT} still finds {n} miss{'es' * (n > 1)} in the saved files" + (f": {lines}" if lines else ""),
                    "", method="the agent's own check", topic="own check")

  def _path(self, path: str) -> str:
    """A file's name in a message: a project file's within the project."""
    if path == FINAL:
      return "Your answer"
    return path if path in self.versions else path.split("::")[-1] if "::" in path else path.removeprefix(self.workdir.rstrip("/") + "/")

  def standing_points(self, limit: int = 5) -> list[str]:
    """What the saved files still show, as short lines for the end of a run: what code
    is sure of, places left open, and what the second reader said."""
    found = [f for f in self.findings.values() if f.file != FINAL and f.kind != "record" and (
        f.status == "confirmed" and f.rank <= 2 or f.status == "uncertain" and f.kind in {"open", "blank", "same rows", "same files", "signed", *SECOND})]
    found.sort(key=lambda f: (f.rank, f.kind == "point"))
    return [self._line(f)[:300] for f in found[:limit]] + ([f"and {len(found) - limit} more"] if len(found) > limit else [])

  def hollow(self) -> list[str]:
    """What is as good as missing in the saved files, as short lines."""
    return [self._line(f)[:400] for f in self.findings.values() if f.kind in HOLLOW and f.status == "confirmed" and f.file != FINAL]

  def second(self) -> list[Finding]:
    """What is open of what the second reader found."""
    return [f for f in self.findings.values() if f.kind in SECOND and f.status == "uncertain"]

  def reading(self, left: str = "") -> str:
    """The message with what the second reader found, for a model that is still at
    work; "" when nothing is open."""
    open_ = self.second()
    if not open_:
      return ""
    for f in open_:
      self.told[f.key()] = (f.problem, 0, (f.file, *f.others))
    return "\n".join([READER_SAYS, *(f"{i}. {f.problem}" for i, f in enumerate(open_, 1)),
                      "Leave what these points do not touch as it is." + (f" About {left} are left." if left else "") + " Then go on with your work."])

  # everything

  def _version(self, key: str) -> str:
    return self.versions.get(key.split("::")[0], "")

  @staticmethod
  def _short(key: str) -> str:
    return posixpath.basename(key.split("::")[-1]) if key != FINAL else "your answer"

  def check(self, files: dict[str, str], problems: dict[str, list[str]], final: str = "",
            versions: dict[str, str] | None = None, guessed: set[str] | None = None, quick: bool = False) -> list[Finding]:
    """Compares the task, the sources and the files as they are now.

    `files` maps each deliverable to its extracted text, `problems` to what the
    file check found, `versions` to its size and time. A finding of a file's
    former version is gone, or `resolved` when it had been sent. `quick`: only
    what each file shows by itself, for use between two commands.
    """
    self.versions, self.final = versions or {}, final
    found = [u for path, text in files.items() for u in units(path, text, self._version(path))]
    self.unread = [u.key for u in found if _NO_TEXT.match(u.text) and not u.text.startswith("[missing")]
    found = [u for u in found if u.key not in self.unread and not u.text.startswith("[missing")]
    self.checked, self.texts, self.standing, self.found = len(found), {u.key: u.text for u in found}, {}, found
    new: list[Finding] = []
    numbers: dict[str, list[Claim]] = {}
    turn = self.sources.turn
    for u in found + ([Unit(FINAL, final, str(hash(final)))] if final else []):
      self.sources.go_on(turn)
      kept = self.cache.get(u.key)
      if kept is None or kept[0] != u.version or not u.version:
        kept = self.cache[u.key] = (u.version, *self._alone(u))
      new += [replace(f) for f in kept[1]]
      if u.ext != "py":
        numbers[u.key] = kept[2]
        for c in kept[2]:
          self.standing[c.status] = self.standing.get(c.status, 0) + 1
    told: set[int] = set()
    for part in (self._own(), self._wanted(found, files, problems, guessed or set()), self._signs(found), self._recorded(), self._second(found)):
      new += part
      self.sources.go_on(turn)
    alone = {f.key() for f in new}
    for part in () if quick else (self._crossed(numbers, told), self._compared(numbers, told), self._given(numbers), self._read(found, final)):
      new += part
      self.sources.go_on(turn)
    self.compared = self.compared - alone if quick else {f.key() for f in new} - alone
    self.quick = quick
    before, self.findings = self.findings, {}
    for f in sorted(new, key=lambda f: (f.rank, f.status != "confirmed", f.file)):
      if f.key() not in self.findings:
        old = before.get(f.key())
        f.id = old.id if old else ""
        self.findings[f.key()] = f
    n = max([int(f.id[1:]) for f in list(before.values()) + self.sent if f.id] or [0])
    for f in self.findings.values():
      if not f.id:
        n += 1
        f.id = f"F{n}"
    seen = {FINAL, ""} | {u.key for u in found} | {u.key.split("::")[0] for u in found}
    for f in [] if quick else self.sent:  # gone from the files as they are now, or not to be seen in them
      f.status = (self.findings[f.key()].status if f.key() in self.findings
                  else "resolved" if all(x in seen or x.split("::")[0] in seen - set(self.unread) for x in (f.file, *f.others)) else "not_checked")
    return list(self.findings.values())

  def news(self, every: bool = False, limit: int = NEWS) -> str:
    """What the last check found and the model was not told yet, as a note for the
    result of the command that changed the files; "" when there is none.

    A point is told once, and again when less of it is left or it stays for AGAIN
    checks. `every`: also what is still missing, once the files should be whole.
    """
    early = lambda f: f.kind in EARLY or f.kind in ("file", "content") and not re.match(r"is (?:missing|empty)", f.problem) and forge.UNREVISED not in f.problem
    now = {f.key(): f for f in self.findings.values() if f.status in ("confirmed", "uncertain") and f.rank <= 4 and f.kind not in ("blanket", "own")
           and (every or early(f)) and f.file != FINAL}
    # fixed is what the files as they are now do not show any more: not what this
    # check did not look for, or could not read
    seen = {"", *self.records} | {u.key for u in self.found} | {u.key.split("::")[0] for u in self.found}
    gone = [key for key, (_, _, files) in self.told.items()
            if key not in self.findings and not set(files) & set(self.unread) and not (self.quick and key in self.compared)]
    fixed = [key for key in gone if set(self.told[key][2]) <= seen and (key[0] != "rule" or key in self.counted)]
    for key in gone:
      del self.told[key]
    new = [f for key, f in now.items() if key not in self.told]
    moved = [f for key, f in now.items() if key in self.told and self.told[key][0] != f.problem and f.kind in COUNTED]
    stays = [f for key, f in now.items() if key in self.told and f not in moved and self.told[key][1] + 1 >= AGAIN]
    for key, (words, times, files) in self.told.items():
      self.told[key] = (words, times + 1, files)
    order = sorted(new + moved, key=lambda f: (f.rank, f.status != "confirmed"))[:limit]
    again = stays[:max(0, limit - len(order))]
    if not order and not again and not fixed:
      return ""
    for f in order + again:
      self.told[f.key()] = (f.problem, 0, (f.file, *f.others))
    lines = ["[harness] The saved files were checked after this command."
             + (f" {len(fixed)} point{'s' * (len(fixed) > 1)} told before {'are' if len(fixed) > 1 else 'is'} fixed." if fixed else "")
             + (" Put these right while you have the numbers at hand; one that is mistaken may stay as it is:" if order else "")]
    lines += [f"- {self._line(f)[:600]}" for f in order]
    if again:
      lines.append("Still there:")
      lines += [f"- {self._line(f)[:240]}" for f in again]
    return "\n".join(lines)

  def message(self, left: str = "", limit: int = SHOWN, without: Collection[str] = ()) -> str:
    """The findings for the model, as one short message; "" when nothing is to be
    fixed. `left` says what is left of the run, such as "12 minutes". `without`:
    kinds that the model has just answered for."""
    sure = [f for f in self.findings.values() if f.status == "confirmed" and f.rank <= 4 and f.kind not in without][:limit]
    second = self.second()
    maybe = [f for f in self.findings.values() if f.status == "uncertain" and f.rank <= 3 and f.kind not in SECOND][:max(0, min(3, limit - len(sure)))]
    if not sure and not second:
      return ""
    files = bool(second) or any(f.file != FINAL for f in sure + maybe)  # what the answer claims, the files have to show
    lines = [f"[harness] {'The saved files were' if files else 'Your answer was'} compared with the task and with what your commands"
             " showed. Fix these points, most important first:"] if sure else []
    lines += [f"{i}. {self._line(f)}" for i, f in enumerate(sure, 1)]
    if second:
      lines += [READER_SAYS.removeprefix("[harness] ") if sure else READER_SAYS] + [f"{i}. {f.problem}" for i, f in enumerate(second, len(sure) + 1)]
    if maybe:
      lines += ["Look at these too; they may be right as they are:"] + [f"- {self._line(f)}" for f in maybe]
    if any(f.kind == "conflict" for f in sure + maybe):
      lines.append("Where two places differ, either may be the wrong one: find out from the source which is right, and change only the other.")
    lines.append("Rules: go back to the source a point is about, and recompute only a value that changes a conclusion. "
                 + ("Change the files themselves, and leave everything these points do not touch as it is." if files else
                    "Leave what these points do not touch as it is.")
                 + " If a point is mistaken, keep your work and say why in one line."
                 + (f" About {left} are left." if left else "")
                 + f" Then answer again with your {'summary' if files else 'complete answer'}.")
    self.sent = sure + second + maybe
    return "\n".join(lines)

  def _line(self, f: Finding) -> str:
    if f.kind in SECOND:
      return f.problem
    where = self._short(FINAL) if f.file == FINAL else f.file if "::" not in f.file else f"{posixpath.basename(f.file.split('::')[1])} in {posixpath.basename(f.file.split('::')[0])}"
    text = (f"{where}{', ' + f.where if f.where else ''} " if where else "") + f.problem + "."
    if f.task_quote and f.task_quote not in text:
      text += f' The task says: "{f.task_quote[:200]}".'
    if f.file_quote and f.kind not in ("working", "untrue"):
      text += f' It says: "{f.file_quote[:200]}".'
    if f.other_quote:
      text += f' The {"project file" if f.kind == "quotation" else "other"} says: "{f.other_quote[:200]}".'
    return text

  def open_points(self, second: bool = False, end: bool = False) -> list[str]:
    """What the files still show of the points sent to the model, and what its
    fix round broke. The words are those of the last check. `second`: with those of
    the second reader, which are no more than an opinion. `end`: for the reader of
    the finished work, who sees for himself how much a file says."""
    if not self.sent:
      return []
    keys = {f.key() for f in self.sent if f.status == "confirmed" or second and f.kind in SECOND and f.status == "uncertain"}
    points = [f for f in self.findings.values() if (f.key() in keys or f.status == "confirmed" and f.rank <= 1)
              and not (end and f.kind in ("thin", "one row"))]
    return [f"{self._short(f.file) + ' ' if f.file and f.kind not in SECOND else ''}{f.problem[:500]}" for f in points][:3]

  def summary(self) -> dict[str, Any]:
    """Counts and short lines for a trace; no source text."""
    count = lambda values: {v: values.count(v) for v in dict.fromkeys(values)}
    return {"requirements": count([r.kind for r in self.requirements]), "sources": count([r.state for r in self.sources.refs.values()]),
            "files": self.checked, "numbers": self.standing, "unread_files": self.unread[:6], "findings": count([f"{f.kind}: {f.status}" for f in self.findings.values()]),
            "items": [f"{f.id} r{f.rank} {f.status} {self._short(f.file) if f.file else ''}: {f.problem}"[:220] for f in self.findings.values()][:20],
            "to_read": len(self.first_reads()), "sent": {f.id: f.status for f in self.sent}}
