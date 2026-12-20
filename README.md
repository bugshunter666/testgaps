# testgaps

[![ci](https://github.com/bugshunter666/testgaps/actions/workflows/ci.yml/badge.svg)](https://github.com/bugshunter666/testgaps/actions/workflows/ci.yml)

Which external and public functions of a Foundry project no test ever calls.

```
pipx install git+https://github.com/bugshunter666/testgaps
```

Coverage answers "did this line run". It does not answer "was this function ever called at all". A contract can show ninety percent line coverage while an entire `rescue()`, `setFee()` or `upgradeTo()` has never been touched by a single test, because nothing in the suite ever reaches it. `testgaps` reads the ABI `forge build` produced, reads the test sources, and names the functions with no caller. It is one question, asked precisely.

## Use

```sh
cd my-foundry-project
testgaps
testgaps --sources test script --fail-under 80
testgaps --contract Vault --exclude rescue --json
```

Exit code `0` when it ran, `1` when `--fail-under` is set and the surface is below it, `2` when it could not read the project.

| Flag | What it does |
| --- | --- |
| `--out` | the build output directory, `out` by default |
| `--sources` | directories holding the tests, `test` by default; add `script` to count deploy scripts |
| `--contract` | one contract, by name |
| `--exclude` | a function name or signature allowed to have no test, repeatable |
| `--fail-under` | exit `1` below this percentage, for a pipeline |
| `--include-tests`, `--include-deps` | also read test contracts and `lib/` dependencies, off by default because their surface is not your code |

## A real run

Against `evm-invariant-harness`, a Foundry repo with three contracts that have external functions:

```
$ testgaps
3 contract(s), 26 external function(s), 17 called by a test, 9 not called
surface covered: 65.4%

  MockToken       allowance(address,address)  [view]  0xdd62ed3e
  MockToken       decimals()  [view]  0x313ce567
  MockToken       name()  [view]  0x06fdde03
  MockToken       symbol()  [view]  0x95d89b41
  MockToken       transferFrom(address,address,uint256)  [state changing]  0x23b872dd
  MockVault       asset()  [view]  0x38d52e0f
  MockVault       previewDeposit(uint256)  [view]  0xef8b30f7
  MockVaultBuggy  asset()  [view]  0x38d52e0f
  MockVaultBuggy  previewDeposit(uint256)  [view]  0xef8b30f7

a function nothing calls is a function nothing proves
```

Nine functions nothing calls, and the ones that are called are the ones the invariant tests drive. The harness library itself has no external functions, so it does not appear: a `library` with `internal` functions is not part of a contract's callable surface.

## What it does not do

- **It is not a review.** A function that a test calls is not a function that a test checks. `testgaps` says "nothing calls this"; it says nothing about whether the calls that do happen assert anything. Mutation testing answers that different question.
- **It matches text, not a call graph.** A function counts as called when the sources contain `.name(` or `.name{`, or when its four byte selector appears as a hex constant for a low level call. A call assembled through a helper that never mentions the name, or made from a contract outside `--sources`, will be reported as a gap. That is a false positive, and it is the direction a review tool should err in.
- **It does not measure line or branch coverage.** Use `forge coverage` for that. The two numbers answer different questions and a project wants both.
- **It reads Solidity tests only.** A project tested from Python or TypeScript through `ffi` or an RPC client will show everything as a gap unless the test sources are Solidity.
- **It does not know which functions matter.** A getter with no test is often fine; a `setOwner` with no test is not. The tool lists the gaps and the `--exclude` list records the decision; the decision is yours.
- **It is one check, not a workflow.** It produces no report, keeps no record of a review, and does not judge severity. It is a small tool that answers one question about one project.

## Tests

19 unit tests with no chain and no forge: artifacts and sources are fixtures, including an interface that must be skipped, a `lib/` dependency that must be filtered out, a comment that mentions a function and must not count as a call, a call with `{value: ...}` options, and the three exit codes.

CI runs those on Python 3.9, 3.10 and 3.12, and adds a job against a real Foundry project: build a contract with three functions, call two of them from a test, require the third to be named, and require `--fail-under 100` to exit `1`.
