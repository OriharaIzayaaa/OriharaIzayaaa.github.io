#!/usr/bin/env python3
"""Turn the .bib files in _bibliography into Markdown lists for the website.

references.bib (Zotero export) gives _includes/publications.md and preprints.md.
A preprint is hidden when a published article has the same short title (or, if
there is no short title, the same title).

activities.bib (edited by hand) gives talks.md, posters.md, data.md and
awards.md. Talks and posters are limited to the last CONFERENCE_YEARS calendar
years, counted from the build date, and to those presented by HIGHLIGHT_AUTHOR:
an entry with a presenter field naming someone else is left out.
A @dataset or @software entry with a paper field (a key in references.bib) is
shown as a [Data] or [Code] link on that paper instead; a dataset that also has
featured = {true} stays in the data list as well.
An optional label field sets the link text, e.g. label = {Analysis code}.
Only the Python standard library is needed.
"""
import re
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BIB_FILE = ROOT / "_bibliography" / "references.bib"
ACTIVITIES_FILE = ROOT / "_bibliography" / "activities.bib"
OUTPUT_DIR = ROOT / "_includes"
HIGHLIGHT_AUTHOR = ("Anders", "Gerrit")  # (family name, given name) shown in bold
PUBLISHED_TYPES = {"article", "inproceedings", "incollection", "inbook", "book"}
PREPRINT_TYPES = {"online", "unpublished", "misc", "report"}
CONFERENCE_YEARS = 5
LINK_LABELS = {"dataset": "Data", "software": "Code"}  # activity types shown as links on a paper
MONTHS = ("January February March April May June July August September "
          "October November December").split()


def read_braced(text, start):
    """Return the text inside the braces opening at start, and the end index."""
    depth, i = 0, start
    while i < len(text):
        if text[i] == "\\":
            i += 2
            continue
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0:
                return text[start + 1 : i], i + 1
        i += 1
    raise ValueError(f"Unbalanced braces near: {text[start:start + 60]!r}")


def parse_bib(text):
    entries = []
    for match in re.finditer(r"^\s*@(\w+)\s*(?=\{)", text, re.M):
        kind = match.group(1).lower()
        if kind in {"comment", "preamble", "string"}:
            continue
        body, _ = read_braced(text, match.end())
        key, _, rest = body.partition(",")
        fields, i = {}, 0
        while True:
            field = re.compile(r"\s*,?\s*([\w-]+)\s*=\s*").match(rest, i)
            if not field:
                break
            i = field.end()
            if i < len(rest) and rest[i] == "{":
                value, i = read_braced(rest, i)
            else:
                bare = re.compile(r'"[^"]*"|[^,\s]+').match(rest, i)
                value, i = bare.group(0).strip('"'), bare.end()
            fields[field.group(1).lower()] = value
        entries.append({"type": kind, "key": key.strip(), **fields})
    return entries


def clean(value):
    """Remove BibTeX braces and escapes, and make text safe for Markdown."""
    value = value.replace(r"\textasciitilde", "~")
    value = re.sub(r"\\([&%_$#{}])", r"\1", value)
    value = value.replace("{", "").replace("}", "").replace("--", "–")
    value = re.sub(r"\s+", " ", value).strip()
    return re.sub(r"([\\*_\[\]|<>`])", r"\\\1", value)


def plain_key(value):
    return re.sub(r"\W+", " ", value.replace("{", "").replace("}", "")).strip().casefold()


def initials(given):
    parts = []
    for name in given.split():
        hyphenated = [piece[0].upper() + "." for piece in name.split("-") if piece]
        parts.append("-".join(hyphenated))
    return " ".join(parts)


def format_authors(raw):
    authors = []
    for person in re.split(r"\s+and\s+", raw):
        family, _, given = person.partition(",")
        family, given = family.strip(), given.strip()
        text = clean(f"{family}, {initials(given)}" if given else family)
        if (family, given) == HIGHLIGHT_AUTHOR:
            text = f"**{text}**"
        authors.append(text)
    if len(authors) == 1:
        return authors[0]
    return ", ".join(authors[:-1]) + ", & " + authors[-1]


def link(entry):
    if entry.get("doi"):
        return f"https://doi.org/{entry['doi']}"
    return entry.get("url", "")


def venue(entry):
    if entry["type"] in PREPRINT_TYPES:
        return clean(entry.get("eprinttype") or "Preprint")
    name = clean(entry.get("journaltitle") or entry.get("booktitle") or entry.get("publisher", ""))
    text = f"*{name}*" if name else ""
    if entry.get("volume"):
        text += f", *{clean(entry['volume'])}*"
        if entry.get("number"):
            text += f"({clean(entry['number'])})"
    if entry.get("pages"):
        text += f", {clean(entry['pages'])}"
    return text


def format_entry(entry, extras=()):
    """extras: (label, url) pairs shown after the entry, e.g. ("Data", "https://...")."""
    year = entry.get("date", "n.d.")[:4]
    title = clean(entry.get("title", "Untitled"))
    target = link(entry)
    title_text = f"[{title}]({target})" if target else title
    # links go on their own line below the entry
    tail = ("<br>" + " · ".join(f"[{label}]({url})" for label, url in extras)) if extras else ""
    return f"- {format_authors(entry.get('author', ''))} ({year}). {title_text}. {venue(entry)}.{tail}\n"


def event_date(value):
    """Format 2025-07-30/2025-08-02 as: 2025, July 30–August 2."""
    start, _, end = value.partition("/")
    year, month, day = start.split("-")
    text = f"{year}, {MONTHS[int(month) - 1]} {int(day)}"
    if end:
        _, end_month, end_day = end.split("-")
        if end_month != month:
            text += f"–{MONTHS[int(end_month) - 1]} {int(end_day)}"
        else:
            text += f"–{int(end_day)}"
    return text


