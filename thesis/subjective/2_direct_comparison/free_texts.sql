-- Subjective metric 2, direct comparison: the optional free-text answers,
-- one row per respondent (empty when the respondent wrote nothing).
--
-- preference   X1, for context (see choices.sql)
-- reason       X2 "Why do you prefer this format?"
-- improvement  X4 "What would you change or add to make either format better?"
--
-- The answers are verbatim and may name organizations, so free_texts.csv
-- is in .gitignore and must not be committed.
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
       CASE x1.answer
         WHEN '0' THEN 'conversation'
         WHEN '1' THEN 'questionnaire'
         WHEN '2' THEN 'no preference'
       END AS preference,
       COALESCE(x2.answer, '') AS reason,
       COALESCE(x4.answer, '') AS improvement
FROM complete p
LEFT JOIN answers x1 ON x1.code = p.code AND x1.question_id = 'X1'
LEFT JOIN answers x2 ON x2.code = p.code AND x2.question_id = 'X2'
LEFT JOIN answers x4 ON x4.code = p.code AND x4.question_id = 'X4'
ORDER BY p.code;
