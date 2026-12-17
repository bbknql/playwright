# Source of the fixture of run 49951965644

- what: Windows, the A/B verdict (`diff.json`) of the host oracle in the candidate run (suite wrapper.e2e.ab_host, leg win-x86_64)
- repository: oss-invisible/firefox_antidetect_patch
- run: 49951965644

| fixture | origin file | sha256 of the origin file | sha256 of the fixture | bytes |
|---|---|---|---|---|
| diff-49951965644.json | ab-host/diff.json | ee6ac087abc0a14a6039d2ffda4278b171f2cba2c462100e6b6315bfe95c0e02 | ee6ac087abc0a14a6039d2ffda4278b171f2cba2c462100e6b6315bfe95c0e02 | 16109 |

## Reduction

None: the fixture is the origin file byte for byte (it holds only runner paths).

The row of `ci/ab-host-expected.json` is the output of `scripts/ci_ab_retail.py host-only --os windows` on this fixture, so its `diff_sha256` is the fixture's.