def format_activity(entry):
    title = clean(entry.get("title", "Untitled"))
    target = link(entry)
    title_text = f"[{title}]({target})" if target else title
    when = event_date(entry["eventdate"]) if entry.get("eventdate") else entry.get("date", "n.d.")[:4]
    parts = [title_text]
    if entry.get("symposium"):
        parts.append(f"In *{clean(entry['symposium'])}* \\[Symposium\\]")
    parts += [clean(entry[f]) for f in ("eventtitle", "venue") if entry.get(f)]
    details = " ".join(part if part[-1] in ".?!" else part + "." for part in parts)
    return f"- {format_authors(entry.get('author', ''))} ({when}). {details}\n"


def presented_by_me(entry):
    """True if the presenter field names HIGHLIGHT_AUTHOR, or there is no presenter field."""
    if "presenter" not in entry:
        return True
    family, _, given = entry["presenter"].partition(",")
    me_family, me_given = HIGHLIGHT_AUTHOR
    return (family.strip().casefold() == me_family.casefold()
            and given.strip()[:1].casefold() == me_given[:1].casefold())


def name_of(entry):
    """Name used to match a preprint with its published version."""
    return plain_key(entry.get("shorttitle") or entry.get("title", ""))


def is_true(entry, field):
    return entry.get(field, "").strip().casefold() in {"true", "yes", "1"}


def paper_links(activities, published, preprints):
    """Map a publication/preprint key to the [Data]/[Code] links attached to it.

    A link given for a preprint that is hidden by its published version moves
    to the published version.
    """
    by_key = {e["key"]: e for e in published + preprints}
    published_by_name = {name_of(e): e for e in published}
    links = {}
    for entry in activities:
        if entry["type"] not in LINK_LABELS or "paper" not in entry:
            continue
        target = by_key.get(entry["paper"])
        if target is None:
            print(f"Warning: {entry['key']} names paper {entry['paper']}, which is not in references.bib")
            continue
        if not link(entry):
            print(f"Warning: {entry['key']} has no doi or url")
            continue
        target = published_by_name.get(name_of(target), target)
        label = clean(entry.get("label", "")) or LINK_LABELS[entry["type"]]
        links.setdefault(target["key"], []).append((entry["type"], label, link(entry)))
    order = list(LINK_LABELS)
    result = {}
    for key, items in links.items():
        items.sort(key=lambda x: order.index(x[0]))
        original = [label for _, label, _ in items]
        labels, count = [], {}
        for label in original:
            if original.count(label) > 1:  # same text twice on one paper: number them
                count[label] = count.get(label, 0) + 1
                label = f"{label} {count[label]}"
            labels.append(label)
        result[key] = [(label, url) for label, (_, _, url) in zip(labels, items)]
    return result


def build_activities(entries, this_year):
    first_year = this_year - CONFERENCE_YEARS + 1
    sections = {"talk": "talks.md", "poster": "posters.md", "dataset": "data.md", "award": "awards.md"}
    start = lambda e: e.get("eventdate") or e.get("date", "")
    unknown = [e["key"] for e in entries if e["type"] not in sections and e["type"] not in LINK_LABELS]
    for kind, name in sections.items():
        items = [e for e in entries if e["type"] == kind]
        if kind in {"talk", "poster"}:
            items = [e for e in items if int(start(e)[:4]) >= first_year]
            not_mine = [e["key"] for e in items if not presented_by_me(e)]
            items = [e for e in items if presented_by_me(e)]
            if not_mine:
                print(f"{name} hidden (presented by someone else): " + ", ".join(not_mine))
        if kind == "dataset":
            items = [e for e in items if "paper" not in e or is_true(e, "featured")]
        lines = [format_activity(e) for e in sorted(items, key=start, reverse=True)]
        (OUTPUT_DIR / name).write_text("".join(lines), encoding="utf-8")
        print(f"{name}: {len(items)}")
    lone_code = [e["key"] for e in entries if e["type"] == "software" and "paper" not in e]
    if lone_code:
        print("Skipped (software without paper): " + ", ".join(lone_code))
    if unknown:
        print("Skipped (unknown entry type): " + ", ".join(unknown))


def main():
    entries = parse_bib(BIB_FILE.read_text(encoding="utf-8"))
    if not entries:
        sys.exit(f"No entries found in {BIB_FILE}")
    activities = parse_bib(ACTIVITIES_FILE.read_text(encoding="utf-8"))
    published = [e for e in entries if e["type"] in PUBLISHED_TYPES]
    preprints = [e for e in entries if e["type"] in PREPRINT_TYPES]
    other = [e["key"] for e in entries if e["type"] not in PUBLISHED_TYPES | PREPRINT_TYPES]

    published_names = {name_of(e) for e in published}
    hidden = [e for e in preprints if name_of(e) in published_names]
    visible = [e for e in preprints if name_of(e) not in published_names]
    links = paper_links(activities, published, preprints)

    newest_first = lambda e: e.get("date", "")
    OUTPUT_DIR.mkdir(exist_ok=True)
    for name, items in (("publications.md", published), ("preprints.md", visible)):
        lines = [format_entry(e, links.get(e["key"], ())) for e in sorted(items, key=newest_first, reverse=True)]
        (OUTPUT_DIR / name).write_text("".join(lines), encoding="utf-8")

    print(f"Publications: {len(published)}")
    print(f"Preprints shown: {len(visible)}")
    print("Preprints hidden: " + (", ".join(e["key"] for e in hidden) or "none"))
    if other:
        print("Skipped (unknown entry type): " + ", ".join(other))
    build_activities(activities, date.today().year)


if __name__ == "__main__":
    main()
