-- Compare identities at each width with the second-level sets. A pair with
-- both an equal-time witness and a strict witness already belongs to S(1).
SELECT m.w AS seconds, count(*) AS static_pairs,
       count(*) FILTER (WHERE m.strict_ok) AS strict_pairs,
       count(*) FILTER (WHERE m.ties_ok) AS ties_pairs,
       count(*) FILTER (WHERE r.strict_ok AND NOT m.strict_ok) AS strict_lost,
       count(*) FILTER (WHERE m.strict_ok AND NOT r.strict_ok) AS strict_added,
       count(*) FILTER (WHERE r.strict_ok AND NOT m.ties_ok) AS ties_lost,
       count(*) FILTER (WHERE m.ties_ok AND NOT r.strict_ok) AS ties_added,
       count(*) FILTER (WHERE r.ties_ok AND NOT r.strict_ok) AS original_ties,
       count(*) FILTER (WHERE m.ties_ok AND NOT r.ties_ok) AS added_by_rounding
FROM membership AS m
JOIN membership AS r USING (src, dst)
WHERE r.w = 1
GROUP BY m.w ORDER BY m.w;
