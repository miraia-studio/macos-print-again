# Repository structure

```
resurrect/
├── .kiro/
│   ├── steering/        guidance for Kiro (these files and the lessons files)
│   ├── specs/           one folder per feature: requirements.md, design.md, tasks.md
│   └── hooks/           hooks written by the agent; the human checks them in the Agent Hooks panel
├── resurrect/           shared Python code
│   ├── system.py        the only module that runs external commands
│   ├── builder/         the installer builder (python3 -m resurrect.builder), also signs and notarizes
│   ├── iphone/          builds and packages the iPhone sharing app (python3 -m resurrect.iphone)
│   └── site/            the website generator (python3 -m resurrect.site)
│       └── screenshots/ PNG screenshots from the real check, written into the site under the same names
├── recipes/
│   └── <id>/            one folder per driver, e.g. brlaser, splix
│       ├── recipe.json  source, pinned commit, licence, build, settings files, exclusions
│       ├── ppd/         hand-written settings files for this driver
│       └── reports.json prints on paper and vendor notes, only from the maintainer's own words
├── iphone/              Swift source of the iPhone sharing app
│   ├── Sources/         Logic.swift (pure, tested), the rest (libcups, Bonjour, SwiftUI window)
│   ├── Tests/           the Swift test program for Logic.swift
│   └── reports.json     prints from an iPhone, only from the maintainer's own words
├── power/               the Kiro power (Agent Plugins format), general knowledge only
│   ├── plugin.json      manifest
│   └── skills/<name>/   SKILL.md and scripts/ with the copy of the builder
├── fakeprinter/         finished test tooling: capture tool, redaction, profiles, PJL listener
│   └── profiles/        profiles captured from real printers or ippeveprinter, redacted
├── tests/               unittest tests, no hardware, network or sudo needed
│   └── profiles/        synthetic profiles; the file name and content say "synthetic"
├── build/               output: packages, source archives, data.json, site; git-ignored
├── README.md            the only prose document
└── LICENSE              added when the human chooses the licence
```

## Rules

- One README. Do not create status, summary, report, conclusion, or history files.
- Specs live only in `.kiro/specs/<feature>/`. Do not create a top-level `specs/` folder.
- Keep spec documents as short as they can be while every requirement stays testable. Point to steering and lessons files instead of repeating them.
- New behaviour comes with a test in `tests/`.
- `fakeprinter/` and `.kiro/specs/fake-printer/` do not change.
- `.kiro/specs/volunteer-power/` is superseded and kept for history. Do not build from it.
- Nothing generated is committed: packages, archives, `data.json` and the site live in `build/` and are published from there.
- One exception: the `gh-pages` branch holds the generated site. Committing to it counts as publishing, so it happens only in the publishing procedure of the website spec, after the human says yes. The branch is never merged into `main`.
- `power/` holds only general knowledge and the builder copy. No recipes, no profiles, no lessons files, no fake printer.
- Synthetic test inputs (profiles, settings files, a tiny driver) live only under `tests/`.
- A new printer driver is a new recipe folder, not new code.
