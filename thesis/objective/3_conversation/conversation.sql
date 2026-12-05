-- Metric 3, course of the conversation with the chatbot: one row per
-- respondent (chatbot assessment only).
--
-- questions          chatbot messages without the intro and the closing
--                    message (12 opening questions + follow-ups +
--                    clarifications + redirects)
-- follow_ups         follow-up questions (log counters, all subdimensions)
-- clarifications     explanations when the respondent asked what a question
--                    or term meant
-- redirects          steering back when the message was off topic
-- messages           messages written by the respondent
-- words              words written by the respondent (whitespace-separated)
-- follow_up_subdimensions   subdimensions with at least one follow-up (of 12)
-- budget_used_dimensions    dimensions where the follow-up limit per
--                           dimension (2) was reached (of 4)
--
-- Complete respondents only (see ../1_agreement/subdimension_levels.sql).

WITH complete AS (
  SELECT r.code, r.role
  FROM respondents r
  WHERE r.code NOT LIKE 'T%' -- test respondents do not count
    AND r.feedback_submitted_at IS NOT NULL
    AND (SELECT COUNT(*) FROM conversations c
         WHERE c.respondent_code = r.code AND c.excluded = 0 AND c.finished_at IS NOT NULL
           AND (SELECT COUNT(*) FROM subdimension_results s WHERE s.conversation_id = c.id) = 12) = 2
),
chats AS (
  SELECT c.id, c.respondent_code AS code, c.state
  FROM conversations c JOIN complete p ON p.code = c.respondent_code
  WHERE c.excluded = 0 AND c.format = 'chatbot'
),
messages AS (
  SELECT ch.code,
         json_extract(m.value, '$.role') AS role,
         -- text with line breaks and tabs as spaces, repeated spaces collapsed
         trim(replace(replace(replace(replace(replace(replace(
           json_extract(m.value, '$.text'), char(10), ' '), char(13), ' '), char(9), ' '),
           '    ', ' '), '  ', ' '), '  ', ' ')) AS text
  FROM chats ch, json_each(ch.state, '$.transcript') m
),
message_counts AS (
  SELECT code,
         SUM(role = 'chatbot') - 2 AS questions,
         SUM(role = 'respondent') AS messages,
         SUM(CASE WHEN role = 'respondent' AND text <> ''
                  THEN length(text) - length(replace(text, ' ', '')) + 1 ELSE 0 END) AS words
  FROM messages
  GROUP BY code
),
counters AS (
  SELECT ch.code, s.dimension,
         json_extract(s.entry, '$.counters.follow_ups') AS follow_ups,
         json_extract(s.entry, '$.counters.clarifications') AS clarifications,
         json_extract(s.entry, '$.counters.redirects') AS redirects
  FROM chats ch JOIN subdimension_results s ON s.conversation_id = ch.id
),
per_dimension AS (
  SELECT code, dimension, SUM(follow_ups) AS follow_ups FROM counters GROUP BY code, dimension
)
SELECT p.code AS respondent,
       p.role,
       mc.questions,
       (SELECT SUM(follow_ups) FROM counters c WHERE c.code = p.code) AS follow_ups,
       (SELECT SUM(clarifications) FROM counters c WHERE c.code = p.code) AS clarifications,
       (SELECT SUM(redirects) FROM counters c WHERE c.code = p.code) AS redirects,
       mc.messages,
       mc.words,
       (SELECT COUNT(*) FROM counters c WHERE c.code = p.code AND c.follow_ups > 0) AS follow_up_subdimensions,
       (SELECT COUNT(*) FROM per_dimension d WHERE d.code = p.code AND d.follow_ups >= 2) AS budget_used_dimensions
FROM complete p
JOIN message_counts mc ON mc.code = p.code
ORDER BY p.code;
