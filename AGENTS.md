# Development instructions

Read README, ARCHITECTURE, ROADMAP and CHANGELOG first. Keep changes small and testable. Inspect current main before edits. Never add secrets, customer data or proprietary vendor code. Never edit a user's existing n8n installation. Preserve persistent data and migration compatibility. Keep drafts separate from published snapshots. Enforce auth, CSRF and server-side validation at all mutation boundaries. Never expose credentials to client code. Preserve the direct private-network allowlist and never trust forwarded client IP headers. No public exposure by default; do not weaken network restrictions. Use parameterized SQL and safe DOM rendering. Document schema changes, operational impact and test evidence. Run python3 -m unittest discover -s tests -v before release; verify Docker where available. Record unexecuted tests honestly. Use fast-forward Git updates and no destructive volume operations.

## Development machine cleanup

Use disposable, project-specific temporary checkouts, virtual environments, browser installations and download caches on personal development devices. Set pip, npm and Playwright caches inside the disposable workspace where possible. Before ending a development session, verify tests are stopped and all useful changes are safely pushed, then remove only the project-owned test downloads, caches, fixtures and scratch files. Never remove shared caches or unrelated user files; document any retained files or blockers. Treat existing Neptune installations and source folders as read-only references; never copy proprietary implementation code, credentials or customer data into NGEP.


## Session continuity

Read PROGRESS.md alongside ROADMAP.md before any new work. Verify the recorded remote commit and pull requests. Do not repeat completed milestones, or claim a branch is deployed or merged without evidence. At each meaningful handoff update PROGRESS.md with verified commit/PR/CI IDs, tests, current limitations, exact next action and cleanup status. Put the checkpoint in GitHub and update the Joe MCP task record when available. Use a fresh disposable checkout for each session; never rely on a retained test directory.
