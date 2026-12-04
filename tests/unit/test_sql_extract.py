from lma.adapters.sql import analyse_query, looks_like_sql, parse_ddl


def accesses(sql: str) -> set[tuple[str, str]]:
    return {(t.table, t.access) for t in analyse_query(sql).tables}


def test_insert_writes_target_only() -> None:
    assert accesses("INSERT INTO orders (a) VALUES (__lma_var__)") == {("orders", "W")}


def test_insert_select_reads_source() -> None:
    assert accesses("INSERT INTO archive SELECT * FROM orders") == {
        ("archive", "W"),
        ("orders", "R"),
    }


def test_join_reads_both() -> None:
    assert accesses("SELECT * FROM orders o JOIN users u ON u.id = o.user_id") == {
        ("orders", "R"),
        ("users", "R"),
    }


def test_update_and_delete_write() -> None:
    assert accesses("UPDATE invoices SET x = 1 WHERE id = ?") == {("invoices", "W")}
    assert accesses("DELETE FROM carts WHERE id = 1") == {("carts", "W")}


def test_cte_is_not_a_table() -> None:
    got = accesses("WITH recent AS (SELECT * FROM orders) SELECT * FROM recent")
    assert got == {("orders", "R")}


def test_dynamic_table_flagged() -> None:
    (t,) = analyse_query("SELECT * FROM __lma_var__").tables
    assert t.dynamic


def test_unparseable_falls_back_to_regex() -> None:
    res = analyse_query("SELECT * FROM orders WHERE ((( broken")
    assert not res.parsed
    assert ("orders", "R") in {(t.table, t.access) for t in res.tables}


def test_looks_like_sql() -> None:
    assert looks_like_sql("  select id from users")
    assert not looks_like_sql("Select an option")
    assert not looks_like_sql("update your profile")


def test_ddl() -> None:
    ddl = parse_ddl(
        "CREATE TABLE a (id INT, name TEXT);\n\n"
        "CREATE PROCEDURE do_it()\nBEGIN SELECT 1; END;\n"
        "CREATE TABLE b (x INT);"
    )
    assert [(t.name, t.columns) for t in ddl.tables] == [("a", ["id", "name"]), ("b", ["x"])]
    assert ddl.procedures[0][0] == "do_it"
