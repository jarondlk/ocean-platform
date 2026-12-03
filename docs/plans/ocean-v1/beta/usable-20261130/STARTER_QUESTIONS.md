# Starter questions — draft for review

Drafted 2026-11-30. **Not reviewed.** Question 8 has run on the live beta through the guided builder.

Research accepts a fixed set of exact questions, not free text
(`orchestration/research_controller_scope.py`, `_parse_question`). The guided
builder writes these questions; `tests/test_guided_question_contract.py` checks
each template against the server parser. With synthetic data and a scripted
tool call, each question type completed in the real controller. That does not
show that the live model picks the right tool or that live answers are right;
only question 8 has been checked live.

| # | Choice in the builder | Data | Reference result |
|---|---|---|---|
| 1 | Count all datasets | CTD collection | 1 dataset listed in the catalogue, Nov 30 |
| 2 | What is this dataset? | CTD | Dataset `beta:ctd:raw:e5f8ab6f…`, family CTD, not scientifically approved ([question 6](../b1-20261114/question06-answer-outcome.json)) |
| 3 | What does it cover? | CTD | To compute: casts per collection date; the total must be 162 casts ([preparation result](../snapshot-activation-20261103/preparation-result.json)) |
| 4 | What is this dataset? | Metagenome | Existing raw Kraken and MetaEuk genus matrices, `not_reviewed` (catalogue, Nov 30) |
| 5 | What does it cover? | Metagenome | To compute from the source |
| 6 | What is this dataset? | MUR SST | MUR v04.1, 0.05° grid, °C, not reviewed ([signed-in check](../answers-20261127/answers-signed-in-check.json)); already answered live from a typed question |
| 7 | What does it cover? | MUR SST | To compute from the source |
| 8 | How many temperature values? | MUR SST | 1,455 daily regional values ([saved beforehand](guided-question-plan.json)); the live answer matched ([result](guided-question-live.json)). The source file was not recounted |
| 9 | Lowest, highest and average of the stored values | MUR SST | To compute from the source; reviewer to confirm the plain average is not misleading |
| 10 | What is this dataset? | One eDNA dataset | Marked as inventory only; no species or community conclusion |

## Not supported yet

- **CTD and metagenome counts**, such as how many casts or depth observations
  there are (162 and 10,955 on record). `c10.count` needs a table name that the
  question format cannot carry. A tested parser change is on the local branch
  `codex/table-count-questions`. It changes the controller fingerprint, so new
  evidence is rejected until that version is reviewed and added to
  `SUPPORTED_CONTROLLER_FINGERPRINTS`. Saved evidence keeps its old fingerprint.
- **Free-text questions.** They need a separate design for turning text into a
  supported question that the user confirms before it is sent.
