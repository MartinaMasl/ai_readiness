# AI readiness assessment: chatbot and questionnaire

The practical part of a diploma thesis. The thesis defines a methodology for
assessing an organization's AI readiness and applies it in two formats, a
chatbot and a questionnaire. In the study, every respondent completes both
assessments, sees a report after each, then compares the two reports and
answers a short comparison questionnaire.

## The methodology

- Four **dimensions** (Data, People, Strategy, Technology), each with three
  **subdimensions**. The methodology is defined in the rubric,
  [`worker/src/rubric.json`](worker/src/rubric.json): definitions, criteria,
  level descriptions from 0 (No capability) to 5 (Optimized) and the rules.
- Every subdimension gets a level from 0 to 5.
- **Dimension score** = mean of its subdimension levels.
  **Overall score** = mean of the dimension scores.
  **Maturity level** = the score rounded down.
- Both formats use the same rubric, the same scoring code and the same report.

## How it works

```
Browser (HTML pages)  ──►  Cloudflare Worker (Python, FastAPI)  ──►  Cloudflare D1 database
                                       │
                                       ▼
                             OpenAI API (gpt-6.1-sol)
```

| Part | Technology |
|---|---|
| Pages | HTML, CSS and JavaScript; Chart.js for the radar chart. The pages only display data. |
| Back end | Python and FastAPI on Cloudflare Workers. All endpoints are under `/api`. |
| Database | Cloudflare D1 (SQLite), five tables. |
| Language model | OpenAI `gpt-6.1-sol`, temperature 1, called by a plain HTTP request. |

**The study.** Each respondent has a personal link (`/?r=<token>`). After
giving consent, they complete the two assessments in the order assigned to
them (chatbot first or questionnaire first), view each report, and finally
compare both reports and fill in the comparison questionnaire.

**The questionnaire** has one multiple-choice question per subdimension. The
chosen option is the level; "I don't know" gives 0.

**The chatbot** goes through the 12 subdimensions one by one. The code
controls the conversation; the model has only two tasks:

| Task | Done by |
|---|---|
| Order of the topics, when to ask a follow-up or move on, limits on follow-ups | Code ([`flow.py`](worker/src/flow.py)) |
| The first question | Fixed text from the rubric |
| **Check**: classify the answer, find evidence for each criterion, write the next question | Model ([`prompts/check.md`](worker/src/prompts/check.md)) |
| **Score**: choose the level 0–5 with evidence and reasoning | Model ([`prompts/score.md`](worker/src/prompts/score.md)) |
| Validate the model's output | Code ([`llm.py`](worker/src/llm.py)) |
| Scores, maturity levels and the report | Code ([`scoring.py`](worker/src/scoring.py), [`report.py`](worker/src/report.py)) |

After each answer the code decides what happens next: a follow-up question
(at most one per subdimension and two per dimension), an explanation when the
respondent asks what something means (at most three), steering back when the
answer is off topic (at most two), or the next topic. When a dimension ends,
its three subdimensions are scored in the background while the conversation
continues. Every check and score is saved in a log with the evidence, so each
level can be traced back to the respondent's words.

## Data

| Table | One row per |
|---|---|
| `respondents` | respondent: pseudonymous code (e.g. R01), role (technical or business), link token, order of the formats, consent |
| `conversations` | assessment (chatbot or questionnaire): its state, including the transcript or the answers |
| `logs` | chatbot conversation: model, settings, rubric and prompt versions |
| `subdimension_results` | scored subdimension: the level and the log entry |
| `comparison_responses` | answer in the comparison questionnaire |

The tables are created by the SQL files in
[`worker/migrations/`](worker/migrations/).

## Repository structure

```
worker/                  the application
  src/                   back end, rubric, questionnaires and prompts
  public/                pages: start, chatbot, questionnaire, report, comparison, feedback
  migrations/            database tables
  scripts/               admin scripts: creating respondents, viewing logs, exporting data
  tests/                 automated tests (pytest)
  prompt_drafts/         revised check prompt, not used in the study
  wrangler.jsonc         Cloudflare configuration and settings
thesis/                  statistical analysis of the study
  objective/             metrics from the application data (agreement, time, conversation, order)
  subjective/            metrics from the comparison questionnaire
  run_query.py           runs an SQL query on the database and saves the result as CSV
design/                  design drafts of the pages
```

In `thesis/`, every metric has its own folder with the SQL query that
selects the data (`.sql`), the exported data (`.csv`) and, for the tested
metrics, the Python script with the statistical test.

## Running

Requirements: [uv](https://docs.astral.sh/uv/), Node.js, an OpenAI API key
and a Cloudflare account.

```bash
cd worker
uv run pytest                                                  # tests
uv run pywrangler d1 migrations apply ai-readiness --local     # local database
uv run pywrangler dev                                          # http://localhost:8787
```

The file `worker/.dev.vars` (not in the repository) must contain
`OPENAI_API_KEY`.

```bash
uv run python scripts/add_respondent.py R01 technical    # create a respondent and their link
uv run python scripts/show_log.py <id>                   # show the log of a conversation
uv run pywrangler deploy                                 # deploy to Cloudflare
```

Analysis (from the repository root):

```bash
python3 thesis/run_query.py --all                        # export all data from the database
python thesis/objective/1_agreement/score.py             # Table 4.4 (needs pandas and scipy)
python thesis/objective/2_time/time.py                   # Table 4.5
```

## Limitations

- **Temperature 1.** The model does not accept temperature 0, so the same
  answers can lead to different questions or occasionally a different level.
- **No fixed model version.** OpenAI offers no dated version of the model.
- **Wording differs between respondents.** Apart from the first question, the
  chatbot's questions are written by the model; the log records what was
  asked.

## Data and privacy

- Respondents are identified only by pseudonymous codes; names are never
  stored.
- The answers are stored only in the database, not in this repository. The
  respondents' free-text answers from the comparison questionnaire are
  excluded from the repository.
- To check and score the answers, the chatbot transcripts are sent to the
  OpenAI API.
- The API key is stored as a Cloudflare secret, never in the repository.
