"""Build the website from cv.yaml into _site/."""

import argparse
import html
import json
import shutil

from cv_common import (
    PRESENT,
    ROOT,
    load_cv,
    load_yaml,
    markdown,
    strip_markdown,
    timeline_position,
    timeline_span,
)

OUTPUT = ROOT / "_site"
STATIC_FILES = ("style.css", "app.js", "portfolio.css")
PORTFOLIO_FILE = ROOT / "portfolio.yaml"
NUMERALS = ("I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X")

# Short names used in timeline labels.
INSTITUTION_LABELS = {
    "Harvard University": "Harvard",
    "University of Massachusetts Amherst": "UMass Amherst",
    "Kwansei Gakuin University": "Kwansei Gakuin",
    "International Christian University": "ICU",
}
HARVARD = "Harvard University"
BANDS = [
    ["work", "Work and education"],
    ["writing", "Writing"],
    ["speaking", "Speaking and radio"],
    ["teaching", "Teaching and convening"],
    ["press", "In the press"],
    ["service", "Service"],
]


def short_label(text, limit=38):
    """Shorten a title for the timeline, cutting at a colon or a word boundary."""
    text = strip_markdown(text).strip().rstrip(".")
    if ":" in text[: limit + 6]:
        text = text.split(":")[0]
    if len(text) > limit:
        text = text[:limit].rsplit(" ", 1)[0].rstrip(",;–-") + "…"
    return text


def linked(text, url):
    return f"[{text}]({url})" if url else text


def as_list(text):
    return [text] if text else []


def role_prefix(entry):
    return f'{entry["role"]}. ' if entry.get("role") else ""


def make_item(
    band, kind, item_id, title, meta, when, start, end, themes, items=None, label=None, **extra
):
    item = {
        "id": item_id,
        "band": band,
        "kind": kind,
        "title": title,
        "meta": meta,
        "when": when,
        "start": start,
        "end": end,
        "span": bool(end - start > 0.3),
        "themes": themes or ["community"],
        "items": items or [],
        "label": label or short_label(title),
    }
    item.update({key: value for key, value in extra.items() if value})
    return item


def experience_items(cv):
    for i, job in enumerate(cv["experience"]):
        start, end, when = timeline_span(job.get("start"), job.get("end"))
        employer = job.get("short_org") or job["organization"].split(",")[0]
        yield make_item(
            "work",
            "Position",
            f"exp{i}",
            job["title"],
            f'{job["organization"]}, {job["location"]}',
            when,
            start,
            end,
            job.get("themes"),
            job.get("items"),
            label=f'{job["title"]}, {employer}',
            image=job.get("image"),
            credits=job.get("credits"),
        )


def grant_items(cv):
    for i, grant in enumerate(cv["grants"]):
        start, end, when = timeline_span(grant["start"], grant["end"])
        press = [m for url in grant.get("press", []) for m in cv["media"] if m.get("url") == url]
        quote = next((m["pull_quote"] for m in press if m.get("pull_quote")), None)
        meta = f'{grant["funder"]}, with {grant["partner"]}. {grant["amount"]}'
        if grant.get("co_lead"):
            meta += f'. Co-led with {grant["co_lead"]}'
        yield make_item(
            "work",
            "Grant",
            f"grt{i}",
            linked(grant["title"], grant.get("url")),
            meta,
            when,
            start,
            end,
            grant["themes"],
            [grant["description"]],
            label=f'{grant["amount"]} R&D project: multilingual, explainable NLP',
            quote=quote,
        )


def education_items(cv):
    for i, entry in enumerate(cv["education"]):
        start, end, when = timeline_span(entry.get("start"), entry.get("end"))
        school = entry["institution"].split(",")[0]
        degree = strip_markdown(entry["degree"]).split(":")[0]
        yield make_item(
            "work",
            entry.get("kind", "Degree"),
            f"edu{i}",
            entry["degree"],
            f'{entry["institution"]}, {entry["location"]}',
            when,
            start,
            end,
            entry.get("themes"),
            entry.get("items"),
            label=f"{degree}, {INSTITUTION_LABELS.get(school, school)}",
        )


def publication_items(cv):
    publications = cv["publications"]
    groups = (
        ("Publication", publications["refereed"] + publications["thesis"]),
        ("Essay", publications["other"]),
    )
    for kind, entries in groups:
        for i, entry in enumerate(entries):
            start, _ = timeline_position(entry["year"])
            yield make_item(
                "writing",
                kind,
                f"{kind[:3]}{i}",
                linked(entry["title"].rstrip("."), entry.get("url")),
                f'{entry["authors"]}. *{entry["venue"]}*',
                str(entry["year"]),
                start,
                start,
                entry.get("themes"),
                image=entry.get("image"),
            )


