# Repository structure

```
resurrect/
├── .kiro/
│   ├── steering/        guidance for Kiro (these files)
│   ├── specs/           one folder per feature: requirements.md, design.md, tasks.md
│   └── hooks/           hooks created through the Kiro Agent Hooks panel
├── resurrect/           the Python package
│   ├── cli.py           argument parsing and the four-step flow
│   ├── probe.py         device identity queries
│   ├── route.py         choose a path from the device ID
│   ├── install.py       run a recipe
│   ├── verify.py        test page and page-counter check
│   └── system.py        the only module that runs external commands
├── recipes/             one JSON file per driver family
├── fakeprinter/         TCP listener used by tests and the demo
├── tests/               unittest tests, no hardware needed
├── README.md            the only prose document
└── LICENSE
```

## Rules

- One README. Do not create status, summary, report, conclusion, or history files.
- Specs live only in `.kiro/specs/<feature>/`. Do not create a top-level `specs/` folder.
- New behaviour comes with a test in `tests/`.
- A new printer family means a new file in `recipes/`, not new Python code. If a recipe cannot express something, change the recipe format in a spec first.
