# Architecture of the solution

<!-- Draft for the thesis chapter on the technical implementation.
     Every fact was checked against the code on 2026-11-14 (rubric 0.15,
     check prompt 0.12-draft, score prompt 0.6-draft, questionnaire 0.12).
     Section numbers (X.1 …) are placeholders for the chapter number. -->

## X.1 Design goals

The practical part of the thesis implements the AI readiness methodology from
Chapter 2 in two formats, a conversational assessment (chatbot) and a
questionnaire, and runs them as one study in which every respondent completes
both. The architecture was shaped by five goals:

1. **Traceability.** Every score must be explainable from the respondent's
   own words and the rubric. This requires that the course of the conversation
   is decided by deterministic code, and that the evidence behind each score is
   recorded.
2. **One methodology for both formats.** Both assessments must use the same
   dimensions, subdimensions, scoring formulas and report, so that differences
   between their results can be attributed to the format and not to the
   implementation.
3. **Comparability of the data.** The rubric, prompts, questionnaire and model
   remain unchanged for the whole data collection, and their versions are
   stored with every assessment.
4. **Short waiting times for the respondent**, since a conversation of twelve
   topics already takes 20–25 minutes.
5. **Low operating cost and pseudonymity.** The application runs on a free
   hosting plan, and no names are stored with the answers.

## X.2 Components

The solution is a web application with four components (Figure X.1).

```
 Respondent's browser                 Cloudflare Worker                     Cloudflare D1
 (static HTML + JavaScript)           (Python, FastAPI, under /api)         (SQLite database)
 ---------------------------          -----------------------------         -----------------
 home page (consent, overview)  ───►  study rules           (study.py)      respondents
 chatbot page                   ───►  conversation flow     (flow.py)  ◄──► conversations
 questionnaire page             ───►  questionnaire         (questionnaire.py) logs
 report page                    ───►  scoring and report    (scoring.py,    subdimension_results
 compare page                          report.py)                            comparison_responses
 comparison questionnaire       ───►  comparison            (comparison.py)
                                       model calls          (llm.py)
                                             │  HTTPS, structured output
                                             ▼
                                      OpenAI API (GPT-6.1 Sol)
```

*Figure X.1: Components of the solution and their communication.*

| Component | Technology | Responsibility |
|---|---|---|
| User interface | Static HTML, CSS and JavaScript; Chart.js for the radar chart | Displays pages and sends the respondent's input; performs no calculation |
| Application logic | Python with the FastAPI framework, running as a Cloudflare Worker | Study rules, conversation flow, questionnaire, scoring, report, all API endpoints |
| Database | Cloudflare D1 (SQLite) | Respondents, assessment state, logs, scores, comparison answers |
| Language model | OpenAI GPT-6.1 Sol, called over HTTPS | Two narrowly defined tasks in the chatbot: checking an answer and scoring a subdimension |
| Methodology content | JSON and Markdown files bundled with the application | The rubric (`rubric.json`), the questionnaire (`questionnaire.json`), the comparison questionnaire (`comparison.json`) and the two prompt templates |

Cloudflare Workers is a serverless platform: the application runs only when a
request arrives and keeps nothing in memory between requests. The static pages
are served directly by Cloudflare; every request whose path begins with `/api`
is passed to the Python application, which exposes fifteen endpoints in a
single module (`main.py`).

The methodology is held in data files rather than in code. The rubric contains
the four dimensions with their three subdimensions each, the definitions,
criteria, level descriptions 0–5, the report texts and all rules of the
assessment (for example the limits on follow-up questions). When the
application starts, the rubric, questionnaire and comparison questionnaire are
validated: every level table must contain exactly the levels 0–5, unknown keys
are refused, and the questionnaire must contain exactly one question for every
subdimension of the rubric, with options scored 0–5 plus one "I don't know".
An error in these files therefore stops the application before any respondent
can be affected.

## X.3 The study flow

Each respondent receives a personal link containing a long random token
(`/?r=<token>`). The token identifies the respondent without a login; an
unknown token is refused. In the database a respondent is represented only by
a pseudonymous code (e.g. R01), a role (technical or business) and the order
of the two assessments.

```
consent ─► assessment 1 ─► report 1 ─► assessment 2 ─► report 2 ─► compare both reports ─► comparison questionnaire
```

*Figure X.2: The steps of the study for one respondent.*

The order of the assessments (chatbot first or questionnaire first) is
assigned when the link is created and alternates within each role, so that
both orders occur equally often among technical and among business
respondents and order effects can be balanced. The rules of the study are
implemented as plain functions (`study.py`) and enforced by the server, not
only by the pages: nothing is available before consent, the second assessment
only after the first is finished, and the comparison only after both. A
respondent can interrupt an assessment and continue later; each respondent has
at most one counting assessment per format, which is guaranteed by a unique
index in the database, and a finished assessment cannot be changed.