def talk_items(cv):
    for i, talk in enumerate(cv["talks"]):
        start, when = timeline_position(talk["date"])
        # `teaching: true` moves a session out of Speaking and in with the courses.
        if talk.get("teaching"):
            band, kind = "teaching", "Session"
        elif talk.get("type") == "workshop":
            band, kind = "speaking", "Workshop"
        else:
            band, kind = "speaking", "Talk"
        yield make_item(
            band,
            kind,
            f"tlk{i}",
            linked(talk["title"], talk.get("url")),
            f'{talk["event"]}, {talk["location"]}',
            when,
            start,
            start,
            talk.get("themes"),
            as_list(talk.get("description")),
            image=talk.get("image"),
        )


def radio_episode(show, show_index, index, episode):
    start, when = timeline_position(episode["date"])
    return {
        "id": f"brd{show_index}-{index}",
        "kind": "Radio episode",
        "title": linked(f'*{episode["title"]}*', episode.get("url")),
        "meta": f'{show["show"]}, {show["outlet"]}. With {episode["with"]}',
        "when": when,
        "start": start,
        "end": start,
        "themes": show["themes"],
        "items": as_list(episode.get("topic")),
        "label": strip_markdown(episode["title"]),
        "image": episode.get("image"),
    }


def broadcast_items(cv):
    for i, show in enumerate(cv["broadcast"]):
        title = linked(f'*{show["show"]}*', show.get("url"))
        meta = f'{show["outlet"]}. {show["role"]}'
        name = strip_markdown(show["show"])
        if "episodes" not in show:
            start, when = timeline_position(show.get("date"))
            yield make_item(
                "speaking",
                show.get("kind", "Radio"),
                f"brd{i}",
                title,
                meta,
                when,
                start,
                start,
                show.get("themes"),
                as_list(show.get("topic")),
                label=f'{name}, {show["outlet"]}',
            )
            continue

        episodes = [radio_episode(show, i, j, e) for j, e in enumerate(show["episodes"])]
        episodes.sort(key=lambda e: e["start"])
        first, last = episodes[0], episodes[-1]
        yield make_item(
            "speaking",
            "Radio series",
            f"brd{i}",
            title,
            meta,
            f'{first["when"].split()[-1]}–{last["when"].split()[-1]}',
            first["start"],
            last["start"],
            show["themes"],
            [f'{e["when"]}: {e["title"]}, with {e["meta"].split("With ")[-1]}' for e in episodes],
            label=f'{name}, {show["outlet"]} ({len(episodes)} episodes)',
            ticks=episodes,
        )


def course_items(cv):
    for i, course in enumerate(cv["teaching"]["courses"]):
        start, _ = timeline_position(course["year"])
        yield make_item(
            "teaching",
            "Course",
            f"crs{i}",
            linked(course["title"], course.get("url")),
            course["institution"],
            course["term"],
            start,
            start,
            course.get("themes"),
            [course["description"]],
        )


def series_entry(kind, prefix, index, entry):
    start, when = timeline_position(entry["date"])
    meta = role_prefix(entry) + entry["host"]
    if entry.get("location"):
        meta += f', {entry["location"]}'
    return {
        "id": f"{prefix}-{index}",
        "kind": kind,
        "title": linked(f'*{entry["title"]}*', entry.get("url")),
        "meta": meta,
        "when": when,
        "start": start,
        "end": start,
        "themes": entry.get("themes") or ["community"],
        "items": as_list(entry.get("description")),
        "label": strip_markdown(entry["title"]),
        "image": entry.get("image"),
        "credits": entry.get("credits"),
    }


def series_item(kind, prefix, entries, title, meta, label):
    """Group dated entries into one timeline item with a tick per entry."""
    ticks = [series_entry(kind, prefix, i, entry) for i, entry in enumerate(entries)]
    ticks.sort(key=lambda t: t["start"])
    themes = {theme for tick in ticks for theme in tick["themes"]}
    themes = sorted(themes, key=lambda t: (-sum(t in tick["themes"] for tick in ticks), t))
    first, last = ticks[0], ticks[-1]
    return make_item(
        "teaching",
        kind + "s",
        prefix,
        title,
        meta,
        f'{first["when"].split()[-1]}–{last["when"].split()[-1]}',
        first["start"],
        last["start"],
        themes,
        [f'{t["when"]}: {t["title"]}' for t in ticks],
        label=label,
        ticks=ticks,
    )


