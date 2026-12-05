The structure of the repository is as follows:

- worker/ – implementation of the web application (Cloudflare Workers, Python, FastAPI).
  - src/ – back end of the application: conversation flow of the chatbot, model calls, questionnaire, scoring, reports and database access; also the content files (rubric, questionnaire, comparison questionnaire) and the model prompts.
  - public/ – pages of the application (HTML, CSS, JavaScript): start page, chatbot, questionnaire, report, comparison of the reports and comparison questionnaire.
  - migrations/ – SQL scripts that create the database tables.
  - scripts/ – administration and analysis scripts: creating respondents, viewing conversation logs, exporting data and calculating the evaluation metrics.
  - tests/ – automated tests of the application.
  - prompt_drafts/ – revised version of the check prompt prepared after data collection; not used in the study.
  - wrangler.jsonc – deployment configuration (database, model and its settings).
  - pyproject.toml – list of libraries required to run the application.
- thesis/ – statistical analysis: Python scripts for the Wilcoxon tests of the scores and the active time, and the data exported from the database as CSV files.
- design/ – design drafts of the page layouts.
- CLAUDE.md – project specification and working rules used during development.
- README.md – documentation of the application and instructions for running it.
