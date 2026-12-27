# Two-hop cases

The expected CSVs are hand-written. Each row represents one ordered pair of
endpoints connected by two directed events through a distinct intermediary.
Both endpoints must also differ from each other.

| Users | Events to check | Expected pairs |
| --- | --- | --- |
| 1–4 | Duplicate events, two intermediaries, a direct link and a one-second wait | (1, 3) once in all three outputs |
| 5–7 | Wait of exactly 86,400 seconds | (5, 7) in all three |
| 8–10 | Wait of 86,401 seconds | (8, 10) in static and strict |
| 11–13 | Simultaneous events | (11, 13) in static only |
| 14–16 | Second leg predates the first | (14, 16) in static only |
| 17–18 | Self-loops and a two-cycle | None |
| 19–21 | First leg at 0, 100000 and 200000, second at 100001 | (19, 21) in all three |
| 22–24 | First leg at 0, 5000 and 200000, second at 100001 | (22, 24) in static and strict |
| 25–27 | Directed triangle | (25, 27) and (26, 25) in all three, (27, 26) in static only |

The two groups spanning users 19–24 have matching timestamp extrema and
event counts on each leg. Only the first has a positive wait of at most
one day. Keeping only extrema cannot distinguish these two cases.
