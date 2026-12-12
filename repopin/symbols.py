"""Extract navigation hints, not a type-resolved call graph."""
from collections import Counter
from functools import lru_cache
from importlib import import_module
from pathlib import PurePosixPath
import re

from .search import Doc, parse, tokens

LANGUAGES = {
    ".py": "python", ".js": "javascript", ".jsx": "javascript", ".mjs": "javascript",
    ".cjs": "javascript", ".ts": "typescript", ".tsx": "tsx", ".go": "go",
    ".rs": "rust", ".java": "java", ".h": "c", ".c": "c", ".cpp": "cpp",
    ".cc": "cpp", ".hpp": "cpp", ".md": "markdown", ".rst": "plaintext",
    ".sql": "sql", ".css": "css", ".html": "html", ".vue": "html",
}
DECLARATIONS = {
    "function_declaration", "method_definition", "class_declaration", "method_declaration",
    "function_item", "struct_item", "enum_item", "interface_declaration", "type_spec",
    "type_alias_declaration", "function_declarator", "class_specifier", "struct_specifier",
    "constructor_declaration", "abstract_class_declaration", "trait_item", "type_item",
}
GENERIC = {"get", "set", "main", "run", "new", "init", "test", "all", "call", "name", "value"}


def language(path):
    return LANGUAGES.get(PurePosixPath(path).suffix.lower(), "plaintext")


@lru_cache(maxsize=10)
def grammar(lang):
    if lang not in {"javascript", "typescript", "tsx", "rust", "go", "java", "c", "cpp"}:
        return None
    try:
        from tree_sitter import Language
        module = import_module("tree_sitter_" + ("typescript" if lang == "tsx" else lang))
        attr = "language_" + lang if lang in {"tsx", "typescript"} else "language"
        return Language(getattr(module, attr)())
    except (ImportError, AttributeError, ValueError, TypeError):
        return None


def tree_names(text, lang):
    g = grammar(lang)
    if g is None:
        return {}
    from tree_sitter import Parser
    tree = Parser(g).parse(text.encode("utf8"))
    stack = [tree.root_node]
    definitions = {}
    while stack:
        node = stack.pop()
        stack.extend(reversed(node.named_children))
        name = None
        if node.type in DECLARATIONS:
            name = node.child_by_field_name("name") or node.child_by_field_name("declarator")
        elif node.type == "variable_declarator":
            value = node.child_by_field_name("value")
            if value is not None and value.type in {"arrow_function", "function_expression"}:
                name = node.child_by_field_name("name")
        if name is not None:
            word = name.text.decode("utf8", "replace").lower().strip("_")
            if word.isidentifier():
                definitions.setdefault(word, name.start_point[0] + 1)
    return definitions


def document(path, text):
    lang = language(path)
    if lang == "python":
        return parse(path, text)
    definitions = tree_names(text, lang)
    freq = Counter(tokens(path + "\n" + text))
    # Code references are only candidates. Shared words in docs do not form edges.
    uses = set()
    if lang not in {"markdown", "plaintext", "css", "html", "sql"}:
        uses = {s.lower().strip("_") for s in re.findall(
            r"\b([A-Za-z_]\w{2,})\s*\(", text)}
        uses.difference_update(definitions.keys() | GENERIC)
    return Doc(path, text.splitlines(), freq, sum(freq.values()), definitions, uses)


def links(docs):
    owners = {}
    for path, doc in docs.items():
        for name in doc.defs:
            if name not in GENERIC:
                owners[name] = path if name not in owners else None
    edges = []
    for path, doc in docs.items():
        for name in sorted(doc.imports):
            target = owners.get(name)
            if target and target != path:
                edges.append(dict(source=path, target=target, symbol=name,
                                  line=docs[target].defs[name],
                                  kind="import" if language(path) == "python" else "reference"))
    return edges
