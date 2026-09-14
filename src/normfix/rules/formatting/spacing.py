import re

from normfix.core.models import Edit
from normfix.rules.base import FixContext, Fixer
from normfix.rules.formatting.helpers import line_ranges

MAX_LINE_LENGTH = 80


def _visual_width(text: str) -> int:
    column = 0
    for char in text:
        if char == "\t":
            column += 8 - (column % 8)
        else:
            column += 1
    return column


def _extract_leading_whitespace(line: str) -> tuple[str, str]:
    for i, char in enumerate(line):
        if char not in " \t":
            return line[:i], line[i:]
    return line, ""


def _collapse_spaces_in_content(content: str) -> str:
    out: list[str] = []
    quote = None
    escaped = False
    index = 0
    while index < len(content):
        char = content[index]
        nxt = content[index + 1] if index + 1 < len(content) else ""
        if quote:
            out.append(char)
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == quote:
                quote = None
            index += 1
            continue
        if char in "'\"":
            quote = char
            out.append(char)
            index += 1
            continue
        if char == "/" and nxt == "/":
            out.append(content[index:])
            break
        if char == " " and index + 1 < len(content):
            out.append(" ")
            index += 1
            while index < len(content) and content[index] == " ":
                index += 1
            continue
        out.append(char)
        index += 1
    return "".join(out)


def _collapse_safe_redundancies(content: str) -> str:
    result = re.sub(r"\s+", " ", content)
    result = re.sub(r"\s*([(),;:])\s*", r"\1", result)
    result = re.sub(r"\s+", " ", result)
    return result


class ConsecutiveSpacesFixer(Fixer):
    id = "consecutive-spaces"
    description = "Collapse consecutive code spaces without touching literals."
    rule_codes = {"CONSECUTIVE_SPC"}
    priority = 200

    def supports(self, diagnostic) -> bool:
        return diagnostic.rule in self.rule_codes

    def plan(self, context: FixContext) -> list[Edit]:
        edits = []
        for _, start, line in line_ranges(context.source.content):
            replacement = self._normalize(line)
            if replacement != line:
                edits.append(Edit(start, start + len(line), replacement, self.id))
        return edits

    @staticmethod
    def _normalize(line: str) -> str:
        leading, rest = _extract_leading_whitespace(line)
        if not rest:
            return line
        collapsed = _collapse_spaces_in_content(rest)
        if _visual_width(leading + collapsed) <= MAX_LINE_LENGTH:
            return leading + collapsed
        reduced = _collapse_safe_redundancies(rest)
        if reduced != collapsed:
            candidate = leading + _collapse_spaces_in_content(reduced)
            if _visual_width(candidate) <= MAX_LINE_LENGTH:
                return candidate
        return leading + collapsed


class FunctionSpacingFixer(Fixer):
    id = "space-before-function"
    description = "Use a tab between a function return type and name."
    rule_codes = {"SPACE_BEFORE_FUNC"}
    priority = 210

    def supports(self, diagnostic) -> bool:
        return diagnostic.rule in self.rule_codes

    def plan(self, context: FixContext) -> list[Edit]:
        edits = []
        pattern = re.compile(
            r"^(?P<indent>[ \t]*)(?P<type>"
            r"(?:(?:static|extern|const|volatile|unsigned|signed|long|short)\s+)*"
            r"(?:void|char|short|int|long|float|double|size_t|ssize_t|bool|"
            r"struct\s+[A-Za-z_]\w*|enum\s+[A-Za-z_]\w*|"
            r"union\s+[A-Za-z_]\w*|[A-Za-z_]\w*)"
            r")\s+(?P<pointer>\*\s*)?(?P<name>[A-Za-z_]\w*)\s*\("
        )
        for _, start, line in line_ranges(context.source.content):
            match = pattern.match(line)
            if not match:
                continue
            prefix = match.group("indent")
            pointer = "*" if match.group("pointer") else ""
            tail = line[match.end():]
            replacement = (
                prefix
                + match.group("type")
                + "\t"
                + pointer
                + match.group("name")
                + "("
                + tail
            )
            if replacement != line:
                edits.append(Edit(start, start + len(line), replacement, self.id))
        return edits


class SpaceReplaceTabFixer(Fixer):
    id = "space-replace-tab"
    description = "Replace leading indentation spaces with tabs."
    rule_codes = {"SPACE_REPLACE_TAB"}
    priority = 220

    def supports(self, diagnostic) -> bool:
        return diagnostic.rule in self.rule_codes

    def plan(self, context: FixContext) -> list[Edit]:
        edits = []
        paren_depth = 0
        for _, start, line in line_ranges(context.source.content):
            if not line or line.lstrip().startswith("#"):
                continue
            stripped = line.lstrip(" \t")
            paren_delta = stripped.count("(") - stripped.count(")")
            if paren_depth > 0:
                paren_depth += paren_delta
                if paren_depth <= 0:
                    paren_depth = 0
                continue
            if paren_delta > 0:
                paren_depth = paren_delta
                continue
            leading = len(line) - len(line.lstrip(" \t"))
            if not leading:
                continue
            prefix = line[:leading]
            if " " not in prefix:
                continue
            spaces = len(prefix.replace("\t", ""))
            tabs = spaces // 4
            remainder = spaces % 4
            normalized = "\t" * tabs + " " * remainder
            replacement = normalized + line[leading:]
            if replacement != line:
                edits.append(Edit(start, start + len(line), replacement, self.id))
        return edits
