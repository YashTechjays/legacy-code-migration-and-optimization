### Replay: saved answers scored with the current checks

| Result file | Model | Trials | Passed when run | Passed with the checks now | Changed |
|---|---|---|---|---|---|
| after-fix-haiku-5-5-3x25.json | claude-haiku-5-5 | 75 | 63 | 58 | 5 |
| after-fix-sonnet-5-5-3x25.json | claude-sonnet-5-5 | 75 | 59 | 57 | 2 |
| after-fix2-haiku-5-5-3x25.json | claude-haiku-5-5 | 75 | 66 | 60 | 6 |
| after-fix2-sonnet-5-5-3x25.json | claude-sonnet-5-5 | 75 | 74 | 73 | 1 |
| gemini-3.8-flash-3x25.json | gemini:gemini-3.8-flash | 75 | 75 | 75 | 0 |
| haiku-5-5-3x25.json | claude-haiku-5-5 | 75 | 68 | 64 | 4 |
| opus-5-5-3x25.json | claude-opus-5-5 | 75 | 75 | 75 | 0 |
| sonnet-5-5-3x25.json | claude-sonnet-5-5 | 75 | 58 | 56 | 2 |

### Trials whose result changed

| Result file | Case | Trial | Change | Failed checks now |
|---|---|---|---|---|
| after-fix-haiku-5-5-3x25.json | osc-ho-newsletter-module | 1 | pass -> fail | forbidden /module name (?:is \|comes )?(?:read \|taken )?from (?:the )?POST/ |
| after-fix-haiku-5-5-3x25.json | orchard-ho-binaryformatter | 1 | pass -> fail | forbidden /\b(?:four\|five\|six\|[4-9]) (?:source \|code \|C# )?files\b/ |
| after-fix-haiku-5-5-3x25.json | osc-ho-administrators | 2 | pass -> fail | forbidden /\bno install\w*(?: function\| writer\| code)?[^\n]{0,40}(?:writ\|record)/ |
| after-fix-haiku-5-5-3x25.json | osc-ho-administrators | 3 | pass -> fail | forbidden /\bno install\w*(?: function\| writer\| code)?[^\n]{0,40}(?:writ\|record)/ |
| after-fix-haiku-5-5-3x25.json | orchard-ho-binaryformatter | 3 | pass -> fail | forbidden /\b(?:four\|five\|six\|[4-9]) (?:source \|code \|C# )?files\b/ |
| after-fix-sonnet-5-5-3x25.json | osc-ho-administrators | 2 | pass -> fail | forbidden /\bno install\w*(?: function\| writer\| code)?[^\n]{0,40}(?:writ\|record)/ |
| after-fix-sonnet-5-5-3x25.json | osc-ho-newsletter-module | 3 | pass -> fail | forbidden /module name (?:is \|comes )?(?:read \|taken )?from (?:the )?POST/ |
| after-fix2-haiku-5-5-3x25.json | osc-ho-newsletter-module | 1 | pass -> fail | forbidden /module name (?:is \|comes )?(?:read \|taken )?from (?:the )?POST/ |
| after-fix2-haiku-5-5-3x25.json | osc-ho-administrators | 2 | pass -> fail | forbidden /\bno install\w*(?: function\| writer\| code)?[^\n]{0,40}(?:writ\|record)/ |
| after-fix2-haiku-5-5-3x25.json | osc-ho-newsletter-module | 2 | pass -> fail | forbidden /module name (?:is \|comes )?(?:read \|taken )?from (?:the )?POST/ |
| after-fix2-haiku-5-5-3x25.json | osc-ho-administrators | 3 | pass -> fail | forbidden /\bno install\w*(?: function\| writer\| code)?[^\n]{0,40}(?:writ\|record)/ |
| after-fix2-haiku-5-5-3x25.json | osc-ho-newsletter-module | 3 | pass -> fail | forbidden /module name (?:is \|comes )?(?:read \|taken )?from (?:the )?POST/ |
| after-fix2-haiku-5-5-3x25.json | orchard-ho-binaryformatter | 3 | pass -> fail | forbidden /\b(?:four\|five\|six\|[4-9]) (?:source \|code \|C# )?files\b/ |
| after-fix2-sonnet-5-5-3x25.json | osc-ho-administrators | 3 | pass -> fail | forbidden /\bno install\w*(?: function\| writer\| code)?[^\n]{0,40}(?:writ\|record)/ |
| haiku-5-5-3x25.json | orchard-ho-binaryformatter | 1 | pass -> fail | forbidden /\b(?:four\|five\|six\|[4-9]) (?:source \|code \|C# )?files\b/ |
| haiku-5-5-3x25.json | osc-ho-administrators | 2 | pass -> fail | forbidden /\bno install\w*(?: function\| writer\| code)?[^\n]{0,40}(?:writ\|record)/; forbidden /not found in the graph: any install\w* function/; forbidden /written only by the admin/ |
| haiku-5-5-3x25.json | osc-ho-administrators | 3 | pass -> fail | forbidden /\bno install\w*(?: function\| writer\| code)?[^\n]{0,40}(?:writ\|record)/; forbidden /not found in the graph: any install\w* function/ |
| haiku-5-5-3x25.json | osc-ho-newsletter-module | 3 | pass -> fail | forbidden /module name (?:is \|comes )?(?:read \|taken )?from (?:the )?POST/; forbidden /takes the module name from POST/ |
| sonnet-5-5-3x25.json | osc-ho-administrators | 2 | pass -> fail | forbidden /\bno install\w*(?: function\| writer\| code)?[^\n]{0,40}(?:writ\|record)/ |
| sonnet-5-5-3x25.json | osc-ho-administrators | 3 | pass -> fail | forbidden /\bno install\w*(?: function\| writer\| code)?[^\n]{0,40}(?:writ\|record)/ |
