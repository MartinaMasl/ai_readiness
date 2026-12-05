-- Metric 4, effect of the order: one row per respondent with the order in
-- which they did the two assessments and the values compared between the
-- order groups.
--
-- format_order         chatbot_first or questionnaire_first (assigned randomly)
-- chatbot_overall, questionnaire_overall   overall score of each format
--                      (mean of the four dimension scores)
-- first_overall, second_overall   the same, by order of the assessments
-- exact_agreement      subdimensions with the same level in both formats (of 12)
-- first_report_seen    1 if the report of the first assessment was opened
--                      before the second assessment started, otherwise 0
--
-- Active times per respondent are in ../2_time/time.csv.
-- Complete respondents only (see ../1_agreement/subdimension_levels.sql).

WITH complete AS (
  SELECT r.code, r.role, r.format_order
  FROM respondents r
  WHERE r.code NOT LIKE 'T%'
    AND r.feedback_submitted_at IS NOT NULL
    AND (SELECT COUNT(*) FROM conversations c
         WHERE c.respondent_code = r.code AND c.excluded = 0 AND c.finished_at IS NOT NULL
           AND (SELECT COUNT(*) FROM subdimension_results s WHERE s.conversation_id = c.id) = 12) = 2
),
assessments AS (
  SELECT c.id, c.respondent_code AS code, c.format, c.created_at, c.first_report_viewed_at
  FROM conversations c JOIN complete p ON p.code = c.respondent_code
  WHERE c.excluded = 0
),
dimension_scores AS (
  SELECT a.code, a.format, s.dimension, AVG(s.level) AS score
  FROM assessments a JOIN subdimension_results s ON s.conversation_id = a.id
  GROUP BY a.code, a.format, s.dimension
),
overall AS (
  SELECT code, format, AVG(score) AS score FROM dimension_scores GROUP BY code, format
),
agreement AS (
  SELECT ch.code, SUM(sc.level = sq.level) AS exact_agreement
  FROM assessments ch
  JOIN subdimension_results sc ON sc.conversation_id = ch.id
  JOIN assessments qu ON qu.code = ch.code AND qu.format = 'questionnaire'
  JOIN subdimension_results sq ON sq.conversation_id = qu.id AND sq.subdimension = sc.subdimension
  WHERE ch.format = 'chatbot'
  GROUP BY ch.code
)
SELECT p.code AS respondent,
       p.role,
       p.format_order,
       oc.score AS chatbot_overall,
       oq.score AS questionnaire_overall,
       CASE p.format_order WHEN 'chatbot_first' THEN oc.score ELSE oq.score END AS first_overall,
       CASE p.format_order WHEN 'chatbot_first' THEN oq.score ELSE oc.score END AS second_overall,
       ag.exact_agreement,
       CASE WHEN f.first_report_viewed_at IS NOT NULL
                 AND julianday(f.first_report_viewed_at) < julianday(s.created_at) THEN 1 ELSE 0 END
         AS first_report_seen
FROM complete p
JOIN overall oc ON oc.code = p.code AND oc.format = 'chatbot'
JOIN overall oq ON oq.code = p.code AND oq.format = 'questionnaire'
JOIN agreement ag ON ag.code = p.code
JOIN assessments f ON f.code = p.code
  AND f.format = CASE p.format_order WHEN 'chatbot_first' THEN 'chatbot' ELSE 'questionnaire' END
JOIN assessments s ON s.code = p.code
  AND s.format = CASE p.format_order WHEN 'chatbot_first' THEN 'questionnaire' ELSE 'chatbot' END
ORDER BY p.code;
