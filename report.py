"""What a data buyer gets: numbers about groups, never about one person."""

LENGTHS = ["Under 15 seconds", "15 to 60 seconds", "Over 60 seconds"]

GROUPS_SQL = """
SELECT
    members.activity,
    CASE
        WHEN views.video_ms < 15000 THEN 'Under 15 seconds'
        WHEN views.video_ms <= 60000 THEN '15 to 60 seconds'
        ELSE 'Over 60 seconds'
    END AS length,
    COUNT(DISTINCT views.member) AS people,
    COUNT(*) AS views,
    AVG(views.long_view) AS long_share
FROM views
JOIN members ON members.member = views.member
WHERE members.sharing = 1
GROUP BY 1, 2
"""

TOTALS_SQL = """
SELECT members.activity, COUNT(DISTINCT views.member) AS people, COUNT(*) AS views
FROM views
JOIN members ON members.member = views.member
WHERE members.sharing = 1
GROUP BY 1
ORDER BY people DESC, members.activity
"""


def round_to_ten(number):
    return int((number + 5) // 10 * 10)


def build_report(connection, smallest_group):
    """Return one row per audience, with small groups hidden."""
    cells = {}
    for row in connection.execute(GROUPS_SQL):
        cells[(row["activity"], row["length"])] = row

    report = []
    for total in connection.execute(TOTALS_SQL).fetchall():
        if total["people"] < smallest_group:
            report.append({"audience": total["activity"], "people": None, "views": None, "cells": None})
            continue

        hidden = find_hidden(cells, total["activity"], smallest_group)
        shown_cells = []
        for length in LENGTHS:
            cell = cells.get((total["activity"], length))
            if length in hidden or cell is None:
                shown_cells.append({"length": length, "hidden": True, "views": None, "long_share": None})
            else:
                shown_cells.append({
                    "length": length,
                    "hidden": False,
                    "views": round_to_ten(cell["views"]),
                    "long_share": round(cell["long_share"] * 100),
                })
        report.append({
            "audience": total["activity"],
            "people": round_to_ten(total["people"]),
            "views": round_to_ten(total["views"]),
            "cells": shown_cells,
        })
    return report


def find_hidden(cells, activity, smallest_group):
    """Decide which cells in one row to hide.

    If only one cell is hidden, a reader can work it out: total minus the cells they can
    see. So when exactly one is hidden, the next smallest is hidden too.
    """
    hidden = []
    visible = []
    for length in LENGTHS:
        cell = cells.get((activity, length))
        if cell is None or cell["people"] < smallest_group:
            hidden.append(length)
        else:
            visible.append(length)

    if len(hidden) == 1:
        smallest = visible[0]
        for length in visible:
            if cells[(activity, length)]["people"] < cells[(activity, smallest)]["people"]:
                smallest = length
        hidden.append(smallest)
    return hidden
