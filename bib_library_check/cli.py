import sys
from typing import Callable, List, Optional, TextIO, Tuple

from bib_library_check.bibtex import parse_bib
from bib_library_check.check import analyze
from bib_library_check.library import load_library
from bib_library_check.load import InputError, read_source
from bib_library_check.report import render


def read_role(role: str, path: str, read_bytes: Optional[Callable[[str, int], bytes]]) -> str:
    try:
        return read_source(path, read_bytes)
    except InputError as exc:
        raise InputError("%s: %s" % (role, exc))


def check_texts(bib_text: str, library_text: str) -> Tuple[str, int]:
    try:
        entries = parse_bib(bib_text)
    except InputError as exc:
        raise InputError("bib: %s" % exc)
    try:
        records = load_library(library_text)
    except InputError as exc:
        raise InputError("library: %s" % exc)
    return render(analyze(entries, records), len(entries))


def main(
    argv: List[str],
    stdout: TextIO,
    stderr: TextIO,
    read_bytes: Optional[Callable[[str, int], bytes]] = None,
) -> int:
    for arg in argv:
        if arg.startswith("-"):
            stderr.write("error: unknown option\n")
            return 2
    if len(argv) != 2:
        stderr.write("error: expected BIB and LIBRARY arguments\n")
        return 2
    try:
        bib_text = read_role("bib", argv[0], read_bytes)
        library_text = read_role("library", argv[1], read_bytes)
        out, code = check_texts(bib_text, library_text)
    except InputError as exc:
        stderr.write("error: %s\n" % exc)
        return 2
    stdout.write(out)
    return code


def main_cli() -> int:
    """Console-script entry point: run with the process argv and standard streams."""
    return main(sys.argv[1:], sys.stdout, sys.stderr)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:], sys.stdout, sys.stderr))
