# Diagram Exports

This folder contains rendered PNG exports and the Mermaid source for every diagram in [`../DESIGN_DIAGRAMS.md`](../DESIGN_DIAGRAMS.md).

- `src/` — one `.mmd` file per diagram, ready for the Mermaid Live Editor or Mermaid CLI.
- `png/` — high-resolution white-background PNG exports (up to 4800 px), suitable for a report or slide deck.

The Markdown document is the canonical version; if a diagram changes, update `DESIGN_DIAGRAMS.md` first and re-export.

## Index

| # | Diagram | Section | PNG | Mermaid source |
|---|---|---|---|---|
| 01 | System context | 2.1 | [PNG](png/01-system-context.png) | [MMD](src/01-system-context.mmd) |
| 02 | Container and deployment | 2.2 | [PNG](png/02-deployment.png) | [MMD](src/02-deployment.mmd) |
| 03 | Layered backend architecture | 2.3 | [PNG](png/03-layered-architecture.png) | [MMD](src/03-layered-architecture.mmd) |
| 04 | Frontend component architecture | 2.4 | [PNG](png/04-frontend-architecture.png) | [MMD](src/04-frontend-architecture.mmd) |
| 05 | Backend package dependencies | 2.5 | [PNG](png/05-package-dependencies.png) | [MMD](src/05-package-dependencies.mmd) |
| 06 | Runtime concurrency model | 2.6 | [PNG](png/06-runtime-concurrency.png) | [MMD](src/06-runtime-concurrency.mmd) |
| 07 | Use-case diagram | 3.1 | [PNG](png/07-use-case.png) | [MMD](src/07-use-case.mmd) |
| 08 | Class diagram — domain, service and persistence | 3.2 | [PNG](png/08-class-domain-service.png) | [MMD](src/08-class-domain-service.mmd) |
| 09 | Class diagram — agents and providers | 3.3 | [PNG](png/09-class-agents-providers.png) | [MMD](src/09-class-agents-providers.mmd) |
| 10 | Sequence — registration and login | 3.4 | [PNG](png/10-sequence-auth.png) | [MMD](src/10-sequence-auth.mmd) |
| 11 | Sequence — create, confirm and execute a run | 3.5 | [PNG](png/11-sequence-create-confirm-run.png) | [MMD](src/11-sequence-create-confirm-run.mmd) |
| 12 | Sequence — verification, assessment and report | 3.6 | [PNG](png/12-sequence-verification-assessment-report.png) | [MMD](src/12-sequence-verification-assessment-report.mmd) |
| 13 | Sequence — polling, event replay, retry and export | 3.7 | [PNG](png/13-sequence-polling-retry-export.png) | [MMD](src/13-sequence-polling-retry-export.mmd) |
| 14 | Activity — end-to-end research pipeline | 3.8 | [PNG](png/14-activity-pipeline.png) | [MMD](src/14-activity-pipeline.mmd) |
| 15 | State machine — run lifecycle | 3.9 | [PNG](png/15-state-run.png) | [MMD](src/15-state-run.mmd) |
| 16 | State machine — stage lifecycle | 3.10 | [PNG](png/16-state-stage.png) | [MMD](src/16-state-stage.mmd) |
| 17 | DFD Level 0 — context | 4.1 | [PNG](png/17-dfd-level-0.png) | [MMD](src/17-dfd-level-0.mmd) |
| 18 | DFD Level 1 — system decomposition | 4.2 | [PNG](png/18-dfd-level-1.png) | [MMD](src/18-dfd-level-1.mmd) |
| 19 | DFD Level 2 — research collection | 4.3 | [PNG](png/19-dfd-level-2-research.png) | [MMD](src/19-dfd-level-2-research.mmd) |
| 20 | DFD Level 2 — claim extraction and verification | 4.4 | [PNG](png/20-dfd-level-2-claims.png) | [MMD](src/20-dfd-level-2-claims.mmd) |
| 21 | DFD Level 2 — assessment and report generation | 4.5 | [PNG](png/21-dfd-level-2-assessment-report.png) | [MMD](src/21-dfd-level-2-assessment-report.mmd) |
| 22 | ERD — core run and control | 5.1 | [PNG](png/22-erd-core.png) | [MMD](src/22-erd-core.mmd) |
| 23 | ERD — evidence, assessment and report | 5.2 | [PNG](png/23-erd-evidence-report.png) | [MMD](src/23-erd-evidence-report.mmd) |
| 24 | ERD — physical persistence | 5.3 | [PNG](png/24-erd-physical.png) | [MMD](src/24-erd-physical.mmd) |
| 25 | Authentication flow | 7.1 | [PNG](png/25-auth-flow.png) | [MMD](src/25-auth-flow.mmd) |
| 26 | Failure isolation and budgets | 7.2 | [PNG](png/26-failure-isolation.png) | [MMD](src/26-failure-isolation.mmd) |
| 27 | Evidence grading | 7.3 | [PNG](png/27-evidence-grading.png) | [MMD](src/27-evidence-grading.mmd) |
| 28 | Consolidated full system architecture | 2.7 | [PNG](png/28-full-system-architecture.png) | [MMD](src/28-full-system-architecture.mmd) |
| 29 | End-to-end sequence overview | 3.11 | [PNG](png/29-end-to-end-sequence.png) | [MMD](src/29-end-to-end-sequence.mmd) |
| 30 | Control flow — compact full system | 3.12 | [PNG](png/30-control-flow-overview.png) | [MMD](src/30-control-flow-overview.mmd) |
| 31 | Class diagram — simple overview | 3.13 | [PNG](png/31-simple-class-diagram.png) | [MMD](src/31-simple-class-diagram.mmd) |
| 32 | Activity diagram — compact full system | 3.14 | [PNG](png/32-simple-activity-diagram.png) | [MMD](src/32-simple-activity-diagram.mmd) |

## Re-exporting

Install Mermaid CLI:

```bash
npm install -g @mermaid-js/mermaid-cli
```

Render one diagram:

```bash
mmdc -i diagrams/src/03-layered-architecture.mmd \
     -o diagrams/png/03-layered-architecture.png \
     -b white --size 2400 -s 2
```

Render every diagram from the repository root:

```bash
for f in diagrams/src/*.mmd; do
  mmdc -i "$f" -o "diagrams/png/$(basename "${f%.mmd}").png" -b white --size 2400 -s 2
done
```

All 32 diagrams in this folder were validated and rendered with Mermaid CLI 12.2.0.
