-- Each user pair gets one row per UTC bucket width, even if neither rule holds.
-- Keep x and y joined through the same intermediate user before taking bool_or.
CREATE TEMP TABLE membership AS
SELECT w, x.src, y.dst,
       bool_or((x.ts // w) <  (y.ts // w)) AS strict_ok,
       bool_or((x.ts // w) <= (y.ts // w)) AS ties_ok
FROM events AS x JOIN events AS y ON x.dst = y.src
CROSS JOIN (VALUES (1), (60), (3600), (86400)) AS widths(w)
WHERE x.src <> x.dst AND y.src <> y.dst AND x.src <> y.dst
GROUP BY w, x.src, y.dst;
