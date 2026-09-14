from dataclasses import dataclass
from pathlib import Path

from normfix.cli.app import _apply_file
from normfix.core.models import SourceFile
from normfix.rules.builtin import create_registry


@dataclass(frozen=True)
class Diagnostic:
    rule: str


def apply(source_text: str, *rules: str) -> str:
    diagnostics = [Diagnostic(rule) for rule in rules]
    return _apply_file(
        SourceFile(Path("test.c"), source_text),
        diagnostics,
        create_registry(),
    ).content


def test_invalid_header_is_never_touched() -> None:
    source = "/* user header - leave this alone */\nint foo(void)\n{\n    return (0);\n}"
    fixed = apply(source, "INVALID_HEADER", "TOO_FEW_TAB", "BRACE_SHOULD_EOL")

    assert fixed.startswith("/* user header - leave this alone */\n")
    assert "# **************************************************************************** #" not in fixed


def test_function_body_indentation_is_preserved_correctly() -> None:
    source = (
        "int ft_isalpha(char c)\n"
        "{\n"
        "    if ((c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z'))\n"
        "        return (1);\n"
        "    return (0);\n"
        "}"
    )
    fixed = apply(source, "TOO_FEW_TAB", "SPACE_BEFORE_FUNC", "BRACE_SHOULD_EOL")

    assert "int\tft_isalpha(char c)\n" in fixed
    assert "\tif ((c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z'))\n" in fixed
    assert "\t\treturn (1);\n" in fixed
    assert "\treturn (0);\n" in fixed
    assert fixed.endswith("}\n")


def test_local_declarations_use_common_tab_stop() -> None:
    source = (
        "void test(void)\n"
        "{\n"
        "    char c;\n"
        "    int index;\n"
        "    unsigned char *data;\n"
        "    index = 0;\n"
        "}"
    )
    fixed = apply(
        source,
        "MISALIGNED_VAR_DECL",
        "SPACE_REPLACE_TAB",
        "NL_AFTER_VAR_DECL",
    )

    assert "\tchar\t\t\tc;\n" in fixed
    assert "\tint\t\t\t\tindex;\n" in fixed
    assert "\tunsigned char\t*data;\n" in fixed
    assert "\n\tindex = 0;\n" in fixed


def test_declaration_assignment_is_split_before_alignment() -> None:
    source = (
        "void test(void)\n"
        "{\n"
        "    unsigned char *data = (unsigned char *)0;\n"
        "    data = 0;\n"
        "}"
    )
    fixed = apply(source, "DECL_ASSIGN_LINE", "MISALIGNED_VAR_DECL")

    assert "unsigned char\t*data;" in fixed
    assert "data = (unsigned char *)0;" in fixed
    assert "data = 0;" in fixed


def test_array_initializer_not_split() -> None:
    source = (
        "void test(void)\n"
        "{\n"
        '    char src[] = "hello";\n'
        "}"
    )
    fixed = apply(source, "DECL_ASSIGN_LINE")
    assert 'char src[] = "hello";' in fixed
    assert "char src;" not in fixed


def test_array_explicit_size_not_split() -> None:
    source = (
        "void test(void)\n"
        "{\n"
        '    char src[6] = "hello";\n'
        "}"
    )
    fixed = apply(source, "DECL_ASSIGN_LINE")
    assert 'char src[6] = "hello";' in fixed


def test_array_pointer_not_split() -> None:
    source = (
        "void test(void)\n"
        "{\n"
        '    char *src[] = {"hello", "world"};\n'
        "}"
    )
    fixed = apply(source, "DECL_ASSIGN_LINE")
    assert 'char *src[] = {"hello", "world"};' in fixed


def test_regular_assignment_still_split() -> None:
    source = (
        "void test(void)\n"
        "{\n"
        "    int x = 5;\n"
        "}"
    )
    fixed = apply(source, "DECL_ASSIGN_LINE")
    assert "int" in fixed and "x;" in fixed
    assert "x = 5;" in fixed
    assert "int x = 5;" not in fixed


def test_pointer_assignment_still_split() -> None:
    source = (
        "void test(void)\n"
        "{\n"
        '    char *src = "hello";\n'
        "}"
    )
    fixed = apply(source, "DECL_ASSIGN_LINE")
    assert "char" in fixed and "*src;" in fixed
    assert 'src = "hello";' in fixed
    assert 'char *src = "hello";' not in fixed


def test_leading_whitespace_preserved() -> None:
    source = (
        "void test(void)\n"
        "{\n"
        "    int  x;\n"
        "}"
    )
    fixed = apply(source, "CONSECUTIVE_SPC")
    assert "    int x;" in fixed
    assert "     x" not in fixed


def test_consecutive_spaces_collapsed() -> None:
    source = (
        "void test(void)\n"
        "{\n"
        "    int  x  =  5;\n"
        "}"
    )
    fixed = apply(source, "CONSECUTIVE_SPC")
    assert "int x = 5;" in fixed


def test_string_literal_not_modified() -> None:
    source = (
        "void test(void)\n"
        "{\n"
        '    char s[] = "hello   world";\n'
        "}"
    )
    fixed = apply(source, "CONSECUTIVE_SPC")
    assert '"hello   world"' in fixed


def test_comment_not_modified() -> None:
    source = (
        "void test(void)\n"
        "{\n"
        "    int x;// hello   world\n"
        "}"
    )
    fixed = apply(source, "CONSECUTIVE_SPC")
    assert "// hello   world" in fixed


def test_long_line_reduced_safely() -> None:
    source = (
        "void test(void)\n"
        "{\n"
        "    int  x  =  5  +  10  +  15  +  20;\n"
        "}"
    )
    fixed = apply(source, "CONSECUTIVE_SPC")
    for line in fixed.split("\n"):
        if "x" in line and "=" in line:
            stripped = line.lstrip()
            assert "  " not in stripped
            break
