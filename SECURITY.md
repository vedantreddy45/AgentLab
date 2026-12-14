# Security policy

AgentLab is a local simulator for synthetic refund tasks. Do not connect it
to a payment processor or use production records. Local policies execute
trusted Python in the same process as the verifier. Never run unreviewed
policies. Checksums detect evidence drift and provide no proof of authorship.

## Handling credentials

Only opt into `--chat` with an HTTPS endpoint you trust. It receives your
authorization header, synthetic task and public tool history. Keep
`AGENTLAB_KEY` in a private environment or secret store. Do not put it
in a URL, command argument, issue, screenshot or repository. Inspect generated
files before sharing them. Use a provider-side spending limit. A local
reservation cannot guarantee the amount an external provider charges.

## Reporting a problem

Use the repository's **Security** tab and **Report a vulnerability** if
available. If private reporting is unavailable, open a public issue asking
the maintainer for a private contact route. Leave sensitive details out of
that issue. In the private report, include the commit, platform, impact and
synthetic reproduction steps. Revoke any exposed credentials promptly.

This project is pre-release. Please reproduce on the latest main branch when
possible. No long-term maintenance branch has been designated.
