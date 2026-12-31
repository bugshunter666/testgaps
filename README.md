# testgaps

Which external and public functions of a Foundry project no test ever calls.

```
pipx install testgaps
```

## Example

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

MIT. Source and issues: https://github.com/bugshunter666/testgaps
