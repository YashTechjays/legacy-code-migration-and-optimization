---
name: php-number-formatting
description: The PHP code rounds, divides or formats numbers (round, number_format, intdiv, %, money amounts in the response).
version: 1
scope: modeb
---
Amounts that differ by a cent fail the replay. PHP and Python disagree in four places.

1. Rounding: PHP `round()` and `number_format()` round half away from zero (2.5 -> 3,
   -2.5 -> -3). Python's `round()` rounds half to even (2.5 -> 2). Use
   `decimal.Decimal(str(x)).quantize(..., rounding=ROUND_HALF_UP)`.
2. Division: PHP `/` returns a float unless both operands are ints that divide exactly
   (`6 / 3` is int 3, `7 / 2` is 3.5). `intdiv()` and a cast `(int)` truncate toward zero;
   Python's `//` floors (`-7 // 2` is -4, PHP gives -3). Use `int(a / b)` for truncation.
3. Modulo: in PHP the result takes the sign of the left operand (`-7 % 3` is -1); in
   Python the sign of the right (`-7 % 3` is 2). Use `math.fmod` and convert to int.
4. Text form: PHP prints a float with up to 14 significant digits and no trailing zeros
   (`1.50` prints `1.5`, `3.0` prints `3`); `number_format($x, 2)` always prints two
   decimals and a thousands comma (`1,234.50`). Format explicitly; do not rely on `str()`.
5. In JSON, PHP `json_encode` writes `3.0` as `3.0` only from PHP 7.1 with
   serialize_precision -1; check a recorded response body before choosing.
6. Keep money as the PHP code keeps it (float or string). Do not switch the port to
   Decimal end to end: the response would then differ in other places.
