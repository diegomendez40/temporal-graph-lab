"""Rebuild the signed change curves from a verified CollegeMsg summary."""

import csv
import sys
from pathlib import Path


def chart(rows):
    if [row["seconds"] for row in rows] != ["1", "60", "3600", "86400"]:
        raise ValueError("Expected second, minute, hour and day in order")
    baseline = int(rows[0]["strict_pairs"])
    x = (100, 260, 420, 580)
    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="800" height="424" '
        'viewBox="0 0 800 424" role="img" aria-labelledby="title description">',
        '<title id="title">CollegeMsg two-hop pairs by timestamp resolution</title>',
        '<desc id="description">Added pairs above zero allow ties. Lost pairs below '
        'zero require strict order. The table in the report gives exact counts.</desc>',
        '<rect width="800" height="424" fill="#ffffff"/>',
        '<g font-family="Arial, Helvetica, sans-serif" fill="#1c2f42" font-size="15">',
        '<text x="24" y="31" font-size="22" font-weight="bold">'
        'How clock precision changes two-hop reachability</text>',
        f'<text x="24" y="56">CollegeMsg · Change relative to {baseline:,} pairs '
        'in strict order at one-second resolution</text>',
    ]
    for tick in range(-4, 5, 2):
        y = 248 - 28 * tick
        color = "#8695a3" if tick == 0 else "#dfe6ec"
        label = f"{tick:+}%" if tick else "0%"
        svg.append(f'<path d="M66 {y}H598" stroke="{color}"/>')
        svg.append(f'<text x="53" y="{y+5}" text-anchor="end">{label}</text>')
    for pos, bucket in zip(x, ("Second", "Minute", "Hour", "UTC day")):
        svg.append(f'<text x="{pos}" y="402" text-anchor="middle">{bucket}</text>')

    for key, name, sign, color in (
        ("ties_added", "Ties allowed", 1, "#006c68"),
        ("strict_lost", "Strict order", -1, "#a33c10"),
    ):
        changes = [sign * int(row[key]) * 100 / baseline for row in rows]
        if max(changes) > 5 or min(changes) < -4:
            raise ValueError("Change exceeds the CollegeMsg chart scale")
        ys = [248 - 28 * change for change in changes]
        points = " ".join(f"{p},{y:.2f}" for p, y in zip(x, ys))
        dash = ' stroke-dasharray="8 5"' if sign < 0 else ""
        svg.append(f'<polyline points="{points}" stroke="{color}" '
                   f'stroke-width="3" fill="none"{dash}/>')
        svg.append(f'<g fill="{color}" font-weight="bold">')
        for p, y, value in zip(x, ys, changes):
            if sign > 0:
                svg.append(f'<circle cx="{p}" cy="{y:.2f}" r="6"/>')
            else:
                svg.append(f'<rect x="{p-4}" y="{y-4:.2f}" width="8" height="8" '
                           'stroke="white" stroke-width="1"/>')
            precision = 4 if 0 < abs(value) < 0.01 else 2
            label = f"{value:+.{precision}f}%" if value else "0%"
            if p != x[-1]:
                offset = -16 if sign > 0 else 27
                label_x = p - 15 if p == x[2] else p
                svg.append(f'<text x="{label_x}" y="{y+offset:.2f}" '
                           f'text-anchor="middle">{label}</text>')
        caption = "added" if sign > 0 else "lost"
        svg.append(f'<text x="606" y="{ys[-1]-3:.2f}" font-size="17">{name}</text>')
        svg.append(f'<text x="606" y="{ys[-1]+19:.2f}" font-weight="normal">'
                   f'{changes[-1]:+.2f}% · {int(rows[-1][key]):,} {caption}</text></g>')
    return "\n".join(svg + ["</g></svg>", ""])


if __name__ == "__main__":
    with Path(sys.argv[1]).open(newline="") as stream:
        print(chart(list(csv.DictReader(stream))), end="")
