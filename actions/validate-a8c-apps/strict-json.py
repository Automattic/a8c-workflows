"""Checks the rules the private dependencies broker applies to .github/a8c-apps.json that a JSON schema can't express.

The broker (wpcom's Strict_Json and Config) refuses a file over 64 KB, text PHP's json_decode() refuses, nesting
deeper than json_decode()'s depth of 8, a top-level value that isn't an object, a key repeated within one object
(compared after unescaping), and a number it reads as a float where it needs an integer. A refused file voids every
entry and grant in it. Prints one line per problem and exits 1 if there are any.
"""

import json
import sys

MAX_BYTES = 65536
MAX_DEPTH = 8
PHP_INT_MAX = 2**63 - 1
BROKER_KEYS = ("privateDependencies", "downloadWorkflows", "privateDependencyGrants")


class Refused(Exception):
    pass


class Float(float):
    """A number PHP decodes as a float: one with a fraction or exponent, or an integer past PHP_INT_MAX."""


def pairs(items):
    seen = set()
    for key, _ in items:
        if key in seen:
            raise Refused(f"the key {json.dumps(key)} appears twice in one object")
        seen.add(key)
    return dict(items)


def constant(name):
    raise Refused(f"{name} isn't JSON")


def integer(text):
    value = int(text)
    return Float(value) if not -PHP_INT_MAX - 1 <= value <= PHP_INT_MAX else value


def pointer(path):
    return "/" + "/".join(str(p).replace("~", "~0").replace("/", "~1") for p in path) if path else "(top level)"


# json_decode() counts a scalar as one level and each array or object around it as another, and an empty array or
# object as two: [1] and [] both need depth 2.
def depth(value):
    if not isinstance(value, (dict, list)):
        return 1
    children = value.values() if isinstance(value, dict) else value
    return 1 + max((depth(c) for c in children), default=1)


def strings(value, path=()):
    if isinstance(value, dict):
        for key, child in value.items():
            yield key, path
            yield from strings(child, path + (key,))
    elif isinstance(value, list):
        for i, child in enumerate(value):
            yield from strings(child, path + (i,))
    elif isinstance(value, str):
        yield value, path


def floats(value, path):
    if isinstance(value, Float):
        yield path
    elif isinstance(value, dict):
        for key, child in value.items():
            yield from floats(child, path + (key,))
    elif isinstance(value, list):
        for i, child in enumerate(value):
            yield from floats(child, path + (i,))


def check(raw):
    if len(raw) > MAX_BYTES:
        return [f"the file is over {MAX_BYTES} bytes, the most the broker reads"]
    try:
        text = raw.decode("utf-8")
        doc = json.loads(text, object_pairs_hook=pairs, parse_constant=constant, parse_float=Float, parse_int=integer)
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
    if depth(doc) > MAX_DEPTH:
        return [f"nested deeper than the broker reads (json_decode() depth {MAX_DEPTH})"]
    problems = []
    for s, path in strings(doc):
        if any(0xD800 <= ord(c) <= 0xDFFF for c in s):
            problems.append(f"{pointer(path)}: a \\u escape is an unpaired UTF-16 surrogate, which json_decode() refuses")
    for key in BROKER_KEYS:
        for path in floats(doc.get(key), (key,)):
            problems.append(f"{pointer(path)}: write numbers as plain integers, without a decimal point or exponent")
    return problems


def main():
    if len(sys.argv) != 2:
        sys.exit("usage: strict-json.py <file>")
    name = sys.argv[1]
    try:
        with open(name, "rb") as f:
            raw = f.read(MAX_BYTES + 1)
    except OSError as e:
        sys.exit(f"{name}: can't read it: {e.strerror}")
    problems = check(raw)
    for p in problems:
        print(f"{name}: {p}")
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
