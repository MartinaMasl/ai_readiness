-- Subjective metric 1, ratings per format: the comparison questionnaire's
-- ratings of the conversation (C1–C4) and of the questionnaire (Q1–Q4),
-- one row per respondent and construct (13 x 4 rows). The same statement
-- was rated for both formats, so the two values form a pair.
--
-- construct        ease of use (C1/Q1), perceived effort - Single Ease
--                  Question (C2/Q2), expressiveness (C3/Q3), perceived
--                  report accuracy (C4/Q4)
-- chatbot, questionnaire   rating on the 7-point scale, 1 = strongly
--                  disagree / very difficult, 7 = strongly agree / very
--                  easy (stored as option index 0–6, so +1)
-- content_version  version of the comparison questionnaire the answer was
--                  given in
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
  SELECT respondent_code AS code, question_id, CAST(answer AS INTEGER) + 1 AS rating, content_version
  FROM comparison_responses
  WHERE excluded = 0
)
SELECT p.code AS respondent,
       p.role,
       p.format_order,
       substr(c.question_id, 2) AS item,
       CASE substr(c.question_id, 2)
         WHEN '1' THEN 'ease of use'
         WHEN '2' THEN 'perceived effort'
         WHEN '3' THEN 'expressiveness'
         WHEN '4' THEN 'perceived report accuracy'
       END AS construct,
       c.rating AS chatbot,
       q.rating AS questionnaire,
       c.content_version
FROM complete p
JOIN answers c ON c.code = p.code AND c.question_id IN ('C1', 'C2', 'C3', 'C4')
JOIN answers q ON q.code = p.code AND q.question_id = 'Q' || substr(c.question_id, 2)
ORDER BY item, p.code;
