# docs/ — ocr-render-verify Project Knowledge Base

**Created:** June 2026
**Scope:** Meta-document. Explains what docs/ is, who it is written for, what each file
contains, when files must be updated, and how changes are managed without losing information.

> **Note on the public repository (December 2026).** This knowledge base was written for the
> private working tree and is published as it stood when the project halted, with the
> library renamed and third-party names removed. Three things it refers to are not in the
> public repository: `research/` (session notes and an early paper draft), `dev/source/`
> (working documents, among them two vendor pages) and the result files in `dev/results/`.
> Numbers quoted for `source-2.png` or `sample-4.png` were measured on those private pages
> and cannot be reproduced here. The repository README says what can be.

---

## What this folder is

`docs/` is the permanent knowledge base for the ocr-render-verify project. It is distinct from every
other documentation artifact in this project:

- It is not a README. The project README (`ocr-render-verify/README.md`) is a front door for
  humans — one page that points to things. This knowledge base is a complete reference.

- It is not a session transfer document. The `CLAUDE_CONTEXT_*.md` files in
  `research/reports/` are ephemeral records of individual work sessions. They capture
  what happened in a session and expire when the next session begins. This knowledge base
  captures what is permanently true about the project and is maintained across all sessions.

- It is not the source code. The code implements the library. This knowledge base explains
  why the library is the way it is — the decisions, constraints, and reasoning that are
  invisible in the code itself.

- It is not the academic paper. The paper in `research/paper/` argues for the contribution
  in the format required by the target venue (IJDAR). This knowledge base describes the
  project completely, including things that will not appear in the paper.

---

## Who this is written for

The primary reader of every file in `docs/` is an AI assistant — a language model that has
no prior knowledge of this project and no access to the code, the session history, or any
other context beyond what is written here.

Every document in `docs/` must be self-contained. It must not say "as discussed previously"
or "as mentioned in the architecture document" or "as we decided in session 7." A document
that requires another document to be readable has failed its purpose.

Every document must also be specific. Vague statements like "GPA sometimes fails on short
words" are not useful. Specific statements like "GPA returns None for any word where no
cp threshold in the range [0.05, 0.40] produces exactly N ink runs, where N is the
number of characters" are useful.

Human readers are welcome. These documents are not hostile to humans. But the writing
standard is set by the AI reader, which means higher specificity, more explicit definitions,
and no assumed context — all of which also make these documents clearer for humans.

---

## File index

| File | Question it answers | Update frequency |
|---|---|---|
| `README.md` (this file) | What is docs/ and how does it work? | Rarely — only when the documentation system itself changes |
| `project.md` | What is ocr-render-verify? Why does it exist? What is its central claim? | Rarely — the project identity is stable |
| `glossary.md` | What does this term mean in this project? | Grows when new terms are introduced; entries are never deleted |
| `architecture.md` | Where does everything live? What does each module do? What can import what? | Updated when the code structure changes |
| `decisions.md` | What was decided, when, and why? What must not be changed casually? | Grows when decisions are made; entries are never deleted, only annotated |
| `limitations.md` | What can the library not do? What is approximate? What is deferred? | Grows when limitations are identified; resolved items move to a Resolved section |
| `status.md` | What is the current state of every component? | Updated at the close of every work session |
| `testing_plan.md` | What specific criteria must each testing stage meet to count as complete? | Rarely — only when the plan itself is revised. Does not track live status; see `status.md` for that |
| `corpus.md` | What is the ground-truth corpus? How are documents produced, delivered, categorized, and processed? | Grows as tiers are populated and DPI/perturbation decisions are made; replace-in-place |
| `algorithms.md` | How does each algorithm work? When does it win? What is it blind to? | Written after Stage 8 of the testing plan; updated when algorithms change |

---

## When to update each file

**After any work session:** `status.md` must be updated before the session is considered
closed. It is the minimum maintenance requirement.

**After a structural change to the code:** `architecture.md` must be updated to reflect the
new structure. An architecture document that does not match the code is worse than no
architecture document, because it actively misleads.

**After a decision is made:** Add an entry to `decisions.md`. Date it. Write the reasoning
fully. Do not wait — decisions made without documentation are decisions that will be
re-litigated or violated later.

**After a new limitation is identified:** Add an entry to `limitations.md`. If a limitation
is resolved, move it to the Resolved section with the date and what changed. Do not delete it.

**After a new term enters the project vocabulary:** Add it to `glossary.md`. If an existing
definition changes, update it and note the change in parentheses with the date.

**After Stage 8 of the testing plan:** Write `algorithms.md`. It cannot be written
accurately before the algorithm review is complete because the failure cases must be
empirically confirmed, not speculative.

---

## How to update without losing information

Different files have different update disciplines:

**Replace-in-place** (`architecture.md`, `status.md`, `glossary.md`): These files should
always reflect current truth. The old version is not preserved inside the file — git commit
history handles that. When updating, overwrite with current state and commit with a clear
message.

**Accumulate-never-delete** (`decisions.md`, `limitations.md`): These files grow over time.
Entries are never deleted. When a decision is reversed, the original entry is annotated with
`SUPERSEDED [date]: [reason]` and a new entry is added. When a limitation is resolved, it
moves to a `## Resolved` section at the bottom of `limitations.md` with the date it was
resolved. The history is preserved in the file itself, not only in git.

**Grows-never-shrinks** (`glossary.md`, `project.md`): These files add new content but
existing accurate content is not removed. If a term's definition changes, the old definition
is replaced and the change noted inline.

---

## Relationship to other documentation in this project

The architecture report in `research/reports/` was written in June 2026 as a developer reference.
It is now a historical artifact — preserved as a record of when it was written but no longer
maintained. `docs/architecture.md` is the authoritative replacement.

`research/reports/CLAUDE_CONTEXT_*.md` files are session transfer documents. They are
ephemeral. They capture in-progress state at the end of a session for continuity purposes.
They are not documentation. Information from them that rises to the level of permanent truth
should be extracted into `docs/`.

`ocr-render-verify/README.md` is a human-facing front door. It is not a knowledge base.

---

## What makes a good docs/ entry

A good entry in any `docs/` file can be read alone, by an AI with no other context, and
produce a correct, specific, useful answer to a question about this project.

A bad entry is vague, assumes context, uses unexplained acronyms, or says things like
"see the code" or "as discussed."

The test: after reading only this entry, could an AI correctly answer the question this
entry is supposed to answer?