def organizing_items(cv):
    workshops = cv["teaching"]["workshops"]
    yield series_item(
        "Workshop",
        "wks",
        workshops,
        "Workshops in digital scholarship",
        HARVARD,
        f"Digital-scholarship workshops, Harvard ({len(workshops)})",
    )
    harvard = [e for e in cv["organizing"] if e["host"] == HARVARD]
    others = [e for e in cv["organizing"] if e["host"] != HARVARD]
    yield series_item(
        "Symposium",
        "sym",
        harvard,
        "Art-and-technology events",
        f"{HARVARD}, Cambridge, MA",
        f"ArtTechPsyche, sIGHTLines and other events, Harvard ({len(harvard)})",
    )
    for i, event in enumerate(others):
        start, when = timeline_position(event["date"])
        yield make_item(
            "teaching",
            "Symposium",
            f"org{i}",
            linked(f'*{event["title"]}*', event.get("url")),
            role_prefix(event) + f'{event["host"]}, {event["location"]}',
            when,
            start,
            start,
            event.get("themes"),
            as_list(event.get("description")),
            label=short_label(event["title"]) + f' ({event.get("role", "organizer").lower()})',
            image=event.get("image"),
            credits=event.get("credits"),
        )


def press_items(cv):
    for i, article in enumerate(cv["media"]):
        start, when = timeline_position(article["date"])
        meta = article["outlet"]
        if article.get("mentions"):
            meta += f'. {article["mentions"]}'
        outlet = article["outlet"].split(" (")[0].split(" —")[0]
        yield make_item(
            "press",
            "Press",
            f"prs{i}",
            linked(article["title"], article.get("url")),
            meta,
            when,
            start,
            start,
            article.get("themes"),
            label=f'{outlet}: {short_label(article["title"], 30)}',
            quote=article.get("pull_quote"),
            credits=article.get("credits"),
            image=article.get("image"),
        )


def service_items(cv):
    for i, entry in enumerate(cv["editorial"]):
        start, end, when = timeline_span(
            entry.get("start", entry.get("year")), entry.get("end", entry.get("year"))
        )
        venue = short_label(entry["venue"].split(":")[0].split(" (")[0], 26)
        yield make_item(
            "service",
            "Editorial",
            f"edt{i}",
            entry["role"],
            linked(entry["venue"], entry.get("url")),
            when,
            start,
            end,
            entry["themes"],
            label=f'{entry["role"]}, {venue}',
        )
    for i, entry in enumerate(cv["activities"]):
        start, end, when = timeline_span(entry["start"], entry["end"])
        yield make_item(
            "service",
            "Activity",
            f"act{i}",
            entry["role"],
            f'{entry["organization"]}, {entry["location"]}',
            when,
            start,
            end,
            entry.get("themes"),
            entry["items"],
            label=f'{entry["role"]}, {entry["organization"]}',
        )


def place_spans(cv):
    spans = []
    for place in cv.get("places", []):
        start, end, _ = timeline_span(place["start"], place["end"])
        spans.append({"place": place["place"], "start": start, "end": end})
    return spans


def site_data(cv):
    person = cv["person"]
    sections = (
        experience_items,
        grant_items,
        education_items,
        publication_items,
        talk_items,
        broadcast_items,
        course_items,
        organizing_items,
        press_items,
        service_items,
    )
    name = f'{person["first_name"]} {person["last_name"]}'
    if person.get("suffix"):
        name += f', {person["suffix"]}'
    return {
        "person": {
            "name": name,
            "position": person["position"],
            "summary": person["summary"],
            "linkedin": person["linkedin"],
            "scholar": person["google_scholar"]["id"],
            "photo": person.get("photo"),
        },
        "themes": cv["themes"],
        "items": [item for section in sections for item in section(cv)],
        "places": place_spans(cv),
        "updated": str(cv["meta"]["last_updated"]),
        "present": PRESENT,
        "bands": BANDS,
    }


def versioned(page):
    """Stamp each local stylesheet and script link with a hash of the file, so a
    browser holding an older copy fetches the new one after every deploy."""
    import hashlib

    for name in STATIC_FILES:
        stamp = hashlib.sha1((ROOT / "site" / name).read_bytes()).hexdigest()[:10]
        for prefix in ('href="', 'href="../', 'src="', 'src="../'):
            page = page.replace(f'{prefix}{name}"', f'{prefix}{name}?v={stamp}"')
    return page


def write_site(data):
    shutil.rmtree(OUTPUT, ignore_errors=True)
    OUTPUT.mkdir()
    shutil.copytree(ROOT / "assets", OUTPUT / "assets")
    for name in STATIC_FILES:
        shutil.copy(ROOT / "site" / name, OUTPUT / name)

    template = (ROOT / "site" / "template.html").read_text(encoding="utf-8")
    payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    (OUTPUT / "index.html").write_text(versioned(template.replace("/*DATA*/ null", payload)), encoding="utf-8")
    (OUTPUT / ".nojekyll").touch()


def paragraphs(text):
    return "".join(f"<p>{markdown(p)}</p>" for p in str(text).split("\n\n") if p.strip())


def bullet_list(points):
    return "<ul>" + "".join(f"<li>{markdown(p)}</li>" for p in points) + "</ul>"


def theme_color(study):
    return f'style="--c: var(--t-{study["theme"]})"' if study.get("theme") else ""


