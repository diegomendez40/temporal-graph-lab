MATCH (a:User)-[x:MESSAGE]->(b:User)-[y:MESSAGE]->(c:User)
WHERE a <> b AND b <> c AND a <> c
WITH a.id AS src, c.id AS dst,
     x.ts - (x.ts % $w) AS t1, y.ts - (y.ts % $w) AS t2
RETURN src, dst, max(CASE WHEN t1 < t2 THEN 1 ELSE 0 END) AS strict_ok,
       max(CASE WHEN t1 <= t2 THEN 1 ELSE 0 END) AS ties_ok
ORDER BY src, dst
