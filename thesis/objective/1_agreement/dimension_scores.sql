-- Metric 1, agreement of scores: dimension scores and the overall score of
-- each format, one row per respondent and dimension (13 x 5 rows).
-- Dimension score = mean of its subdimension levels; overall score = mean
-- of the dimension scores (every dimension has three subdimensions, so
-- this equals the mean of all 12 levels). Used by score.py (Table 4.4).
--
-- Complete respondents only (see subdimension_levels.sql).

WITH complete AS (
  SELECT r.code, r.role
  FROM respondents r
  WHERE r.code NOT LIKE 'T%'
    AND r.feedback_submitted_at IS NOT NULL
    AND (SELECT COUNT(*) FROM conversations c
         WHERE c.respondent_code = r.code AND c.excluded = 0 AND c.finished_at IS NOT NULL
           AND (SELECT COUNT(*) FROM subdimension_results s WHERE s.conversation_id = c.id) = 12) = 2
),
dimension_scores AS (
  SELECT c.respondent_code AS code, c.format, s.dimension, MIN(s.position) AS position,
         AVG(s.level) AS score
  FROM conversations c
  JOIN subdimension_results s ON s.conversation_id = c.id
  WHERE c.excluded = 0
  GROUP BY c.respondent_code, c.format, s.dimension
),
scores AS (
  SELECT code, format, dimension, position, score FROM dimension_scores
  UNION ALL
  SELECT code, format, 'Overall', 99, AVG(score) FROM dimension_scores GROUP BY code, format
)
SELECT p.code AS respondent,
       p.role,
       ch.dimension,
       ch.score AS chatbot,
       qu.score AS questionnaire
FROM complete p
JOIN scores ch ON ch.code = p.code AND ch.format = 'chatbot'
JOIN scores qu ON qu.code = p.code AND qu.format = 'questionnaire' AND qu.dimension = ch.dimension
ORDER BY ch.position, p.code;
