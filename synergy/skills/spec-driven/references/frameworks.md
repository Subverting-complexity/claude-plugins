# Examples as tests, by framework

Use the framework the project already has. This table gives the usual form for each one. The project's closest existing test wins over this table where they differ. Check a version-specific feature against the version the project uses.

| Framework | A table as a test | Name of each case | Report every mismatch | Expected to fail (a `(new)` row merged before the code) |
| --- | --- | --- | --- | --- |
| pytest (Python) | `@pytest.mark.parametrize` with a list of rows | `pytest.param(..., id="...")` | `pytest-check`, if the project has it | `pytest.param(..., marks=pytest.mark.xfail(strict=True, reason="new rule"))` |
| Jest (JavaScript, TypeScript) | `test.each` with a template-literal table | `$column` values in the test name | 1 `expect` for the whole result object | `test.failing` (Jest 28 or later) |
| Vitest | `test.each`, or `test.for` | `$column` values in the test name | `expect.soft` | `test.fails` |
| Playwright Test | a loop over the rows, 1 `test` each | the row in the test title | `expect.soft` | `test.fail()` in the test |
| Go `testing` | a slice of structs and `t.Run` for each | the `name` field | `t.Errorf`, not `t.Fatalf` | none: `t.Skip("new rule, not built")`, which does not run the test |
| JUnit 5 (Java, Kotlin) | `@ParameterizedTest` with `@CsvSource` or `@MethodSource` | `@ParameterizedTest(name = "...")` | `assertAll`, or AssertJ `SoftAssertions` | none: `@Disabled("new rule, not built")` |
| xUnit, NUnit, MSTest (.NET) | `[Theory]` with `[InlineData]` or `[MemberData]`; `[TestCase]`; `[DataRow]` | the display name or `TestName` | Shouldly `ShouldSatisfyAllConditions`, or a FluentAssertions `AssertionScope` | none: `Skip = "new rule, not built"` or `[Ignore]` |
| RSpec (Ruby) | a loop over the rows, 1 `it` each | the row in the `it` text | `aggregate_failures` | `pending "new rule"`, which runs the test and fails the run if it passes |
| Gherkin (Cucumber, Reqnroll, behave, pytest-bdd) | a `Scenario Outline` with an `Examples:` table, which can be the spec's table as it is | the scenario name and the row | each `Then` step reports alone | a tag such as `@new`, left out of the main run until the code is built |
| Bobcat (.NET, on xUnit v3) | `[BobcatTheory]` with `[BobcatExamples("""...""")]`, or a grid through `TableRunner` | `Name = "..."` on `[BobcatTheory]` or `[BobcatSpec]` | `SpecAssert.Check` | `Lifecycle = Lifecycle.Acceptance`; a run with `BOBCAT_LIFECYCLE=strict` fails on it |

## Notes

- **No expected-failure marker.** Where the framework has none, a skip is the fallback, and a skipped test does not run. Write the reason in the skip, and remove the skip in the change that builds the rule. Where the work and its tests land in 1 pull request, no marker is needed.
- **A strict marker is better.** A marker that fails the run when the test passes, such as `xfail(strict=True)` or RSpec `pending`, tells you when to remove it.
- **A grid.** Turn each cell into 1 case of 3 values, such as status, action and result, and use the table-driven form above.
- **Gherkin.** Use it only when the project already does. It needs step definitions for each sentence, so it costs more than a plain table-driven test.
- **Bobcat.** It needs xUnit v3 on Microsoft.Testing.Platform. Check its API at bobcat.jasperfx.net before you use it, because the attribute names above come from 1 worked example.
