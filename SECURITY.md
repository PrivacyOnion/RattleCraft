# Security

## Report a vulnerability

Please do not open a public issue. Use **Security → Report a vulnerability** on this repository, which
opens a private report. Say which version or commit, how to reproduce it, and what an attacker gains.

Crashes from a hostile client, item duplication, world damage without permission and anything that gets
around operator rights, the whitelist or the panel sign-in all count.

## What to expect

Rattlestone is an experimental project kept by a small team, with no promised response time. Fixes go to
`main` and the next release; older releases are not patched.

## Known limits

- With `premium=false` (the default) player names are not verified.
- The encryption used by `premium=true` is the server's own code and has not been audited.
- The optional web panel speaks plain HTTP: keep it on a private network.