def render_figure(image):
    if image.get("row"):
        # pictures side by side at one height: each item's `ratio` (width / height) sets its share
        items = "".join(
            f'<img src="../{html.escape(i["src"])}" alt="{html.escape(i["alt"])}" loading="lazy" '
            f'style="flex: {i.get("ratio", 1)} 1 0; aspect-ratio: {i.get("ratio", 1)}" />'
            for i in image["row"]
        )
        caption = f'<figcaption>{markdown(image["caption"])}</figcaption>' if image.get("caption") else ""
        return f'<figure class="pics"><div class="pics-items">{items}</div>{caption}</figure>'

    """A framed picture or, when `video` is given, a silent looping clip with `src` as its poster.
    `more` adds companion pictures in a row beneath it, under the same caption."""
    caption = f'<figcaption>{markdown(image["caption"])}</figcaption>' if image.get("caption") else ""
    alt = html.escape(image["alt"])
    if image.get("video"):
        # A silent loop, like a moving screenshot; controls let anyone pause it.
        poster = f' poster="../{html.escape(image["src"])}"' if image.get("src") else ""
        media = (
            f'<video src="../{html.escape(image["video"])}"{poster} autoplay muted loop '
            f'playsinline controls preload="metadata" aria-label="{alt}"></video>'
        )
    else:
        media = f'<img src="../{html.escape(image["src"])}" alt="{alt}" loading="lazy" />'
    if image.get("more"):
        # companion pages, smaller and side by side beneath the main one
        media += '<div class="more">' + "".join(
            f'<img src="../{html.escape(m["src"])}" alt="{html.escape(m["alt"])}" loading="lazy" />'
            for m in image["more"]
        ) + "</div>"
    return f"<figure>{media}{caption}</figure>"


