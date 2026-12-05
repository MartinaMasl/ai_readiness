-- Subjective metric 2, direct comparison: one row per respondent with the
-- two choice questions of the comparison questionnaire.
--
-- preference            X1 "If your organization assessed its AI readiness
--                       again, which format would you prefer?"
-- more_accurate_report  X3 "Which report describes your organization's AI
--                       readiness more accurately?"
-- Answers are stored as option index; the labels below are the options of
-- comparison.json (version 0.4).
-- The free-text answers (X2, X4) are in free_texts.sql.
--
-- Complete respondents only (see ../../objective/1_agreement/subdimension_levels.sql).

WITH complete AS (
  SELECT r.code, r.role, r.format_order
  FROM respondents r
  WHERE r.code NOT LIKE 'T%'
    AND r.feedback_submitted_at IS NOT NULL
    AND (SELECT COUNT(*) FROM conversations c
         WHERE c.respondent_code = r.code AND c.excluded = 0 AND c.finished_at IS NOT NULL
           AND (SELECT COUNT(*) FROM subdimension_results s WHERE s.conversation_id = c.id) = 12) = 2
),
answers AS (
  SELECT respondent_code AS code, question_id, answer
  FROM comparison_responses
  WHERE excluded = 0
)
SELECT p.code AS respondent,
       p.role,
       p.format_order,
       CASE x1.answer
         WHEN '0' THEN 'conversation'
         WHEN '1' THEN 'questionnaire'
         WHEN '2' THEN 'no preference'
       END AS preference,
       CASE x3.answer
         WHEN '0' THEN 'conversation report'
         WHEN '1' THEN 'questionnaire report'
         WHEN '2' THEN 'both equally'
         WHEN '3' THEN 'neither'
       END AS more_accurate_report
FROM complete p
JOIN answers x1 ON x1.code = p.code AND x1.question_id = 'X1'
JOIN answers x3 ON x3.code = p.code AND x3.question_id = 'X3'
ORDER BY p.code;
