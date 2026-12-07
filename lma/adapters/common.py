"""Shared by all language adapters: node keys and SQL -> READS/WRITES/CALLS edges."""

from __future__ import annotations

import re

from lma.adapters.sql import analyse_query, looks_like_sql
from lma.ir import Confidence, Edge, EdgeKind, Evidence, IRGraph
from lma.ir import Node as IRNode
from lma.ir import NodeKind as K
from lma.ir.models import PropValue

# `CALL proc(...)` (MySQL) / `EXEC proc` (SQL Server); bracketed T-SQL names allowed
PROC_CALL = re.compile(
    r"^\s*(?:CALL|EXEC(?:UTE)?)\s+[`\[]?([A-Za-z_][\w.\[\]]*)[`\]]?", re.IGNORECASE
)


def function_key(repo: str, qname: str) -> str:
    return f"{repo}:{qname}"


def overload_key(repo: str, qtype: str, signature: str) -> str:
    """One C# overload: "<repo>:Ns.Type::Method(int,string)". The node's `name` stays
    "Ns.Type::Method" (the method group); PHP has no overloads and keeps function_key."""
    return function_key(repo, f"{qtype}::{signature}")


def main_key(repo: str, path: str) -> str:
    return f"{repo}:{path}#main"


def file_key(repo: str, path: str) -> str:
    return f"{repo}:{path}"


def table_key(db: str, table: str) -> str:
    return f"{db}:{table}"


def endpoint_key(repo: str, route: str) -> str:
    return f"{repo}:{route}"


def proc_name(raw: str) -> str:
    """dbo.usp_X / [dbo].[usp_X] / usp_X -> usp_x (schema dropped, case-insensitive)."""
    return raw.replace("[", "").replace("]", "").split(".")[-1].lower()


def emit_sql_text(
    g: IRGraph, db: str, caller: str, sql: str, literal: bool, evidence: Evidence
) -> int:
    """READS/WRITES (or CALLS for `CALL/EXEC proc`) edges for one query. Returns edges added."""
    call = PROC_CALL.match(sql)
    if call:
        name = proc_name(call.group(1))
        proc = IRNode(kind=K.STORED_PROC, key=f"{db}:{name}", name=name, props={"db": db})
        g.add_node(proc)
        g.add_edge(Edge(kind=EdgeKind.CALLS, src=caller, dst=proc.uid, evidence=evidence,
                        props={"via": "sql CALL"}))  # fmt: skip
        return 1
    if not looks_like_sql(sql):
        return 0
    analysis = analyse_query(sql)
    added = 0
    for ta in analysis.tables:
        if ta.dynamic:
            continue  # table name itself unknown: surfaced via the function's props
        add_table_edge(g, db, caller, ta.table, ta.access, evidence,
                       Confidence.STATIC if analysis.parsed else Confidence.DYNAMIC,
                       {"sql_literal": literal})  # fmt: skip
        added += 1
    if any(ta.dynamic for ta in analysis.tables) and caller in g.nodes:
        g.nodes[caller].props["dynamic_table_sql"] = True
    return added


def add_table_edge(
    g: IRGraph,
    db: str,
    caller: str,
    table: str,
    access: str,
    evidence: Evidence,
    confidence: Confidence,
    props: dict[str, PropValue],
) -> None:
    node = IRNode(kind=K.DB_TABLE, key=table_key(db, table), name=table, props={"db": db})
    g.add_node(node)
    g.add_edge(
        Edge(
            kind=EdgeKind.WRITES if access == "W" else EdgeKind.READS,
            src=caller,
            dst=node.uid,
            confidence=confidence,
            evidence=evidence,
            props=dict(props),
        )
    )
