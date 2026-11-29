from typing import List, Tuple

from bib_library_check.check import Line


def render(lines: List[Line], entries: int) -> Tuple[str, int]:
    out: List[str] = []
    findings = 0
    info = 0
    for line in lines:
        label = ("info " if line.info else "") + line.rule
        prefix = (line.key + ": ") if line.key else ""
        out.append("%s%s: %s" % (prefix, label, line.detail))
        if line.info:
            info += 1
        else:
            findings += 1
    out.append("summary: %d findings, %d info, %d entries" % (findings, info, entries))
    return "\n".join(out) + "\n", 1 if findings else 0
