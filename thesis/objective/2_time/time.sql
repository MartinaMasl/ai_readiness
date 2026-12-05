-- Metric 2, time: active time of each assessment in minutes, one row per
-- respondent. Used by time.py (Table 4.5).
--
-- Active time = sum of the intervals between consecutive actions; an
-- interval longer than 10 minutes is a pause and counts as 0.
-- Actions:
-- - chatbot: every message from the first question (shown with the intro
--   when the conversation starts) up to the respondent's last answer;
-- - questionnaire: the first question shown, the first and the last time
--   each question was answered, and Finish.
-- pauses = number of intervals longer than 10 minutes (left out).
--
-- Complete respondents only (see ../1_agreement/subdimension_levels.sql).

WITH complete AS (
  SELECT r.code, r.role
  FROM respondents r
  WHERE r.code NOT LIKE 'T%'
    AND r.feedback_submitted_at IS NOT NULL
    AND (SELECT COUNT(*) FROM conversations c
         WHERE c.respondent_code = r.code AND c.excluded = 0 AND c.finished_at IS NOT NULL
           AND (SELECT COUNT(*) FROM subdimension_results s WHERE s.conversation_id = c.id) = 12) = 2
),
assessments AS (
  SELECT c.* FROM conversations c JOIN complete p ON p.code = c.respondent_code WHERE c.excluded = 0
),
actions AS (
  -- chatbot: messages up to the respondent's last answer
  SELECT a.respondent_code AS code, a.format, json_extract(m.value, '$.at') AS at
  FROM assessments a, json_each(a.state, '$.transcript') m
  WHERE a.format = 'chatbot'
    AND m.key <= (SELECT MAX(r.key) FROM json_each(a.state, '$.transcript') r
                  WHERE json_extract(r.value, '$.role') = 'respondent')
  UNION ALL
  -- questionnaire: first question shown and Finish
  SELECT respondent_code, format, json_extract(state, '$.first_question_shown_at') FROM assessments
  WHERE format = 'questionnaire'
  UNION ALL
  SELECT respondent_code, format, finished_at FROM assessments WHERE format = 'questionnaire'
  UNION ALL
  -- questionnaire: first and last answer time of every question
  SELECT a.respondent_code, a.format, json_extract(q.value, '$.first_answered_at')
  FROM assessments a, json_each(a.state, '$.answers') q WHERE a.format = 'questionnaire'
  UNION ALL
  SELECT a.respondent_code, a.format, json_extract(q.value, '$.answered_at')
  FROM assessments a, json_each(a.state, '$.answers') q WHERE a.format = 'questionnaire'
),
gaps AS (
  SELECT code, format,
         (julianday(at) - LAG(julianday(at)) OVER (PARTITION BY code, format ORDER BY julianday(at))) * 86400
           AS seconds
  FROM actions
),
active AS (
  SELECT code, format,
         SUM(CASE WHEN seconds <= 600 THEN seconds ELSE 0 END) / 60.0 AS minutes,
         SUM(CASE WHEN seconds > 600 THEN 1 ELSE 0 END) AS pauses
  FROM gaps
  GROUP BY code, format
)
SELECT p.code AS respondent,
       p.role,
       ROUND(ch.minutes, 4) AS chatbot,
       ROUND(qu.minutes, 4) AS questionnaire,
       ch.pauses AS chatbot_pauses,
       qu.pauses AS questionnaire_pauses
FROM complete p
JOIN active ch ON ch.code = p.code AND ch.format = 'chatbot'
JOIN active qu ON qu.code = p.code AND qu.format = 'questionnaire'
ORDER BY p.code;
