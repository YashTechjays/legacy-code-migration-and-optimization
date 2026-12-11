---
name: json-serializer-swap
description: The unit uses JavaScriptSerializer (System.Web.Extensions) or another JSON API that .NET 10 does not have.
version: 1
scope: dotnet
---
`JavaScriptSerializer` is gone in .NET 10. A replacement that compiles is easy; one that
writes the same JSON text is the actual task (rule 1: same output formats).

1. Find every call (search for `JavaScriptSerializer`, `Serialize(`, `Deserialize`).
   Note what is serialized: DateTime, decimal, enum, Dictionary, null properties,
   anonymous types.
2. Replace with `System.Text.Json.JsonSerializer` (part of .NET 10, no package).
3. Know where the two differ, and set options or converters so the text stays the same:
   - DateTime: the old serializer writes `"\/Date(1700000000000)\/"`; System.Text.Json
     writes ISO 8601. Keep the old form with a JsonConverter if any caller or stored
     data reads it.
   - Property names: the old serializer keeps them as declared. Do not turn on a
     camelCase naming policy.
   - Enums: the old serializer writes the number. Do not add JsonStringEnumConverter.
   - Null properties are written by both; do not set an ignore condition.
   - Deserializing: the old serializer matches names case-insensitively; set
     `PropertyNameCaseInsensitive = true`.
   - Characters outside ASCII and `<`, `>`, `&` are escaped by both, but not always with
     the same letters; compare the text.
4. If the project has tests that assert JSON text, run them. If it has none, say so in
   your summary and list each type whose JSON you could not compare.
5. Never change an expected JSON string in a test to make it pass.
