# AgentLab development

- Keep explanatory comments in code, especially around fault injection, transaction boundaries and verification.
- Keep the README short and focused on learning. Explain one problem, show how to try it and link to the relevant guides. Put full results, configuration and command details in docs/. Update affected guides and examples with behavior changes.
- Run `python3 -m unittest -v` and `python3 -m agentlab_refunds` before handoff.
- Keep examples synthetic and separate agent-visible replies from private evidence.
