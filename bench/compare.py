"""Check sorted pair exports with a streaming, bidirectional set difference."""

import argparse
import json
import re
from pathlib import Path


VARIANTS = ("static", "strict", "day")
SAMPLE_LIMIT = 3
PAIR_ROW = re.compile(rb"(-?[0-9]+),(-?[0-9]+)\n")


def read_pairs(path):
    """Reject malformed or unsorted inputs instead of silently normalizing them."""
    with path.open("rb") as stream:
        if stream.readline() != b"src,dst\n":
            raise ValueError(f"{path}:1: expected src,dst header with LF")
        previous = None
        for line_no, line in enumerate(stream, start=2):
            match = PAIR_ROW.fullmatch(line)
            if not match:
                raise ValueError(f"{path}:{line_no}: expected two integer columns with LF")
            pair = int(match[1]), int(match[2])
            if pair[0] == pair[1]:
                raise ValueError(f"{path}:{line_no}: endpoints must differ")
            if previous is not None and pair <= previous:
                reason = "duplicate pair" if pair == previous else "out of numeric order"
                raise ValueError(f"{path}:{line_no}: {reason}")
            previous = pair
            yield pair


def compare_files(expected, actual):
    """Validate all rows, counting missing and extra pairs in constant space."""
    left, right = read_pairs(expected), read_pairs(actual)
    common = missing = extra = 0
    missing_sample, extra_sample = [], []
    try:
        a, b = next(left, None), next(right, None)
        while a is not None or b is not None:
            if a == b:
                common += 1
                a, b = next(left, None), next(right, None)
            elif b is None or (a is not None and a < b):
                missing += 1
                if len(missing_sample) < SAMPLE_LIMIT:
                    missing_sample.append(a)
                a = next(left, None)
            else:
                extra += 1
                if len(extra_sample) < SAMPLE_LIMIT:
                    extra_sample.append(b)
                b = next(right, None)
    finally:
        left.close()
        right.close()
    return {
        "equal": missing == extra == 0,
        "expected": common + missing,
        "actual": common + extra,
        "missing": missing,
        "extra": extra,
        "missing_sample": missing_sample,
        "extra_sample": extra_sample,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expected", type=Path, required=True, help="directory or CSV file")
    parser.add_argument("--actual", type=Path, required=True, help="directory or CSV file")
    parser.add_argument("--variants", nargs="+", choices=VARIANTS, help="directory mode only")
    args = parser.parse_args(argv)
    try:
        if args.expected.is_dir() and args.actual.is_dir():
            results = {
                name: compare_files(args.expected / f"{name}.csv", args.actual / f"{name}.csv")
                for name in args.variants or VARIANTS
            }
        else:
            if args.variants:
                raise ValueError("--variants requires two directories")
            results = {"file": compare_files(args.expected, args.actual)}
    except (OSError, ValueError) as error:
        print(json.dumps({"equal": False, "error": str(error)}))
        return 2

    equal = all(result["equal"] for result in results.values())
    print(json.dumps({"equal": equal, "results": results}, separators=(",", ":")))
    return 0 if equal else 1


if __name__ == "__main__":
    raise SystemExit(main())
