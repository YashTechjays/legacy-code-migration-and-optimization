"""SQL adapter (sqlglot): DDL import and query table extraction."""

from lma.adapters.sql.extract import (
    PLACEHOLDER,
    TableAccess,
    analyse_query,
    looks_like_sql,
    parse_ddl,
)

__all__ = ["PLACEHOLDER", "TableAccess", "analyse_query", "looks_like_sql", "parse_ddl"]
