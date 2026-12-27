SELECT DISTINCT x.src AS src, y.dst AS dst
FROM events AS x JOIN events AS y ON x.dst = y.src
WHERE x.src <> x.dst AND y.src <> y.dst AND x.src <> y.dst
  AND y.ts > x.ts AND y.ts <= x.ts + 86400
ORDER BY x.src, y.dst;