## X.4 Division of work between code and language model

The central architectural principle is that **code controls the assessment and
the language model performs only two narrow tasks**. The model never decides
which topic comes next, whether another question is asked, or how scores are
combined.

| Task | Performed by |
|---|---|
| Order of topics, when to move to the next topic, limits on follow-up questions | Code (`flow.py`), using the limits from the rubric |
| The first question of the conversation | Fixed text from the rubric |
| Classifying the respondent's message and finding evidence for each criterion | Model: **check** |
| Writing the next chatbot message (follow-up, clarification, redirect or the question opening the next topic) | Model: **check** |
| Verifying that the model's output is complete and consistent with the rules | Code (`llm.py`) |
| Choosing a level 0–5 for a subdimension, with evidence and reasoning | Model: **score** |
| Dimension and overall scores, maturity levels, report | Code (`scoring.py`, `report.py`) |

This division keeps the assessment traceable: every decision about the flow
can be explained from the code and the rubric, and every score from the
evidence the model recorded. It was also the reason for not using an agent
framework such as LangGraph. Because the platform keeps no state between
requests, the conversation state has to be loaded from and saved to the
database by the application anyway, and a plain Python implementation of the
flow is easier to test and to describe.

## X.5 The chatbot

### X.5.1 One step per request

Since the Worker keeps nothing in memory, the conversation is implemented as a
sequence of independent steps. Each answer of the respondent is one request
that loads the conversation state from the database, performs one step, saves
the state and returns the next chatbot message. Waiting for the respondent is
simply the end of a request.

### X.5.2 Processing an answer

For each answer, the application performs the following steps:

1. **Check (model).** The model classifies the message as an answer, a partly
   relevant answer, a question about the question, "I don't know" or off
   topic. For each criterion of the current subdimension it reports whether
   there is evidence (with an exact quote), whether the criterion does not
   apply, whether the respondent does not know, or whether information is
   missing. It also states whether a follow-up question is needed and writes
   both the possible reply and the question that would open the next topic.
2. **Decide (code).** The code chooses the next action from the message type
   and the limits in the rubric:

   | Message type | Action |
   |---|---|
   | Question about the question | Explain and ask again, at most 3 times per subdimension |
   | Off topic | Steer back to the question, at most 2 times per subdimension |
   | Answer, partly relevant, "I don't know" | Ask a follow-up only if the check requires one, at most 1 per subdimension and 2 per dimension; otherwise move on |

   A follow-up is considered necessary only if a criterion has no evidence and
   that information could change the level. Criteria that do not apply or that
   the respondent does not know about are not asked about again.
3. **Respond.** The chatbot shows either the model's reply or, when the code
   moves on, the opening question of the next topic. Because this question was
   already written in the same check call, moving on requires no additional
   model call.
4. **Score (model, in the background).** When the last subdimension of a
   dimension is finished, its three subdimensions are scored (Section X.5.4).

The question that opens each topic is written by the model on the basis of the
rubric's core question, so that it can build on what the respondent has
already said. Only the very first question is fixed. The short transition
phrase that introduces a new topic is chosen by the code, which rotates
through a list in the rubric; a model writing each transition independently
could not see which phrases it had already used and repeated the same one.

### X.5.3 The model calls

The two prompts are templates that contain only instructions and placeholders.
For every call, the code fills them with the texts of the current subdimension
from the rubric (definition, criteria, level descriptions, relevant rules and,
for the check, example questions), the transcript of the current subdimension,
and the other subdimensions of the same dimension as context, because
respondents often refer back to earlier answers. The methodology texts
therefore exist in one place only, and the same two prompts serve all
dimensions.

The expected output of each call is defined as a data model (Pydantic) and
sent to the API as a JSON schema with strict structured output, so the model
has to answer in exactly this structure. The reply is then validated against
the same data model and checked further by code for conditions a schema cannot
express, for example that the criteria are exactly those of the rubric, that a
follow-up targets only criteria without evidence, that "not applicable" is
used only where the rubric allows it, and that every piece of evidence comes
with a quote. A reply that fails these checks is rejected rather than used. In
the scoring call, the model writes the evidence for each criterion before the
level, so that the level follows from the evidence it has recorded.

The model is called with a plain HTTPS request using the platform's built-in
`fetch` function, without the OpenAI or LangChain libraries. On Cloudflare
Workers these libraries can only be loaded inside a request, and loading them
alone exceeded the free plan's limit of 10 ms of CPU time per request;
waiting for the model's reply does not count towards this limit. The model is
used with temperature 1, the only value GPT-6.1 Sol accepts.

### X.5.4 Background scoring

