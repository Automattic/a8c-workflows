"""Checks the rules the private dependencies broker applies to .github/a8c-apps.json that a JSON schema can't express.

The broker (wpcom's Strict_Json and Config) refuses a file over 64 KB, text PHP's json_decode() refuses, nesting
deeper than json_decode()'s depth of 8, a top-level value that isn't an object, a key repeated within one object
(compared after unescaping), and a number it reads as a float where it needs an integer. A refused file voids every
entry and grant in it. This also refuses what the broker reads but a reviewer may not: escapes in keys, which can
spell a broker key unreadably, \\u escapes anywhere, and invisible formatting characters such as bidi controls, which
can make a diff show something else. Prints one line per problem and exits 1 if there are any.

Usage: strict-json.py [--require <key>]... [--name <label>] <file>
"""

import json
import re
import sys
import unicodedata

MAX_BYTES = 65536
MAX_DEPTH = 8
PHP_INT_MAX = 2**63 - 1
BROKER_KEYS = ("privateDependencies", "downloadWorkflows", "privateDependencyGrants")
# In valid JSON every '"' outside a string opens one, so this finds each string in order.
STRING = re.compile(r'"(?:[^"\\]|\\.)*"', re.S)
KEY_AFTER = re.compile(r"[ \t\n\r]*:")
# A \u escape: one preceded by an even number of backslashes, so "\\u" (a backslash, then u) isn't one.
U_ESCAPE = re.compile(r"(?<!\\)(?:\\\\)*\\u")


class Refused(Exception):
    pass


class NotInt:
    """A number PHP decodes as a float: one with a fraction or exponent, or an integer outside PHP's int range."""


def pairs(items):
    seen = set()
    for key, _ in items:
        if key in seen:
            raise Refused(f"the key {json.dumps(key, ensure_ascii=False)} appears twice in one object")
        seen.add(key)
    return dict(items)


def constant(name):
    raise Refused(f"{name} isn't JSON")


def integer(text):
    # Python refuses to parse integers past 4,300 digits; PHP reads them as floats, like anything past 19.
    if len(text.lstrip("-")) > 19:
        return NotInt()
    value = int(text)
    return value if -PHP_INT_MAX - 1 <= value <= PHP_INT_MAX else NotInt()


def pointer(path):
    return "/" + "/".join(json.dumps(str(p))[1:-1].replace("~", "~0").replace("/", "~1") for p in path) if path else "(top level)"


# json_decode() counts a scalar as one level and each array or object around it as another, and an empty array or
# object as two: [1] and [] both need depth 2.
def depth(value):
    if not isinstance(value, (dict, list)):
        return 1
    children = value.values() if isinstance(value, dict) else value
    return 1 + max((depth(c) for c in children), default=1)


def not_ints(value, path):
    if isinstance(value, NotInt):
        yield path
    elif isinstance(value, dict):
        for key, child in value.items():
            yield from not_ints(child, path + (key,))
    elif isinstance(value, list):
        for i, child in enumerate(value):
            yield from not_ints(child, path + (i,))


def check(raw, required):
    if len(raw) > MAX_BYTES:
        return [f"the file is over {MAX_BYTES} bytes, the most the broker reads"]
    try:
        text = raw.decode("utf-8")
        doc = json.loads(text, object_pairs_hook=pairs, parse_constant=constant, parse_float=lambda _: NotInt(), parse_int=integer)
    except Refused as e:
        return [str(e)]
    except RecursionError:
        return [f"nested deeper than the broker reads (json_decode() depth {MAX_DEPTH})"]
    except (UnicodeDecodeError, ValueError) as e:
        return [f"not valid JSON: {e}"]
    if not isinstance(doc, dict):
        return ["the file must hold one JSON object"]
    # json_decode() turns {"0": …, "1": …} into a list, which the broker refuses.
    if doc and list(doc) == [str(i) for i in range(len(doc))]:
        return ["the top-level keys are 0, 1, 2…, which the broker reads as a list, not an object"]
    try:
        too_deep = depth(doc) > MAX_DEPTH
    except RecursionError:
        too_deep = True
    if too_deep:
        return [f"nested deeper than the broker reads (json_decode() depth {MAX_DEPTH})"]
    problems = []
    # Quoted as written: a decoded string can hold what the escapes were hiding.
    for m in STRING.finditer(text):
        if "\\" not in m.group():
            continue
        if KEY_AFTER.match(text, m.end()):
            problems.append(f"the key {m.group()} is written with escapes: write keys as plain text")
        elif U_ESCAPE.search(m.group()):
            problems.append(f"the string {m.group()} uses \\u escapes: write it as plain UTF-8")
    for c in sorted({c for c in text if unicodedata.category(c) == "Cf"}):
        problems.append(f"holds the invisible character U+{ord(c):04X} ({unicodedata.name(c, 'unnamed')}): remove it")
    for key in BROKER_KEYS:
        for path in not_ints(doc.get(key), (key,)):
            problems.append(f"{pointer(path)}: write numbers as plain integers, without a decimal point or exponent")
    for key in required:
        if key not in doc:
            problems.append(f"{key} is missing: without it the broker reads nothing from this file")
    return problems


# Every line starts with the file's name, so a control character in a key or path can't start a workflow command.
def clean(line):
    return re.sub(r"[\x00-\x1f\x7f]", lambda m: f"\\u{ord(m.group()):04x}", line)


def main():
    args = sys.argv[1:]
    required, name = [], None
    while len(args) > 1 and args[0] in ("--require", "--name"):
        if args[0] == "--require":
            required.append(args[1])
        else:
            name = args[1]
        args = args[2:]
    if len(args) != 1:
        sys.exit("usage: strict-json.py [--require <key>]... [--name <label>] <file>")
    name = name or args[0]
    try:
        with open(args[0], "rb") as f:
            raw = f.read(MAX_BYTES + 1)
    except OSError as e:
        print(clean(f"{name}: can't read it: {e.strerror}"))
        sys.exit(1)
    problems = check(raw, required)
    for p in problems:
        print(clean(f"{name}: {p}"))
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
