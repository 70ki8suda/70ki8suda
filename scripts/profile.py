"""Refresh the profile from the last 365 complete UTC days. Run from repo root."""
import json
import re
import subprocess
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import datetime, timedelta, timezone
from html import escape
from pathlib import Path

QUERY = """
query($start: DateTime!, $end: DateTime!) {
  user(login: "70ki8suda") {
    contributionsCollection(from: $start, to: $end) {
      totalCommitContributions
      commitContributionsByRepository(maxRepositories: 100) {
        repository { visibility primaryLanguage { name } }
        contributions { totalCount }
      }
    }
  }
}
"""


def aggregate(data):
    counts = Counter()
    received = 0
    for row in data["commitContributionsByRepository"]:
        repo = row["repository"]
        n = row["contributions"]["totalCount"]
        received += n
        if repo["visibility"] == "PUBLIC":
            lang = repo["primaryLanguage"]
            counts[lang["name"] if lang else "Unclassified"] += n
    if received != data["totalCommitContributions"] or not sum(counts.values()):
        raise ValueError("Incomplete or empty contribution data")
    rows = counts.most_common()
    if len(rows) > 6:
        rows = rows[:5] + [("Other", sum(n for _, n in rows[5:]))]
    return rows


def chart(rows, total, dates, dark):
    accent, ink, muted = (("#65deca", "#e6f2ef", "#a2b9b7") if dark else
                          ("#00796f", "#142625", "#506462"))
    colors = [accent, "#ce785c", "#7793c4", "#d3ae50", "#9d81ac", "#889696"]
    mono = "Menlo,Consolas,monospace"
    sans = "Helvetica Neue,Arial,sans-serif"
    lines = []

    def label(x, y, color, font, size, value, anchor="start"):
        lines.append(f'<text x="{x}" y="{y}" fill="{color}" font-family="{font}" '
                     f'font-size="{size}" text-anchor="{anchor}">{escape(value)}</text>')

    label(32, 181, accent, mono, 17, f"{total} PUBLIC COMMITS")
    label(808, 181, muted, sans, 17, f"By repo primary language · {dates}", "end")
    x = 32
    for i, (name, n) in enumerate(rows):
        left = 32 + 272 * (i % 3)
        y = 235 + 31 * (i // 3)
        width = 776 * n / total
        color = colors[i]
        lines.append(f'<path d="M{x:.2f} 201h{width - min(1, width/2):.2f}" '
                     f'stroke="{color}" stroke-width="6" fill="none"/>')
        lines.append(f'<path d="M{left} {y-6}h10" stroke="{color}" stroke-width="10" fill="none"/>')
        short = name if len(name) <= 14 else name[:13] + "…"
        label(left + 20, y, ink, sans, 19, short)
        label(left + 232, y, muted, mono, 18, f"{n/total:.1%}", "end")
        x += width
    return "\n".join(lines)


def replace_once(text, pattern, new):
    result, count = re.subn(pattern, lambda _: new, text, flags=re.S)
    if count != 1:
        raise ValueError(f"Expected one match for {pattern}")
    return result


def main():
    today = datetime.now(timezone.utc).date()
    start, end = today - timedelta(days=365), today - timedelta(days=1)
    response = subprocess.check_output([
        "gh", "api", "graphql", "-f", f"query={QUERY}",
        "-f", f"start={start}T00:00:00Z", "-f", f"end={end}T23:59:59Z",
    ])
    data = json.loads(response)
    if data.get("errors"):
        raise ValueError("GitHub returned GraphQL errors")
    rows = aggregate(data["data"]["user"]["contributionsCollection"])
    total = sum(n for _, n in rows)
    dates = f"{start:%d %b %Y} – {end:%d %b %Y}"
    summary = f"{total} public commits by repository primary language ({dates}): "
    summary += ", ".join(f"{name} {n/total:.1%}" for name, n in rows)
    print(summary)
    files = {}
    for path in map(Path, ["README.md", "assets/home-light.svg", "assets/home-dark.svg"]):
        text = replace_once(path.read_text(), r'\d+ public commits by repository primary language [^"<]+',
                            escape(summary))
        if path.suffix == ".svg":
            block = chart(rows, total, dates, "dark" in path.name)
            text = replace_once(text, r"(?<=<!-- stats -->\n).*?(?=\n<!-- /stats -->)", block)
            ET.fromstring(text)
        files[path] = text
    for path, text in files.items():
        path.write_text(text)


if __name__ == "__main__":
    main()
