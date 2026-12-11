---
name: nunit2-to-nunit3
description: A test project on NUnit 2 fails to build or run after the upgrade (missing attributes, ExpectedException, removed asserts).
version: 1
scope: dotnet
---
NUnit 2 does not run on .NET 10, so the test project moves to NUnit 3. Rule 3 still
holds: every assertion keeps its meaning, no test is removed, skipped or loosened.

Mechanical renames (same meaning):
- `[TestFixtureSetUp]` -> `[OneTimeSetUp]`; `[TestFixtureTearDown]` -> `[OneTimeTearDown]`.
- `[TestCase(..., Result = x)]` -> `[TestCase(..., ExpectedResult = x)]`.
- `Assert.IsNullOrEmpty(s)` -> `Assert.That(s, Is.Null.Or.Empty)`;
  `Assert.IsNotNullOrEmpty(s)` -> `Assert.That(s, Is.Not.Null.And.Not.Empty)`.
- `[Ignore]` now needs a reason: keep tests that were ignored as ignored, with the
  reason "ignored in the legacy suite". Never add `[Ignore]` to a test that ran before.

`[ExpectedException]` is removed. Rewrite, keeping what was checked:
- `[ExpectedException(typeof(T))]` -> wrap the statement that throws in
  `Assert.Throws<T>(() => ...)`. `Assert.Throws` wants exactly T, as the attribute did.
- If the attribute also checked `ExpectedMessage`, assert the message of the exception
  that `Assert.Throws` returns.
- Wrap only the statement that should throw, not the whole test body: a body-wide wrap
  passes when the wrong line throws.

Then run the tests. A test that fails on .NET 10 but passed on .NET Framework is a
finding about the port, not about the test: fix the production code or report it.
