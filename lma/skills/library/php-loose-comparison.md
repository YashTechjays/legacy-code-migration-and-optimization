---
name: php-loose-comparison
description: The PHP code compares or tests values loosely (==, !=, if ($x), empty(), in_array, switch) on request input or database strings.
version: 1
scope: modeb
---
Python has no loose comparison. A straight translation of `==` or `if ($x)` changes which
branch runs for some inputs, and the recorded cases (including hidden ones) will show it.

1. Find the loose tests in the script: `==`, `!=`, `if ($x)`, `!$x`, `empty()`, `switch`,
   and `in_array` / `array_search` without the strict flag.
2. For each, write down the types that can arrive. Request values (`$_GET`, `$_POST`) and
   mysql_* results are strings or null, never ints.
3. Translate the PHP rule, not the symbol:
   - Falsy in PHP: `""`, `"0"`, `0`, `0.0`, `null`, `false`, `[]`. In Python `"0"` is
     truthy: write the test out (`x in ("", "0", None)`).
   - Two numeric strings compare as numbers: `"1" == "01"` and `"10" == "1e1"` are true.
   - A number against a non-numeric string depends on the PHP version: `0 == "abc"` is
     true before PHP 8 and false from PHP 8. Use the legacy runtime's version (the spec
     states it).
   - `null == ""` and `null == 0` are true; `null == "0"` is false.
   - `switch` uses loose comparison.
   - `intval("12abc")` is 12 and `intval("abc")` is 0; Python's `int()` raises on both.
4. Put the rule in one small helper per kind (php_truthy, php_loose_eq, php_intval) and
   use it where the PHP was loose. Do not sprinkle `str()` / `int()` casts.
5. Where the PHP used `===`, use plain Python equality and keep the types as they arrive.
