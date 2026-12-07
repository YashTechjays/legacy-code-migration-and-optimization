# Rector negative controls (dry run, lma-rector:2, level sets up to PHP 8.3)

## PHP 5 file (tests/fixtures/php/rector/legacy/cart.php): must be reported

ran: True, 4.4 s, files 1, changed 1, counts {'modernize': 5, 'removed': 3, 'meaning-changed': 1}, runtime bound: below 7.0

| file | line | rule | kind | PHP |
|---|---:|---|---|---|
| cart.php | 3 | Php4ConstructorRector | meaning-changed | 8.0 |
| cart.php | 5 | VarToPublicPropertyRector | modernize | 5.2 |
| cart.php | 7 | ExplicitPublicClassMethodRector | modernize | None |
| cart.php | 9 | LongArrayToShortArrayRector | modernize | 5.4 |
| cart.php | 12 | ExplicitPublicClassMethodRector | modernize | None |
| cart.php | 16 | WhileEachToForeachRector | removed | 8.0 |
| cart.php | 25 | EregToPregMatchRector | removed | 7.0 |
| cart.php | 28 | CreateFunctionToAnonymousFunctionRector | removed | 8.0 |
| cart.php | 0 | ClosureToArrowFunctionRector | modernize | 7.4 |

## clean PHP 8.2 file (tests/fixtures/php/rector/modern/price.php): must not be reported

ran: True, 4.9 s, files 1, changed 0, counts {}, runtime bound: below None

## unparsable file + the PHP 5 file: bad.php excluded and listed, cart.php still reviewed

ran: True, 11.0 s, files 2, changed 1, counts {'modernize': 5, 'removed': 3, 'parse-error': 1, 'meaning-changed': 1}, runtime bound: below 7.0

excluded: [{'file': 'bad.php', 'line': 3, 'message': "Syntax error, unexpected '{', expecting T_VARIABLE"}]

| file | line | rule | kind | PHP |
|---|---:|---|---|---|
| bad.php | 3 | parse | parse-error | None |
| cart.php | 3 | Php4ConstructorRector | meaning-changed | 8.0 |
| cart.php | 5 | VarToPublicPropertyRector | modernize | 5.2 |
| cart.php | 7 | ExplicitPublicClassMethodRector | modernize | None |
| cart.php | 9 | LongArrayToShortArrayRector | modernize | 5.4 |
| cart.php | 12 | ExplicitPublicClassMethodRector | modernize | None |
| cart.php | 16 | WhileEachToForeachRector | removed | 8.0 |
| cart.php | 25 | EregToPregMatchRector | removed | 7.0 |
| cart.php | 28 | CreateFunctionToAnonymousFunctionRector | removed | 8.0 |
| cart.php | 0 | ClosureToArrowFunctionRector | modernize | 7.4 |

