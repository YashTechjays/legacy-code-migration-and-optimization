# Evidence: run trace as OpenTelemetry spans (11 Dec 2026, D31)

`lma trace-export runs/<id>.jsonl [--out f.json] [--endpoint http://host:4318]` turns a run's
JSONL trace into OTLP/JSON: one trace per run, a span per question, node and tool call, and
span events for routing, the citation check, memory and cap stops.

One live check, once, against Jaeger 1.62 (`jaegertracing/all-in-one`) in Docker on 127.0.0.1:

- [`memory-recall-run.jsonl`](memory-recall-run.jsonl): the source trace (a demo question,
  two answerer attempts, three tool calls).
- [`memory-recall-run.otlp.json`](memory-recall-run.otlp.json): the export, 10 spans.
- [`jaeger-readback.json`](jaeger-readback.json): the same trace read back from Jaeger's query
  API after `HTTP 200`: 10 spans, service `lma`, the parent links and the events
  (`memory_recall` on the planner, `citation_check` on both answerer attempts).

What is exported: names, timings, counts, cost, tool arguments and the question, redacted
again on the way out. Answer text and tool results are not exported. Nothing is sent unless
`--endpoint` or `LMA_OTLP_ENDPOINT` is set.

Limits: this is an export after the run, not live spans during it. Tool spans get their start
time from the recorded latency. Model turns are not separate spans (the trace has no event
per turn); tokens and cost sit on the question span. No hosted dashboard was set up.
