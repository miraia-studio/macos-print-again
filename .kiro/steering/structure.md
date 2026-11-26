# Repository structure

```
resurrect/
├── .kiro/
│   ├── steering/        guidance for Kiro (these files)
│   ├── specs/           one folder per feature: requirements.md, design.md, tasks.md
│   └── hooks/           hooks created through the Kiro Agent Hooks panel
├── power/               the Kiro Power (Agent Plugins format); detailed layout in the volunteer-power design
│   ├── plugin.json      manifest
│   ├── mcp.json         starts the MCP server over stdio
│   └── skills/          SKILL.md files: steps, general rules, driver source list
├── agents/              optional custom agent with ask rules; outside the Power, copied by the volunteer
├── resurrect/           shared Python code
│   └── system.py        the only module that runs external commands
├── fakeprinter/         capture tool, redaction, profiles, and the TCP listener used by tests
│   └── profiles/        profiles captured from real printers or ippeveprinter, redacted
├── tests/               unittest tests, no hardware needed
│   └── profiles/        synthetic profiles; the file name and content say "synthetic"
├── README.md            the only prose document
└── LICENSE
```

## Rules

- One README. Do not create status, summary, report, conclusion, or history files.
- Specs live only in `.kiro/specs/<feature>/`. Do not create a top-level `specs/` folder.
- New behaviour comes with a test in `tests/`.
- `power/` holds only general knowledge. The Brother profile, the lessons file and the fake printer never go into it.
- Code the Power reuses has one source of truth outside `power/`. A copy in `power/` is checked by a test that fails when it differs.
- Synthetic profiles live only under `tests/`, never under `fakeprinter/profiles/`.
- A new printer is a new solution file, not new code in the Power. If the solution file format cannot express something, change the format in a spec first.
