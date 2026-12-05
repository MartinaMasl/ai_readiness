-- Metric 1, agreement of scores: the level (0–5) assigned to every
-- subdimension by each format, one row per respondent and subdimension
-- (13 respondents x 12 subdimensions).
-- Used for exact agreement, agreement within one level, mean difference
-- and mean absolute difference.
--
-- Complete respondents only: real respondents (codes not starting with
-- "T") who finished both assessments with all 12 subdimension results and
-- submitted the comparison questionnaire. Excluded assessments never count.

WITH complete AS (
  SELECT r.code, r.role
  FROM respondents r
  WHERE r.code NOT LIKE 'T%'
    AND r.feedback_submitted_at IS NOT NULL
    AND (SELECT COUNT(*) FROM conversations c
         WHERE c.respondent_code = r.code AND c.excluded = 0 AND c.finished_at IS NOT NULL
           AND (SELECT COUNT(*) FROM subdimension_results s WHERE s.conversation_id = c.id) = 12) = 2
),
levels AS (
  SELECT c.respondent_code AS code, c.format, s.position, s.dimension, s.subdimension,
         s.level, s.insufficient_evidence
  FROM conversations c
  JOIN subdimension_results s ON s.conversation_id = c.id
  WHERE c.excluded = 0
)
SELECT p.code AS respondent,
       p.role,
       ch.position,
       ch.dimension,
       ch.subdimension,
       ch.level AS chatbot,
       qu.level AS questionnaire,
       ch.insufficient_evidence AS chatbot_insufficient_evidence,
       qu.insufficient_evidence AS questionnaire_insufficient_evidence
FROM complete p
JOIN levels ch ON ch.code = p.code AND ch.format = 'chatbot'
JOIN levels qu ON qu.code = p.code AND qu.format = 'questionnaire' AND qu.subdimension = ch.subdimension
ORDER BY p.code, ch.position;
