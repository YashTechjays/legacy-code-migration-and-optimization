"""PHP adapter (tree-sitter-php first; nikic/PHP-Parser sidecar later)."""

from lma.adapters.php.adapter import PhpFileResult, parse_php

__all__ = ["PhpFileResult", "parse_php"]
