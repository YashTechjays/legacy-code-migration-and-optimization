from lma.adapters.php.adapter import Dyn, FileDir, Lit, parse_php
from lma.ir import EdgeKind


def parse(code: str, path: str = "page.php"):  # type: ignore[no-untyped-def]
    return parse_php("r", path, code.encode())


def test_heredoc_and_concat_sql() -> None:
    res = parse(
        "<?php function f($t) {\n"
        "  $a = <<<SQL\nSELECT * FROM users\nSQL;\n"
        "  $b = 'DELETE FROM ' . 'logs WHERE id = ' . $t;\n}\n"
    )
    edges = {(e.kind, res.graph.nodes[e.dst].name) for e in res.graph.edges.values()}
    assert (EdgeKind.READS, "users") in edges
    assert (EdgeKind.WRITES, "logs") in edges


def test_include_forms() -> None:
    res = parse(
        "<?php require_once __DIR__ . '/a.php'; include dirname(dirname(__FILE__)) . '/b.php';"
        " include $x . '.php'; include 'c.php';"
    )
    assert [i.parts for i in res.includes] == [
        [FileDir(0), Lit("/a.php")],
        [FileDir(1), Lit("/b.php")],
        [Dyn("$x"), Lit(".php")],
        [Lit("c.php")],
    ]


def test_dispatch_fallthrough_and_request_var() -> None:
    res = parse(
        "<?php $a = $_REQUEST['do'];\nswitch ($a) {\n case 'x':\n case 'y': go_y(); break;\n"
        " default: home();\n}\n"
    )
    routes = {d.endpoint_uid: d.callees for d in res.dispatch}
    assert routes == {
        "Endpoint:r:ANY /page.php?do=x": ["go_y"],
        "Endpoint:r:ANY /page.php?do=y": ["go_y"],
    }


def test_session_write_vs_read() -> None:
    res = parse("<?php $_SESSION['cart'] = 1; echo $_SESSION['user'];")
    access = {
        res.graph.nodes[e.dst].name: e.props["access"]
        for e in res.graph.edges.values()
        if e.kind == EdgeKind.USES_CONFIG
    }
    assert access == {"cart": "write", "user": "read"}


def test_lib_file_is_not_an_endpoint_and_cli_detection() -> None:
    assert not parse("<?php echo 'x';", "lib/helpers.php").is_web_entry
    assert parse("<?php echo 'x';", "public/index.php").is_web_entry
    cli = parse("<?php if (php_sapi_name() == 'cli') { echo $argv[1]; }", "tool.php")
    assert cli.is_cli_script and not cli.is_web_entry


def test_magic_methods_and_dynamic_calls() -> None:
    res = parse("<?php class A { function __call($n, $a) {} }\n$f = 'x'; $f(); $o->$m();")
    cls = next(n for n in res.graph.nodes.values() if n.name == "A")
    assert cls.props.get("has_magic_methods") is True
    assert [c.kind for c in res.calls if c.kind == "dynamic"] == ["dynamic", "dynamic"]


def test_deprecated_api_inventory() -> None:
    res = parse("<?php mysql_query('SELECT 1 FROM t'); ereg('a', 'b');")
    assert res.graph.nodes[res.file_uid].props["deprecated_apis"] == ["ereg", "mysql_query"]


def test_syntax_errors_are_counted_not_fatal() -> None:
    res = parse("<?php function broken( { echo 'x';")
    assert res.parse_errors > 0
