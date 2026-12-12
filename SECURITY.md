# Security

Zipsa opens files that come from other people, so security reports matter a lot to us.

## Reporting a problem

Please do not open a public issue for a security problem. Email **wind2sp@9rowpar.com** with:

- the Zipsa version (Settings menu → About)
- what happens, and what you expected
- a sample archive or steps to reproduce, if you can share one

We will reply within a few days, fix confirmed problems in a new release, and credit you if you wish.

## In scope

- Files written outside the chosen folder while extracting (path traversal, links)
- Risky files that the safety check should flag but does not
- Crashes or hangs caused by a crafted archive
- Problems in automatic updates (download, hash check, replacement)

Only the latest release is supported.
