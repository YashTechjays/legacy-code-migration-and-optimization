---
name: plugin-dispatch
description: Code that runs modules chosen at run time (payment, shipping, order-total modules, handlers named in configuration or the database).
version: 2
---
Use this when the question touches code that loads modules, plug-ins or handlers whose
names are not written in the source: a list read from configuration or a database table,
a class name built from a variable, an include of a computed path.

1. Static analysis can show WHICH modules exist and WHERE they are dispatched. It cannot
   show which of them run on a given installation: that is decided by configuration.
2. Say so in the answer, using the word "configuration": "which modules run is decided
   by configuration, not by code". Put this sentence in the "Unknown / unresolved:" line
   and end it with the citation of the dispatch site, so it is a cited line.
3. The dispatch site is the loop, the `new $class` or the computed include that loads the
   modules. Cite it; do not cite only the modules.
4. List the modules found in the graph as "possible, not proven", each with its citation.
   If there are more than five, give the five most relevant to the question and the count
   of the rest.
5. If a module writes or reads the table the question is about, say that this happens
   only when that module is enabled in configuration.
6. Name what would settle it: the configuration table or file that lists the enabled
   modules, or a runtime trace.
7. Never pick one module as "the" module, and never describe a module as active.