def render_chart(chart):
    """Grouped monthly bars in plain HTML, so the text keeps the page's own type at any width.
    Partial months are hatched; every figure is also in a table under the plot."""
    months, series = chart["months"], chart["series"]
    partial = chart.get("partial", {})
    peak = max(v for s in series for v in s["values"])
    step = chart.get("step", 20000)
    top = -(-peak * 1.08 // step) * step  # headroom, rounded up to a gridline
    lines = "".join(
        f'<div class="gl" style="--v:{v}"><span>{v:,}</span></div>' for v in range(0, int(top) + 1, step)
    )
    cols = []
    for i, month in enumerate(months):
        edge = " start" if i < 2 else " end" if i >= len(months) - 2 else ""
        part = " partial" if month in partial else ""
        bars = "".join(
            f'<span class="bar" style="--v:{s["values"][i]};--s:{s["color"]}" '
            f'data-tip="{html.escape(month)} · {html.escape(s["short"])}: {s["values"][i]:,}"></span>'
            for s in series
        )
        mark = "<sup>*</sup>" if part else ""
        cols.append(f'<div class="col{edge}{part}">{bars}<span class="m"><span>{html.escape(month)}{mark}</span></span></div>')
    legend = "".join(
        f'<li><span class="sw" style="--s:{s["color"]}"></span>{html.escape(s["name"])}</li>' for s in series
    )
    head = "".join(f"<th scope=\"col\">{html.escape(s['short'])}</th>" for s in series)
    rows = "".join(
        f'<tr><th scope="row">{html.escape(m)}{" (" + html.escape(partial[m]) + ")" if m in partial else ""}</th>'
        + "".join(f"<td>{s['values'][i]:,}</td>" for s in series)
        + "</tr>"
        for i, m in enumerate(months)
    )
    rows += (
        '<tr class="total"><th scope="row">Total</th>'
        + "".join(f"<td>{sum(s['values']):,}</td>" for s in series)
        + "</tr>"
    )
    caption = f"<figcaption>{markdown(chart['caption'])}</figcaption>" if chart.get("caption") else ""
    return (
        f'<figure class="chart"><div class="chart-head"><h4>{markdown(chart["title"])}</h4>'
        f'<ul class="legend">{legend}</ul></div>'
        f'<div class="plot" style="--max:{int(top)}" aria-hidden="true">{lines}'
        f'<div class="cols" style="--n:{len(months)}">{"".join(cols)}</div></div>'
        f'<details class="chart-data"><summary>The figures</summary><table>'
        f'<thead><tr><th scope="col">Month</th>{head}</tr></thead><tbody>{rows}</tbody></table></details>'
        f"{caption}</figure>"
    )


def render_flow(flow):
    """A small how-it-works diagram in HTML: one source node feeding several lanes,
    each lane a route (`via`) to the people it reaches (`to`). Lanes run as rows on
    wide screens and side by side, under the source, on phones."""

    def node(n, cls, style=""):
        items = "".join(f"<li>{markdown(i)}</li>" for i in n.get("items", []))
        note = f'<span class="nn">{markdown(n["note"])}</span>' if n.get("note") else ""
        return (
            f'<div class="node {cls}" style="{style}"><strong>{markdown(n["title"])}</strong>'
            + (f"<ul>{items}</ul>" if items else "")
            + note
            + "</div>"
        )

    heads = "".join(f'<span class="fh">{markdown(h)}</span>' for h in flow.get("heads", []))
    lanes = flow["lanes"]
    body = node(flow["source"], "src", f"--rows:{len(lanes)}")
    for k, lane in enumerate(lanes, start=1):
        at = f"--row:{k + 1};--lane:{k}"
        body += (
            f'<span class="arr a1" style="{at}" aria-hidden="true"></span>'
            + node(lane["via"], "via", at)
            + f'<span class="arr a2" style="{at}" aria-hidden="true"></span>'
            + node(lane["to"], "to", at)
        )
    caption = f"<figcaption>{markdown(flow['caption'])}</figcaption>" if flow.get("caption") else ""
    title = f'<h4>{markdown(flow["title"])}</h4>' if flow.get("title") else ""
    return (
        f'<figure class="flow">{title}<div class="flow-grid" style="--lanes:{len(lanes)}">'
        f"{heads}{body}</div>{caption}</figure>"
    )


WHEEL_SCRIPT = """
(function () {
  document.querySelectorAll("figure.wheel").forEach(function (fig) {
    var data = JSON.parse(fig.querySelector("script[type='application/json']").textContent);
    var svg = fig.querySelector("svg"), panel = fig.querySelector(".wheel-panel");
    var kind = panel.querySelector(".wp-kind"), name = panel.querySelector(".wp-name"),
        def = panel.querySelector(".wp-def"), note = panel.querySelector(".wp-note");
    function show(el) {
      var d = data[el.getAttribute("data-k")];
      if (!d) return;
      svg.querySelectorAll(".on").forEach(function (e) { e.classList.remove("on"); });
      el.classList.add("on");
      svg.classList.add("picked");
      kind.textContent = d.kind;
      name.textContent = d.name;
      def.textContent = d.def;
      note.textContent = d.note || "";
      panel.style.setProperty("--w", d.color || "var(--rule)");
      panel.classList.add("set");
    }
    svg.querySelectorAll("[data-k]").forEach(function (el) {
      ["mouseenter", "focus", "click"].forEach(function (ev) {
        el.addEventListener(ev, function () { show(el); });
      });
      el.addEventListener("keydown", function (e) {
        if (e.key === "Enter" || e.key === " ") { e.preventDefault(); show(el); }
      });
    });
  });
})();
"""


def render_wheel(wheel):
    """The MyMuEx wheel as an SVG drawn here: a ring of triggers around a center of
    time (the square) and scope (the circle). Hovering, tapping or tabbing to any
    part shows its definition beside the wheel; every definition is also listed
    in plain HTML beneath, for readers without scripts."""
    import math

    triggers = wheel["triggers"]
    n = len(triggers) + 1  # one segment at the top holds the emblem
    step = 360 / n
    R, r, rt = 196, 112, 154

    def pt(radius, deg):
        a = math.radians(deg - 90)
        return radius * math.cos(a), radius * math.sin(a)

    def wedge(i):
        a0, a1 = i * step - step / 2, i * step + step / 2
        (x0, y0), (x1, y1) = pt(R, a0), pt(R, a1)
        (x2, y2), (x3, y3) = pt(r, a1), pt(r, a0)
        return (f"M{x0:.2f},{y0:.2f}A{R},{R} 0 0 1 {x1:.2f},{y1:.2f}"
                f"L{x2:.2f},{y2:.2f}A{r},{r} 0 0 0 {x3:.2f},{y3:.2f}Z")

    # the printed wheel's own sequence, yellow at the emblem round to yellow-green
    palette = wheel.get("colors") or [
        "#d6b913", "#e0a713", "#e6941a", "#ea871d", "#ee8522", "#ea7224", "#e65a27",
        "#e0412a", "#d6282c", "#c8204f", "#bd1c78", "#902989", "#6c3290", "#583b95",
        "#3f4b9c", "#2f62a8", "#1e74b4", "#1a86bd", "#1e98bf", "#1a8f87", "#118a58",
        "#3a9c3f", "#69a131", "#9db323",
    ]

    def color(i):
        return palette[i % len(palette)]

    data, segs = {}, []
    # the emblem, as on the printed wheel: a temple front inside a pin-shaped diamond
    ex, ey = pt(rt, 0)
    columns = "".join(f'<rect x="{c - 0.9}" y="-3.8" width="1.8" height="6.2"/>' for c in (-5.5, -1.8, 1.8, 5.5))
    segs.append(
        f'<g class="emb"><path d="{wedge(0)}" fill="{color(0)}" stroke="#fff" stroke-width="1.2"/>'
        f'<g transform="translate({ex:.2f},{ey + 1:.2f})">'
        '<path d="M0,-19L15,-2L0,21L-15,-2Z" fill="none" stroke="#fff" stroke-width="2.2" stroke-linejoin="round"/>'
        '<g fill="#fff"><path d="M-8,-7L0,-12L8,-7Z"/><rect x="-8" y="-6.2" width="16" height="1.8"/>'
        f'{columns}<rect x="-9" y="2.6" width="18" height="2"/></g></g></g>'
    )
    for i, t in enumerate(triggers, start=1):
        key = f"t{i}"
        c = color(i)
        data[key] = {"kind": "Trigger", "name": t["name"], "def": t["def"], "note": t.get("note", ""), "color": c}
        mid = i * step
        x, y = pt(rt, mid)
        rot = mid - 90 if mid <= 180 else mid + 90
        segs.append(
            f'<g class="seg" data-k="{key}" tabindex="0" role="button" aria-label="{html.escape(t["name"])}">'
            f'<path d="{wedge(i)}" fill="{c}" stroke="#fff" stroke-width="1.2"/>'
            f'<text x="{x:.2f}" y="{y:.2f}" fill="#fff" transform="rotate({rot:.2f} {x:.2f} {y:.2f})" '
            f'text-anchor="middle" dominant-baseline="central" font-size="8.6" letter-spacing="0.5">'
            f'{html.escape(t["name"].upper())}</text></g>'
        )

    center = wheel.get("center", {})
    for key, v in center.items():
        data[key] = {"kind": v["kind"], "name": v["name"], "def": v["def"], "color": "#9a9389"}

    def ctr(key, inner):
        if key not in center:
            return inner
        return (f'<g class="ctr" data-k="{key}" tabindex="0" role="button" '
                f'aria-label="{html.escape(center[key]["name"])}">{inner}</g>')

    g, band = 66, 13  # half-width of the time square, and its band
    side = lambda k, x, y, rot: ctr(k, (
        f'<text x="{x}" y="{y}" transform="rotate({rot} {x} {y})" text-anchor="middle" '
        f'dominant-baseline="central" class="sq" fill="#fff" font-size="8.4" letter-spacing="0.6">'
        f'{html.escape(center.get(k, {}).get("name", k).upper())}</text>'))
    square = (
        f'<rect x="{-g}" y="{-g}" width="{2*g}" height="{2*g}" fill="none" stroke="#b5aea3" stroke-width="{band}"/>'
        + side("atemporal", 0, -g, 0) + side("during", 0, g, 0)
        + side("before", -g, 0, -90) + side("after", g, 0, 90)
    )
    scope_r = 46
    arc = lambda pid, a0, a1: (
        f'<path id="{pid}" fill="none" d="M{pt(scope_r, a0)[0]:.2f},{pt(scope_r, a0)[1]:.2f}'
        f'A{scope_r},{scope_r} 0 0 1 {pt(scope_r, a1)[0]:.2f},{pt(scope_r, a1)[1]:.2f}"/>')
    scopes = (
        arc("mx-ind", -55, 55) + arc("mx-com", 65, 175) + arc("mx-soc", 185, 295)
        + "".join(
            ctr(k, f'<text class="sc" fill="#9a9389" font-size="7.6" letter-spacing="0.6">'
                   f'<textPath href="#{pid}" startOffset="50%" text-anchor="middle">'
                   f'{html.escape(center.get(k, {}).get("name", k).upper())}</textPath></text>')
            for k, pid in (("individual", "mx-ind"), ("community", "mx-com"), ("society", "mx-soc"))
        )
        + '<circle r="34" fill="none" stroke="#b5aea3" stroke-width="4"/>'
        + '<circle cy="-8" r="9" fill="#b5aea3"/><path d="M-17,22a17,17 0 0 1 34,0Z" fill="#b5aea3"/>'
    )
    hint = html.escape(wheel.get("hint", ""))
    listing = "".join(
        f"<dt>{html.escape(t['name'])}</dt><dd>{html.escape(t['def'])}</dd>" for t in triggers
    )
    caption = f"<figcaption>{markdown(wheel['caption'])}</figcaption>" if wheel.get("caption") else ""
    payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    return (
        '<figure class="wheel"><div class="wheel-body">'
        '<svg viewBox="-200 -200 400 400" width="470" height="470" style="width:100%;max-width:470px;height:auto" '
        'font-family="Alegreya Sans, Gill Sans, sans-serif" font-weight="700" '
        'role="group" aria-label="The MyMuEx framework, interactive">'
        + "".join(segs) + square + scopes + "</svg>"
        f'<div class="wheel-panel" aria-live="polite"><span class="wp-kind">MyMuEx</span>'
        f'<strong class="wp-name">23 triggers</strong><p class="wp-def">{hint}</p><p class="wp-note"></p></div>'
        "</div>"
        f'<details class="chart-data wheel-list"><summary>All 23 triggers</summary><dl>{listing}</dl></details>'
        f"{caption}"
        f'<script type="application/json">{payload}</script><script>{WHEEL_SCRIPT}</script></figure>'
    )


CARD_ICONS = {
    # line drawings from the printed MyMuEx cards, on a 60-unit square
    "access": (
        '<rect x="2" y="2" width="56" height="56"/>'
        '<path d="M20.7,2V58M39.3,2V58M2,20.7H58M2,39.3H58"/>'
        '<g fill="url(#mx-diag)" stroke="none">'
        '<rect x="20.7" y="2" width="18.6" height="18.7"/><rect x="2" y="20.7" width="18.7" height="18.6"/>'
        '<rect x="39.3" y="20.7" width="18.7" height="18.6"/><rect x="20.7" y="39.3" width="18.6" height="18.7"/></g>'
    ),
    "aesthetics": (
        '<g fill="url(#mx-flat)" stroke="none"><path d="M50,2H58V20L50,28Z"/><path d="M2,40H10V58H2Z"/></g>'
        '<rect x="2" y="2" width="56" height="56"/>'
        '<path d="M10,2V58M50,2V28M10,37L43,2M20,58L58,20"/>'
    ),
}


def render_cards(cards):
    """MyMuEx cards drawn in HTML and SVG: icon, title, rule and definition, as printed."""
    defs = (
        '<svg width="0" height="0" style="position:absolute" aria-hidden="true"><defs>'
        '<pattern id="mx-diag" width="4" height="4" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'
        '<line x1="0" y1="0" x2="0" y2="4" stroke="#14110e" stroke-width="1.3"/></pattern>'
        '<pattern id="mx-flat" width="4" height="3.2" patternUnits="userSpaceOnUse">'
        '<line x1="0" y1="1.6" x2="4" y2="1.6" stroke="#14110e" stroke-width="1.1"/></pattern>'
        "</defs></svg>"
    )
    items = "".join(
        '<div class="mcard">'
        f'<svg class="mc-icon" viewBox="0 0 60 60" aria-hidden="true" fill="none" stroke="#14110e" '
        f'stroke-width="2.2">{CARD_ICONS.get(c.get("icon"), "")}</svg>'
        f'<span class="mc-name">{html.escape(c["name"].upper())}</span><span class="mc-rule"></span>'
        f'<p>{markdown(c["def"])}</p><span class="mc-foot">My Museum Experience (MyMuEx) Cards</span></div>'
        for c in cards["items"]
    )
    caption = f"<figcaption>{markdown(cards['caption'])}</figcaption>" if cards.get("caption") else ""
    return f'<figure class="cards">{defs}<div class="cards-row">{items}</div>{caption}</figure>'


def render_study(study, numeral, drafts):
    def fact(value):
        # a mapping becomes one labeled line per group, e.g. Skills by area
        if isinstance(value, dict):
            return "".join(
                f'<span class="fgroup"><em>{html.escape(k)}</em> {markdown(v)}</span>' for k, v in value.items()
            )
        return markdown(value)

    facts = "".join(
        f"<dt>{html.escape(label)}</dt><dd>{fact(value)}</dd>" for label, value in study.get("facts", {}).items()
    )
    figure = render_figure(study["image"]) if study.get("image") else ""
    sections = "".join(
        f'<section><h3>{markdown(part["heading"])}</h3>'
        + (paragraphs(part["body"]) if part.get("body") else "")
        + (
            f'<blockquote class="pull"><p>{markdown(part["quote"]["text"])}</p>'
            f'<cite>{markdown(part["quote"]["cite"])}</cite></blockquote>'
            if part.get("quote")
            else ""
        )
        + (bullet_list(part["points"]) if part.get("points") else "")
        + (render_wheel(part["wheel"]) if part.get("wheel") else "")
        + (render_cards(part["cards"]) if part.get("cards") else "")
        + (render_figure(part["image"]) if part.get("image") else "")
        + (render_chart(part["chart"]) if part.get("chart") else "")
        + (render_flow(part["flow"]) if part.get("flow") else "")
        + "</section>"
        for part in study.get("sections", [])
    )
    todo = ""
    if drafts and study.get("todo"):
        todo = f'<aside class="todo"><strong>To fill in</strong>{bullet_list(study["todo"])}</aside>'
    return (
        f'<article class="study" id="{study["id"]}" {theme_color(study)}>'
        f'<header><div class="num" aria-hidden="true">{numeral}</div><div>'
        f'<div class="kicker">{markdown(study["kicker"])}</div>'
        f'<h2>{markdown(study["title"])}</h2>'
        f'<span class="gloss">{markdown(study["gloss"])}</span></div></header>'
        f'<dl class="facts">{facts}</dl>{figure}{sections}{todo}</article>'
    )


def render_portfolio(portfolio, person, updated, drafts):
    name = f'{person["first_name"]} {person["last_name"]}'
    if person.get("suffix"):
        name += f', {person["suffix"]}'
    studies = portfolio["studies"]
    contents = "".join(
        f'<li><a href="#{s["id"]}" {theme_color(s)}><span class="n">{NUMERALS[i]}</span>'
        f'<span class="k">{markdown(s.get("card_kicker") or s["kicker"])}</span><span class="t">{markdown(s["title"])}</span>'
        f'<span class="g">{markdown(s["gloss"])}</span></a></li>'
        for i, s in enumerate(studies)
    )
    photo = ""
    if person.get("photo"):
        photo = f'<img id="portrait" src="../{person["photo"]}" alt="" />'
    banner = ""
    if not portfolio.get("publish"):
        banner = '<div class="draft-banner">Draft · not published · notes marked “To fill in” are hidden once it is</div>'
    rose = "M20 2L22.2 17.8L38 20L22.2 22.2L20 38L17.8 22.2L2 20L17.8 17.8Z"
    colophon = (
        '<svg viewBox="0 0 40 40" aria-hidden="true">'
        '<circle cx="20" cy="20" r="19" fill="none" stroke="#8F7036" stroke-width=".6"/>'
        + "".join(
            f'<path d="{rose}" fill="none" stroke="#8F7036" stroke-width=".8" '
            f'transform="rotate({angle} 20 20)"/>'
            for angle in (45, 0)
        )
        + '<circle cx="20" cy="20" r="1.8" fill="#972B1A"/></svg>'
    )
    body = (
        f'{banner}<div class="sheet"><a class="back" href="../">‹ The full record, year by year</a>'
        f'<header class="mast"><div class="ident">{photo}<div>'
        f'<h1><a href="../">{html.escape(name)}</a></h1>'
        f'<p class="pos">{markdown(portfolio.get("position") or person["position"])}</p></div></div></header>'
        f'<div class="flourish"></div>'
        f'<main><div class="title"><h2>{markdown(portfolio["title"])}</h2>'
        f'<p>{markdown(portfolio["subtitle"])}</p></div>'
        f'<p class="intro">{markdown(portfolio["intro"])}</p>'
        f'<ol class="contents">{contents}</ol>'
        + "".join(render_study(s, NUMERALS[i], drafts) for i, s in enumerate(studies))
        + f'</main><footer class="colophon"><div class="flourish" style="width:100%"></div>{colophon}'
        f'<span>Updated {updated:%B %Y}. Every year of the work, on the astrolabe: '
        f'<a href="../">{person["homepage"].split("//")[-1].rstrip("/")}</a>.</span></footer></div>'
    )
    template = (ROOT / "site" / "portfolio.html").read_text(encoding="utf-8")
    title = f'{strip_markdown(portfolio["title"])}: {name}'
    return (
        template.replace("/*TITLE*/", html.escape(title))
        .replace("/*DESCRIPTION*/", html.escape(strip_markdown(portfolio["subtitle"])))
        .replace("/*BODY*/", body)
    )


def write_portfolio(cv, drafts):
    """Write _site/portfolio/ when the portfolio is published, or always for a draft build."""
    if not PORTFOLIO_FILE.exists():
        return False
    portfolio = load_yaml(PORTFOLIO_FILE)
    if not (portfolio.get("publish") or drafts):
        return False
    page = render_portfolio(portfolio, cv["person"], cv["meta"]["last_updated"], drafts)
    (OUTPUT / "portfolio").mkdir(exist_ok=True)
    (OUTPUT / "portfolio" / "index.html").write_text(versioned(page), encoding="utf-8")
    return True


def link_portfolio(data, drafts):
    """Point the main page at the portfolio: a plate under the name, and a link on each entry a study covers."""
    if not PORTFOLIO_FILE.exists():
        return
    portfolio = load_yaml(PORTFOLIO_FILE)
    if not (portfolio.get("publish") or drafts):
        return
    studies = portfolio["studies"]
    data["portfolio"] = {"href": "portfolio/", "count": len(studies)}
    for study in studies:
        match = study.get("cv_entry")
        if not match:
            continue
        hits = [
            it
            for it in data["items"]
            if match["title"] in it["title"] and match.get("meta", "") in (it.get("meta") or "")
        ]
        if len(hits) != 1:
            raise SystemExit(f'portfolio.yaml: cv_entry of "{study["id"]}" matches {len(hits)} entries, not 1')
        hits[0]["case"] = f'portfolio/#{study["id"]}'


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--drafts", action="store_true", help="also build unpublished pages, with their notes"
    )
    args = parser.parse_args()
    cv = load_cv()
    data = site_data(cv)
    link_portfolio(data, args.drafts)
    write_site(data)
    print(f'Built {OUTPUT / "index.html"} with {len(data["items"])} entries')
    if write_portfolio(cv, args.drafts):
        print(f'Built {OUTPUT / "portfolio" / "index.html"}')


if __name__ == "__main__":
    main()