The respondent does not need a score to continue. When a dimension ends, the
request saves the state and returns the next question immediately, and the
three subdimensions of the dimension are then scored in parallel after the
response has been sent (the platform's `wait_until` mechanism), each with the
other two as context. Scoring a dimension as a whole when it ends gives every
subdimension the same context. As a result, each answer takes about 4–8
seconds, the duration of one check call, also at the end of a topic.

## X.6 The questionnaire

The questionnaire contains one multiple-choice question per subdimension,
twelve in total, shown one per screen. Each option carries a value from 0 to 5
that is the subdimension score; "I don't know" scores 0 and is flagged as
insufficient evidence, so it remains distinguishable from option 0. No
language model is involved. Every answer is saved immediately, so the
respondent can continue later, and answers can be changed until the
questionnaire is finished. The option values are never sent to the browser.

When the questionnaire is finished, its twelve scores are stored in exactly
the same form as the chatbot's. From this point on both formats pass through
the same scoring and report code.

## X.7 Scoring and the report

The scores are combined as defined in Chapter 2: a dimension score is the mean
of its subdimension scores, the overall score is the mean of the dimension
scores, and a maturity level is the score rounded down. The calculation uses
exact fractions rather than floating-point numbers, because a mean such as
2.9999… would otherwise be rounded down to the wrong level; values are rounded
to two decimals only for display.

The report shows the overall score with its level and description, a radar
chart of the four dimension scores, and the score, level and description of
each dimension. Subdimension scores are not shown and are not sent to the
browser at all. The report of each assessment reads only its own scores. The
compare page shows both reports side by side by embedding the same report page
twice, so both are calculated and displayed identically.

## X.8 Data storage

The database has five tables:

| Table | One row per | Contents |
|---|---|---|
| `respondents` | invited person | pseudonymous code, role, link token, assessment order, time of consent and of submitting the comparison |
| `conversations` | assessment (chatbot or questionnaire) | format, respondent, current state as JSON (for the chatbot including the full transcript with a timestamp for every message), start and finish time, time the report was first opened, exclusion flag |
| `logs` | assessment | log header: model and its settings, rubric and prompt versions (chatbot) or questionnaire version and raw answers (questionnaire) |
| `subdimension_results` | scored subdimension | level, insufficient-evidence flag, and the log entry with the evidence and reasoning |
| `comparison_responses` | answer in the comparison questionnaire | the answer and the version of the comparison questionnaire it was given for |

Two design choices are important. First, **state and log are separated**: the
state contains only what the next step of the conversation needs, while the
log is the research record of why each score was given. The flow never reads
the log, so earlier reasoning cannot influence later scores. Second, **each
table has a single kind of writer**: scores are written into their own table by
the background scoring, while the conversation state is written by the answer
requests, so a background score and the next answer can never overwrite each
other.

Data is never deleted during the study. Test respondents are reset by marking
their rows as excluded, and only assessments that are finished, cover all
four dimensions and have all twelve results are included in the analysis. The
timestamps make it possible to calculate the active time of each assessment,
in which pauses longer than ten minutes are not counted.

## X.9 Reliability

| Situation | Behaviour |
|---|---|
| The model call fails or its output fails validation | The respondent is asked to try again; nothing is saved, and the answer is put back into the input box. A temporary unavailability of the API (HTTP 429 or 5xx) is retried once automatically. |
| A background score fails | It is retried once. If a score is still missing 60 seconds after its dimension ended, the report endpoint calculates it itself, so every finished conversation receives a report. |
| The report is requested while scores are still being calculated | The server answers that the report is being prepared, and the page asks again every three seconds. |

The application is covered by automated tests (pytest) for scoring including
the worked example from Chapter 2, the report, rubric and questionnaire
validation, prompt construction, the checks on model output, the conversation
flow, the study rules, time calculation and the database rules. The flow tests
use a simulated model with the same interface as the real one, so they run
without calling the API.

## X.10 Privacy and security

Answers are stored only in the Cloudflare D1 database. Respondents are
identified by pseudonymous codes; the list linking codes to names is kept by
the author outside the database. To check and score the chatbot answers, the
transcript of the current dimension is sent to the OpenAI API. The API key is
stored as a secret of the hosting platform and never in the source code. Only
holders of a personal link can start an assessment, which also prevents
uncontrolled use of the paid model. Consent is obtained on the home page
before the first assessment and stored with its time.

## X.11 Limitations of the implementation

- **Temperature 1 and no fixed model version.** GPT-6.1 Sol accepts only its
  default temperature and OpenAI offers no dated version, so repeated runs on
  the same answers can produce different follow-ups, wording and, for
  borderline evidence, different levels.
- **Varying wording.** Unlike the questionnaire, the chatbot's questions after
  the first are formulated by the model. The core questions are the same for
  everyone and the prompts limit the influence of the wording, but it is not
  identical across respondents; the log records what was actually asked.
- **Check and score are independent judgements** and can disagree, for example
  on whether a criterion has evidence; disagreements are visible in the log.
- **Follow-up budget.** With at most two follow-ups per dimension, the third
  subdimension of a dimension is often scored on a single answer.
