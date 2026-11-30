"""Validated identifiers and paths for the iOS template and planning API."""
import re
import unicodedata


MAX_PATH_BYTES = 512
MAX_COMPONENT_BYTES = 128
MAX_PATH_DEPTH = 16
MAX_IDENTIFIER_LENGTH = 64
# render_project also creates a test bundle with the suffix ".tests".
MAX_BUNDLE_ID_LENGTH = 249
# Reject contextual keywords as well: accepting them here buys little and can
# make a template's declaration or import invalid as the language evolves.
_SWIFT_KEYWORDS = frozenset(
    """actor Any any as associatedtype async await borrowing break case catch class
    consume consuming continue convenience copy default defer deinit didSet discard distributed
    do dynamic each else enum extension fallthrough false fileprivate final for
    func get guard if import in indirect infix init inout internal is isolated
    lazy let macro mutating nil nonisolated nonmutating open operator optional
    override package postfix precedencegroup prefix private protocol public
    repeat required rethrows return self Self sending set some static struct
    subscript super switch throw throws true try typealias unowned var weak where
    while willSet yield Type Protocol _""".split()
)
_IMPORTED_MODULES = frozenset(
    {"Swift", "Foundation", "SwiftUI", "Combine", "Testing",
     "iOSCleanNetwork", "iOSCleanNetworkTesting"}
)
_PROTECTED_COMPONENTS = frozenset({".git", ".hg", ".svn", ".cleannetwork"})
_IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\Z", re.ASCII)
_BUNDLE_LABEL = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\Z", re.ASCII)


class PlanError(ValueError):
    """A validation failure with a stable code for CLI and MCP callers."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


def identifier(value: str, field: str) -> str:
    if (not isinstance(value, str) or len(value) > MAX_IDENTIFIER_LENGTH
            or not _IDENTIFIER.fullmatch(value)
            or value in _SWIFT_KEYWORDS or value in _IMPORTED_MODULES):
        raise PlanError(
            "invalid_identifier",
            f"{field} must be a nonreserved ASCII Swift identifier of 1–64 characters.",
        )
    return value


def bundle_identifier(value: str) -> str:
    if not isinstance(value, str) or not 1 <= len(value) <= MAX_BUNDLE_ID_LENGTH:
        raise PlanError("invalid_bundle_id", "bundle_id must be at most 249 ASCII characters.")
    labels = value.split(".")
    if (len(labels) < 2 or not value[0].isascii() or not value[0].isalpha()
            or any(not _BUNDLE_LABEL.fullmatch(label) for label in labels)):
        raise PlanError(
            "invalid_bundle_id",
            "bundle_id must use reverse-DNS labels of 1–63 ASCII letters, digits or hyphens.",
        )
    return value


def relative_path(value: str, field: str = "directory") -> str:
    if not isinstance(value, str) or not value:
        raise PlanError("invalid_path", f"{field} must be a nonempty repository-relative path.")
    if len(value) > MAX_PATH_BYTES:
        raise PlanError("limit_exceeded", f"{field} exceeds the path length limit.")
    try:
        length = len(value.encode("utf-8"))
    except UnicodeEncodeError:
        raise PlanError("invalid_path", f"{field} must be valid UTF-8 text.") from None
    parts = value.split("/")
    if length > MAX_PATH_BYTES or len(parts) > MAX_PATH_DEPTH:
        raise PlanError("limit_exceeded", f"{field} exceeds the path length or depth limit.")
    if unicodedata.normalize("NFC", value) != value:
        raise PlanError("invalid_path", f"{field} must use NFC Unicode normalization.")
    for part in parts:
        if (not part or part in {".", ".."} or part != part.strip()
                or part.endswith(".") or part.casefold() in _PROTECTED_COMPONENTS):
            raise PlanError("invalid_path", f"{field} contains an unsafe path component.")
        if len(part.encode("utf-8")) > MAX_COMPONENT_BYTES:
            raise PlanError("limit_exceeded", f"{field} contains an overlong path component.")
        if any(char not in "._-+ " and unicodedata.category(char)[0] not in "LMN" for char in part):
            raise PlanError("invalid_path", f"{field} contains an unsupported path character.")
    return value
