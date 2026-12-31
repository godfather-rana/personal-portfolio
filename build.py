#!/usr/bin/env python3
"""Build the static site in dist/ from content.json.

python3 build.py           production build (what Vercel runs). TODO prompts are never rendered.
python3 build.py --drafts  local review build. TODO prompts for unfinished case-study sections
                           are shown inline and the pages are marked noindex. Do not deploy it.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import shutil
import sys
import textwrap
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent
DIST = ROOT / "dist"
CONTENT = ROOT / "content.json"

BANNED_IN_HTML = (
    "—",  # em dash
    "–",  # en dash
    "TODO",
    "lorem ipsum",
)
PHONE_DIGITS = re.compile(r"\d{10}")

# Strings that must appear somewhere on the site (home page or a case study).
# The contact address from content.json is checked as well.
REQUIRED_IN_SITE = (
    "Ameet Kumar Rana",
    "On-Demand Meta Hydration Pipeline",
    "High-volume downloader service",
    "Graph API migration",
    "TraceIQ",
    "65%",
    "One-click cloud setup",
    "$64K",
    "525+",
    "2,000+",
    "6M+",
    "58+",
    "99%",
    "95%",
    "Momentum Robotics",
    "Army Institute of Technology",
    "8.35",
    "HackerRank",
    "AWS Bedrock",
    "Thanos",
    "Exchange Online",
    "goroutines",
    "KarnaBaan.ai",
)

# Strings the home page itself must carry: hero links and new sections.
REQUIRED_ON_HOME = (
    "https://github.com/godfather-rana",
    "https://www.linkedin.com/in/ameet-kumar-rana-294b77161/",
    "https://leetcode.com/u/godfather_rana/",
    "https://www.hackerrank.com/profile/Godfather_Rana",
    "assets/Ameet-Kumar-Rana-Resume.pdf",
    'id="work"',
    'id="projects"',
    'id="videos"',
)


def esc(value: object) -> str:
    return html.escape(str(value), quote=True)


def load() -> dict:
    try:
        data = json.loads(CONTENT.read_text(encoding="utf-8"))
    except FileNotFoundError:
        sys.exit("content.json is missing. It is the only copy source for the site.")
    except json.JSONDecodeError as err:
        sys.exit(f"content.json is not valid JSON: {err}")
    # The Writing section and its menu link stay hidden until there is a post.
    if not data.get("writing", {}).get("posts"):
        data["nav"] = [item for item in data["nav"] if item["href"] != "#writing"]
    return data


def is_private_key(key: str) -> bool:
    return key in {"todo", "todos"} or key.startswith("_")


def scan_strings(node: object, path: str, errors: list[str]) -> None:
    if isinstance(node, dict):
        for key, value in node.items():
            if is_private_key(key):
                continue
            child = f"{path}.{key}" if path else key
            scan_strings(value, child, errors)
    elif isinstance(node, list):
        for index, value in enumerate(node):
            scan_strings(value, f"{path}[{index}]", errors)
    elif isinstance(node, str):
        for banned in ("—", "–"):
            if banned in node:
                errors.append(f"{path} contains {banned!r}")
        if PHONE_DIGITS.search(node):
            errors.append(f"{path} contains a 10-digit number. Do not publish a phone number.")
        if "TODO" in node:
            errors.append(f"{path} contains TODO. Put unfinished items under a todo key, not in rendered copy.")


def collect_todos(node: object, path: str, out: list[tuple[str, str]]) -> None:
    """Every string under a key named todo (not the top-level todos list)."""
    if isinstance(node, dict):
        for key, value in node.items():
            child = f"{path}.{key}" if path else key
            if key == "todo":
                for item in value if isinstance(value, list) else [value]:
                    out.append((path or "(root)", str(item)))
            elif key != "todos":
                collect_todos(value, child, out)
    elif isinstance(node, list):
        for index, value in enumerate(node):
            label = value.get("id") if isinstance(value, dict) and value.get("id") else str(index)
            collect_todos(value, f"{path}[{label}]", out)


# ---------------------------------------------------------------- shared pieces


def section_title(title: str, heading_id: str) -> str:
    return f'<h2 class="section-title" id="{esc(heading_id)}">{esc(title)}</h2>'


def check_url(url: str, where: str) -> str:
    if not url.startswith("https://") and not url.startswith("http://"):
        raise SystemExit(f"{where} has a link that is not an http(s) URL.")
    return url


def actions_html(actions: list[dict], prefix: str = "") -> str:
    parts = ['<div class="actions">']
    for action in actions:
        href = action["href"]
        if not re.match(r"^(https?:|mailto:|#)", href):
            href = prefix + href
        classes = "btn btn-primary" if action.get("kind") == "primary" else "btn"
        attrs = [f'class="{classes}"', f'href="{esc(href)}"']
        if action.get("ariaLabel") and action["ariaLabel"] != action["label"]:
            attrs.append(f'aria-label="{esc(action["ariaLabel"])}"')
        if action.get("download"):
            attrs.append(f'download="{esc(action["download"])}"')
        rel = action.get("rel")
        if rel:
            attrs.append(f'rel="{esc(rel)}"')
        parts.append(f'<a {" ".join(attrs)}>{esc(action["label"])}</a>')
    parts.append("</div>")
    return "\n".join(parts)


def todo_html(items: list[str] | None, drafts: bool) -> str:
    if not drafts or not items:
        return ""
    rows = "".join(f"<li>{esc(item)}</li>" for item in items)
    return (
        '<aside class="todo" aria-label="Notes for Ameet">'
        '<p class="todo-label">TODO for Ameet</p>'
        f"<ul>{rows}</ul></aside>"
    )


def stats_html(stats: list[dict], label: str) -> str:
    rows = "".join(
        f"<li><strong>{esc(s['value'])}</strong><span>{esc(s['label'])}</span></li>" for s in stats
    )
    return f'<ul class="stat-row" aria-label="{esc(label)}">{rows}</ul>'


# ---------------------------------------------------------------- diagrams


DG_W = 440
DG_MAIN_X, DG_MAIN_W = 8, 232
DG_SIDE_X, DG_SIDE_W = 298, 134
DG_GAP = 46


def _wrap(text: str, width: int) -> list[str]:
    return textwrap.wrap(text, width=width) or [""]


def _box(x: int, y: int, w: int, node: dict, label_chars: int, sub_chars: int) -> tuple[str, int]:
    label_lines = _wrap(node["label"], label_chars)
    sub_lines = _wrap(node["sub"], sub_chars) if node.get("sub") else []
    height = 14 + 19 * len(label_lines) + (4 + 17 * len(sub_lines) if sub_lines else 0) + 10
    kind = node.get("kind", "svc")
    parts = [f'<rect class="dg-box dg-{esc(kind)}" x="{x}" y="{y}" width="{w}" height="{height}" rx="10"/>']
    ty = y + 14 + 14
    cx = x + w / 2
    for line in label_lines:
        parts.append(f'<text class="dg-label" x="{cx:g}" y="{ty}" text-anchor="middle">{esc(line)}</text>')
        ty += 19
    if sub_lines:
        ty += 2
        for line in sub_lines:
            parts.append(f'<text class="dg-sub" x="{cx:g}" y="{ty}" text-anchor="middle">{esc(line)}</text>')
            ty += 17
    return "".join(parts), height


def diagram_svg(diagram: dict, uid: str) -> str:
    """A vertical flow of boxes with optional side boxes. Sized to stay legible on phones."""
    nodes = diagram["nodes"]
    sides = {s["at"]: s for s in diagram.get("side", [])}
    marker = f"dg-arrow-{uid}"
    body: list[str] = []
    y = 8
    spans: list[tuple[int, int]] = []  # (top, bottom) of each main box
    for index, node in enumerate(nodes):
        box, height = _box(DG_MAIN_X, y, DG_MAIN_W, node, 26, 32)
        body.append(box)
        spans.append((y, y + height))
        side = sides.get(index)
        if side:
            _, side_h = _box(0, 0, DG_SIDE_W, side, 15, 18)
            sy = int(y + height / 2 - side_h / 2)
            side_box, _ = _box(DG_SIDE_X, sy, DG_SIDE_W, side, 15, 18)
            body.append(side_box)
            ly = int(y + height / 2)
            x1, x2 = DG_MAIN_X + DG_MAIN_W, DG_SIDE_X
            start = f' marker-start="url(#{marker})"' if side.get("both") else ""
            body.append(
                f'<line class="dg-edge" x1="{x1 + (4 if start else 0)}" y1="{ly}" x2="{x2 - 4}" y2="{ly}"'
                f'{start} marker-end="url(#{marker})"/>'
            )
            if side.get("edge"):
                body.append(
                    f'<text class="dg-edge-label" x="{(x1 + x2) / 2:g}" y="{ly - 7}" text-anchor="middle">'
                    f"{esc(side['edge'])}</text>"
                )
            bottom = max(y + height, sy + side_h)
        else:
            bottom = y + height
        y = bottom + DG_GAP
    for (_, bottom_a), (top_b, _) in zip(spans, spans[1:]):
        x = DG_MAIN_X + DG_MAIN_W // 2
        body.append(
            f'<line class="dg-edge" x1="{x}" y1="{bottom_a}" x2="{x}" y2="{top_b - 4}" marker-end="url(#{marker})"/>'
        )
    total_h = y - DG_GAP + 8
    title_id, desc_id = f"dg-t-{uid}", f"dg-d-{uid}"
    return (
        f'<svg class="dg" viewBox="0 0 {DG_W} {total_h}" role="img" '
        f'aria-labelledby="{title_id} {desc_id}" xmlns="http://www.w3.org/2000/svg">'
        f'<title id="{title_id}">{esc(diagram["title"])}</title>'
        f'<desc id="{desc_id}">{esc(diagram["desc"])}</desc>'
        "<defs>"
        f'<marker id="{marker}" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" '
        'orient="auto-start-reverse"><path class="dg-head" d="M0 0L10 5L0 10z"/></marker>'
        "</defs>"
        f"{''.join(body)}</svg>"
    )


# ---------------------------------------------------------------- home page sections


def cells_html(values: list, mark: list[int] | None = None) -> str:
    """The number blocks from the videos. Decorative: the text beside them says the same."""
    marked = set(mark or [])
    cells = "".join(
        f'<span class="cell{" is-marked" if i in marked else ""}">{str(v).replace("-", "&minus;")}</span>'
        for i, v in enumerate(values)
    )
    return f'<span class="cells" aria-hidden="true">{cells}</span>'


def paragraphs_html(paragraphs: list[str]) -> str:
    return "".join(f"<p>{esc(p)}</p>" for p in paragraphs)


def experience_html(jobs: list[dict]) -> str:
    if not jobs:
        return '<p class="empty">Experience is added in content.json.</p>'
    blocks = []
    for job in jobs:
        roles = []
        for role in job["roles"]:
            bullets = "".join(f"<li>{esc(b)}</li>" for b in role["bullets"])
            roles.append(
                '<div class="role">'
                f"<h4>{esc(role['title'])}</h4>"
                f'<p class="dates">{esc(role["dates"])}</p>'
                f"<ul>{bullets}</ul>"
                "</div>"
            )
        note = f'<p class="job-meta">{esc(job["note"])}</p>' if job.get("note") else ""
        blocks.append(
            '<article class="job">'
            '<header class="job-head">'
            f"<h3>{esc(job['company'])}</h3>"
            f'<p class="job-meta">{esc(job["location"])}</p>'
            "</header>"
            f"{note}"
            f"{''.join(roles)}"
            "</article>"
        )
    return "".join(blocks)


def case_list_html(studies: list[dict]) -> str:
    rows = "".join(
        f'<li class="work" id="project-{esc(study["id"])}">'
        f'<div><h3><a href="work/{esc(study["id"])}/">{esc(study["title"])}</a></h3>'
        f"<p>{esc(study['summary'])}</p>"
        f'<p class="built-with">{esc(", ".join(study.get("facts", [])))}</p></div>'
        f'<p class="work-metric"><strong>{esc(study["metric"])}</strong> {esc(study["metricLabel"])}</p>'
        "</li>"
        for study in studies
    )
    return f'<ul class="work-list">{rows}</ul>'


def also_shipped_html(items: list[dict]) -> str:
    if not items:
        return ""
    rows = "".join(
        f"<li><h4>{esc(item['title'])}</h4><p>{esc(item['text'])}</p></li>" for item in items
    )
    return f'<div class="shipped"><h3 class="sub-title">Two more</h3><ul>{rows}</ul></div>'


def side_projects_html(projects: list[dict], drafts: bool) -> str:
    if not projects:
        return '<p class="empty">Nothing here yet.</p>'
    blocks = []
    for project in projects:
        points = "".join(f"<li>{esc(p)}</li>" for p in project.get("points", []))
        stack = ", ".join(project.get("stack", []))
        links = [
            f'<a href="{esc(check_url(link["url"], project["id"]))}">{esc(link["label"])}</a>'
            for link in project.get("links") or []
        ]
        link_html = (
            f'<p class="card-links">{"".join(links)}</p>'
            if links
            else f'<p class="muted status-line">{esc(project.get("status", ""))}</p>'
        )
        blocks.append(
            f'<article class="project" id="side-{esc(project["id"])}">'
            '<div class="project-head">'
            f"<h3>{esc(project['title'])}</h3>"
            f'<p class="project-tagline">{esc(project["tagline"])}</p>'
            "</div>"
            f'<p class="project-summary">{esc(project["summary"])}</p>'
            f'<ul class="cs-list">{points}</ul>'
            f'<p class="built-with">Built with {esc(stack)}.</p>'
            f"{link_html}"
            f"{todo_html(project.get('todo'), drafts)}"
            "</article>"
        )
    return "".join(blocks)


CHANNEL_ICONS = {
    "youtube": '<rect x="2.5" y="5.5" width="19" height="13" rx="4"/><path d="M10.3 9.2v5.6l4.8-2.8z" fill="currentColor"/>',
    "instagram": '<rect x="3.5" y="3.5" width="17" height="17" rx="5"/><circle cx="12" cy="12" r="4"/>'
    '<circle cx="16.9" cy="7.1" r=".7" fill="currentColor"/>',
}


def channel_icon(kind: str) -> str:
    return (
        '<svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true" fill="none" stroke="currentColor" '
        f'stroke-width="1.8" stroke-linejoin="round">{CHANNEL_ICONS[kind]}</svg>'
    )


def channel_links_html(channel: dict) -> str:
    links = "".join(
        f'<a class="channel-btn is-{esc(link["kind"])}" href="{esc(check_url(link["url"], "channel"))}" rel="me">'
        f'{channel_icon(link["kind"])}<span><strong>{esc(link["label"])}</strong> {esc(link["handle"])}</span></a>'
        for link in channel["links"]
    )
    return f'<div class="channel-links">{links}</div>'


def walls_svg(walls: list[int]) -> str:
    """Trapping Rain Water: grey walls, with the water each spot can hold."""
    size, step = 26, 29
    top = max(walls)
    parts = []
    for i, wall in enumerate(walls):
        level = min(max(walls[: i + 1]), max(walls[i:]))
        x = i * step
        if level > wall:
            parts.append(
                f'<rect class="water" x="{x - 3}" y="{(top - level) * step + 6}" width="{step + 3}" '
                f'height="{(level - wall) * step - (6 if wall else 9)}"/>'
            )
        for row in range(wall):
            parts.append(f'<rect class="wall" x="{x}" y="{(top - row - 1) * step}" width="{size}" height="{size}" rx="3"/>')
    return (
        f'<svg class="walls" viewBox="0 0 {len(walls) * step - 3} {top * step - 3}" aria-hidden="true">'
        f'{"".join(parts)}</svg>'
    )


# x, y, width, label. The same parts as in the video: phone, servers, cache, counter, database.
SHORTENER_BOXES = ((0, 73, 74, "Phone"), (118, 20, 84, "Server"), (118, 126, 84, "Server"),
                   (252, 0, 108, "Cache"), (252, 73, 108, "Database"), (252, 146, 108, "Counter"))
SHORTENER_LINES = ("M74 92L118 39", "M74 92L118 145", "M202 39L252 19", "M202 39L252 92", "M202 145L252 92", "M202 145L252 165")


def shortener_html(feature: dict) -> str:
    lines = "".join(f'<path d="{path}"/>' for path in SHORTENER_LINES)
    boxes = "".join(
        f'<rect x="{x}" y="{y}" width="{w}" height="38" rx="5"/>'
        f'<text x="{x + w / 2:g}" y="{y + 24}" text-anchor="middle">{esc(label)}</text>'
        for x, y, w, label in SHORTENER_BOXES
    )
    return (
        '<div class="shortener" aria-hidden="true">'
        f'<p class="long-link">{esc(feature["longLink"])}</p>'
        f'{cells_html(list(feature["shortCode"]), list(range(len(feature["shortCode"]))))}'
        f'<svg viewBox="-1 -1 362 186"><g class="wires">{lines}</g>{boxes}</svg></div>'
    )


def feature_html(feature: dict | None) -> str:
    if not feature:
        return ""
    more = "".join(
        f'<a href="{esc(check_url(link["url"], "channel feature"))}">{esc(link["label"])}</a>'
        for link in feature.get("more", [])
    )
    return (
        '<article class="feature"><div>'
        f'<p class="feature-label">{esc(feature["label"])}</p>'
        f'<h3>{esc(feature["title"])}</h3>'
        f'{paragraphs_html(feature["text"])}'
        f'<p class="feature-links"><a class="channel-btn" href="{esc(check_url(feature["url"], "channel feature"))}">'
        f'{channel_icon("youtube")}<strong>{esc(feature["button"])}</strong></a>{more}</p>'
        f"</div>{shortener_html(feature)}</article>"
    )


def channel_hero_html(channel: dict | None) -> str:
    if not channel:
        return ""
    demo = channel.get("demo")
    demo_html = (
        f'<div class="demo" data-demo data-values="{esc(json.dumps(demo["values"]))}">'
        f'<p class="demo-label">{esc(demo["label"])}</p>'
        f'{cells_html(demo["values"], [i for i, v in enumerate(demo["values"]) if v == 0])}'
        f'<button class="demo-btn" type="button" data-demo-run hidden data-reset="{esc(demo["reset"])}">'
        f'{esc(demo["button"])}</button>'
        '<p class="sr-only" role="status" data-demo-status></p></div>'
        if demo
        else ""
    )
    feature = channel.get("feature")
    feature_link = (
        f'<p class="hero-feature"><a href="{esc(check_url(feature["url"], "channel feature"))}">'
        f'{esc(feature["heroText"])}</a></p>'
        if feature
        else ""
    )
    return (
        '<aside class="hero-channel" aria-label="Video channel">'
        f'<p class="hero-channel-line">{esc(channel["heroLine"])}</p>'
        f"{demo_html}{feature_link}{channel_links_html(channel)}</aside>"
    )


def channel_html(channel: dict | None) -> str:
    if not channel:
        return '<p class="empty">Nothing here yet.</p>'
    videos = "".join(
        f'<li><a href="{esc(check_url(video["url"], "channel video"))}">'
        f'<span class="video-art">{walls_svg(video["walls"]) if video.get("walls") else cells_html(video.get("cells", []), video.get("mark"))}</span>'
        f'<strong>{esc(video["title"])}</strong><span>{esc(video["pattern"])}</span></a></li>'
        for video in channel.get("videos", [])
    )
    video_html = f'<ul class="channel-videos" aria-label="Recent videos">{videos}</ul>' if videos else ""
    return f'<p class="section-lead">{esc(channel["summary"])}</p>{feature_html(channel.get("feature"))}{video_html}{channel_links_html(channel)}'


def writing_html(writing: dict, drafts: bool) -> str:
    intro = f'<p class="section-lead">{esc(writing["intro"])}</p>' if writing.get("intro") else ""
    posts = writing.get("posts") or []
    if posts:
        rows = []
        for post in posts:
            rows.append(
                "<li>"
                f'<a href="{esc(check_url(post["url"], post["title"]))}">{esc(post["title"])}</a>'
                f'<time datetime="{esc(post["date"])}">{esc(post["date"])}</time>'
                f'<p>{esc(post.get("summary", ""))}</p>'
                "</li>"
            )
        body = f'<ul class="posts">{"".join(rows)}</ul>'
    else:
        body = f'<p class="empty empty-box">{esc(writing.get("empty", "Nothing published yet."))}</p>'
    return intro + body + todo_html(writing.get("todo"), drafts)


def skills_html(groups: list[dict]) -> str:
    rows = "".join(
        f'<div><dt>{esc(group["level"])}</dt><dd>{esc(", ".join(group["items"]))}</dd></div>' for group in groups
    )
    return f'<dl class="skills">{rows}</dl>'


def portrait_html(person: dict) -> str:
    photo = person.get("photo")
    if not photo:
        return ""
    return (
        f'<span class="portrait"><img src="{esc(photo)}" alt="{esc(person["photoAlt"])}" '
        'width="160" height="160"></span>'
    )


def home_body(data: dict, drafts: bool) -> str:
    person = data["person"]
    email = person["email"]
    writing = data.get("writing", {})

    def writing_block() -> str:
        if not writing.get("posts") and not drafts:
            return ""
        return f"""<section id="writing" aria-labelledby="writing-title">
      <div class="wrap">
        {section_title("Writing", "writing-title")}
        {writing_html(writing, drafts)}
      </div>
    </section>"""

    return f"""
    <section class="hero" aria-labelledby="hero-title">
      <div class="wrap hero-grid">
        <div>
          <div class="identity">
            {portrait_html(person)}
            <div>
              <h1 id="hero-title">{esc(person["name"])}</h1>
              <p class="eyebrow">{esc(person["eyebrow"])}</p>
            </div>
          </div>
          <p class="positioning">{esc(person["positioning"])}</p>
          <div class="summary">{paragraphs_html(person["summary"])}<p><strong>{esc(person["status"])}</strong></p></div>
          {actions_html(data["actions"])}
        </div>
        {channel_hero_html(data.get("channel"))}
      </div>
    </section>
    <section id="work" aria-labelledby="work-title">
      <div class="wrap">
        {section_title("What I've built at Druva", "work-title")}
        {case_list_html(data["caseStudies"])}
        {also_shipped_html(data.get("alsoShipped", []))}
      </div>
    </section>
    <section class="split" id="projects" aria-labelledby="projects-title">
      <div class="wrap">
        {section_title("Something I built for myself", "projects-title")}
        {side_projects_html(data.get("sideProjects", []), drafts)}
      </div>
    </section>
    <section id="videos" aria-labelledby="videos-title">
      <div class="wrap">
        {section_title((data.get("channel") or {}).get("title", "Videos"), "videos-title")}
        {channel_html(data.get("channel"))}
      </div>
    </section>
    {writing_block()}
    <section class="split" id="experience" aria-labelledby="experience-title">
      <div class="wrap">
        {section_title("Where I've worked", "experience-title")}
        {experience_html(data["experience"])}
      </div>
    </section>
    <section class="split" id="skills" aria-labelledby="skills-title">
      <div class="wrap">
        {section_title("Tools I know", "skills-title")}
        {skills_html(data["skills"])}
      </div>
    </section>
    <section class="split" id="about" aria-labelledby="about-title">
      <div class="wrap">
        {section_title("A bit about me", "about-title")}
        <div class="prose">{paragraphs_html(data["about"]["paragraphs"])}</div>
      </div>
    </section>
    <section class="split" id="contact" aria-labelledby="contact-title">
      <div class="wrap">
        {section_title("Say hello", "contact-title")}
        <p class="contact-lead">{esc(data["contact"]["text"])}</p>
        <p><a class="email-link" href="mailto:{esc(email)}">{esc(email)}</a></p>
        {actions_html(data.get("contactActions", data["actions"]))}
      </div>
    </section>"""


# ---------------------------------------------------------------- case study pages


def section_has_content(section: dict) -> bool:
    return any(section.get(key) for key in ("paragraphs", "items", "diagram", "decisions", "stats"))


def case_section_html(study: dict, section: dict, drafts: bool) -> str:
    parts = [
        f'<section class="cs-section" id="{esc(section["id"])}" aria-labelledby="h-{esc(section["id"])}">',
        f'<h2 id="h-{esc(section["id"])}">{esc(section["title"])}</h2>',
    ]
    if section.get("stats"):
        parts.append(stats_html(section["stats"], section["title"]))
    parts.append(paragraphs_html(section.get("paragraphs", [])))
    if section.get("diagram"):
        caption = f"<figcaption>{esc(section['caption'])}</figcaption>" if section.get("caption") else ""
        parts.append(
            f'<figure class="diagram">{diagram_svg(section["diagram"], study["id"])}{caption}</figure>'
        )
    if section.get("decisions"):
        rows = "".join(
            f"<div><dt>{esc(d['title'])}</dt><dd>{esc(d['body'])}</dd></div>" for d in section["decisions"]
        )
        parts.append(f'<dl class="decisions">{rows}</dl>')
    if section.get("items"):
        rows = "".join(f"<li>{esc(item)}</li>" for item in section["items"])
        parts.append(f'<ul class="cs-list">{rows}</ul>')
    parts.append(todo_html(section.get("todo"), drafts))
    parts.append("</section>")
    return "".join(parts)


def case_body(data: dict, index: int, drafts: bool) -> str:
    studies = data["caseStudies"]
    study = studies[index]
    sections = [s for s in study["sections"] if drafts or section_has_content(s)]
    toc = "".join(f'<li><a href="#{esc(s["id"])}">{esc(s["title"])}</a></li>' for s in sections)
    body = "".join(case_section_html(study, s, drafts) for s in sections)
    facts = ", ".join(study.get("facts", []))
    prev_s = studies[index - 1] if index > 0 else None
    next_s = studies[index + 1] if index + 1 < len(studies) else None
    pager = []
    if prev_s:
        pager.append(
            f'<a class="pager-prev" href="../{esc(prev_s["id"])}/"><span>Previous</span>{esc(prev_s["title"])}</a>'
        )
    if next_s:
        pager.append(
            f'<a class="pager-next" href="../{esc(next_s["id"])}/"><span>Next</span>{esc(next_s["title"])}</a>'
        )
    return f"""
    <article class="wrap cs" aria-labelledby="cs-title">
      <p class="crumb"><a href="../../#work">Back to all work</a></p>
      <header class="cs-head">
        <p class="card-context">{esc(study["context"])}</p>
        <h1 id="cs-title">{esc(study["title"])}</h1>
        <p class="cs-lead">{esc(study["summary"])}</p>
        <p class="metric">
          <span class="metric-value">{esc(study["metric"])}</span>
          <span class="metric-label">{esc(study["metricLabel"])}</span>
        </p>
        <p class="built-with">{esc(facts)}</p>
      </header>
      <div class="cs-layout">
        <nav class="toc" aria-label="On this page">
          <p>On this page</p>
          <ol>{toc}</ol>
        </nav>
        <div class="cs-main">{body}</div>
      </div>
      <nav class="pager" aria-label="More case studies">{"".join(pager)}</nav>
    </article>"""


# ---------------------------------------------------------------- page shell


def nav_html(items: list[dict], prefix: str) -> str:
    links = "".join(
        f'<a href="{esc(prefix + item["href"])}">{esc(item["label"])}</a>' for item in items
    )
    return f'<nav id="site-nav" class="nav" data-nav aria-label="Sections">{links}</nav>'


def snow_button_html(snow: dict | None) -> str:
    """Hidden until snow.js finds that today is inside the season."""
    if not snow:
        return ""
    for key in ("from", "to"):
        if not re.fullmatch(r"\d{2}-\d{2}", snow[key]):
            sys.exit(f"site.snow.{key} must be MM-DD.")
    return (
        '<button class="icon-btn snow-toggle" type="button" data-snow-toggle hidden '
        f'data-from="{esc(snow["from"])}" data-to="{esc(snow["to"])}" '
        'aria-label="Snow effect" aria-pressed="false">'
        '<svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true" fill="none" stroke="currentColor" '
        'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">'
        '<path d="M12 2.5v19M3.8 7.25l16.4 9.5M20.2 7.25L3.8 16.75M9.5 4.5L12 7l2.5-2.5M9.5 19.5L12 17l2.5 2.5"/>'
        "</svg></button>"
    )


def json_ld(data: dict) -> str:
    person = data["person"]
    skills = [item for group in data["skills"] for item in group["items"]]
    same_as = [person[key] for key in ("github", "linkedin", "leetcode", "hackerrank") if person.get(key)]
    same_as += [link["url"] for link in (data.get("channel") or {}).get("links", [])]
    payload = {
        "@context": "https://schema.org",
        "@type": "Person",
        "name": person["name"],
        "jobTitle": person["jobTitle"],
        "worksFor": {"@type": "Organization", "name": person["employer"]},
        "email": f"mailto:{person['email']}",
        "url": canonical_url(data),
        "address": {
            "@type": "PostalAddress",
            "addressLocality": "Pune",
            "addressCountry": "IN",
        },
        "sameAs": same_as,
        "alumniOf": {
            "@type": "CollegeOrUniversity",
            "name": data["education"][0]["school"],
        },
        "knowsAbout": skills,
    }
    if person.get("photo"):
        payload["image"] = person["photo"]
    return json.dumps(payload, ensure_ascii=False).replace("<", "\\u003c")


def shell(
    data: dict,
    *,
    body: str,
    title: str,
    description: str,
    path: str,
    prefix: str,
    drafts: bool,
    og_type: str = "website",
    ld: str | None = None,
) -> str:
    person = data["person"]
    site = data["site"]
    url = canonical_url(data) + path
    og_image = canonical_url(data) + site["ogImage"]
    home = prefix or "#top"
    robots = "noindex, nofollow" if drafts else "index, follow"
    banner = (
        '<p class="draft-banner">Draft build: TODO prompts are visible. Do not deploy this build.</p>'
        if drafts
        else ""
    )
    ld_html = f'<script type="application/ld+json">{ld}</script>' if ld else ""
    return f"""<!DOCTYPE html>
<html lang="{esc(site["language"])}" data-theme="dark">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="description" content="{esc(description)}">
  <meta name="keywords" content="{esc(site["keywords"])}">
  <meta name="author" content="{esc(person["name"])}">
  <meta name="robots" content="{robots}">
  <meta name="format-detection" content="telephone=no">
  <meta name="theme-color" content="{esc(site["themeColorDark"])}" data-light="{esc(site["themeColorLight"])}" data-dark="{esc(site["themeColorDark"])}">
  <meta name="color-scheme" content="dark light">
  <title>{esc(title)}</title>
  <link rel="canonical" href="{esc(url)}">
  <link rel="icon" href="{prefix}assets/favicon.svg" type="image/svg+xml">
  <link rel="apple-touch-icon" href="{prefix}assets/apple-touch.png">
  <meta property="og:type" content="{og_type}">
  <meta property="og:locale" content="{esc(site["locale"])}">
  <meta property="og:site_name" content="{esc(person["name"])}">
  <meta property="og:title" content="{esc(title)}">
  <meta property="og:description" content="{esc(description)}">
  <meta property="og:url" content="{esc(url)}">
  <meta property="og:image" content="{esc(og_image)}">
  <meta property="og:image:alt" content="{esc(site["ogImageAlt"])}">
  <meta name="twitter:card" content="summary_large_image">
  <meta name="twitter:title" content="{esc(title)}">
  <meta name="twitter:description" content="{esc(description)}">
  <meta name="twitter:image" content="{esc(og_image)}">
  <meta name="twitter:image:alt" content="{esc(site["ogImageAlt"])}">
  <link rel="preload" href="{prefix}assets/fonts/plex-600.woff2" as="font" type="font/woff2" crossorigin>
  <link rel="preload" href="{prefix}assets/fonts/plex-400.woff2" as="font" type="font/woff2" crossorigin>
  <link rel="stylesheet" href="{prefix}styles.css">
  {ld_html}
  <script>
    (function () {{
      try {{
        var theme = localStorage.getItem("theme-choice") === "light" ? "light" : "dark";
        document.documentElement.setAttribute("data-theme", theme);
        var meta = document.querySelector('meta[name="theme-color"]');
        if (meta) meta.setAttribute("content", theme === "dark" ? meta.getAttribute("data-dark") : meta.getAttribute("data-light"));
      }} catch (err) {{
        document.documentElement.setAttribute("data-theme", "dark");
      }}
    }})();
  </script>
</head>
<body>
  <a class="skip" href="#main">Skip to content</a>
  {banner}
  <noscript><p class="noscript">Theme and menu controls use JavaScript. The page content is all here.</p></noscript>
  <header class="site-header" id="top">
    <div class="wrap header-inner">
      <a class="brand" href="{esc(home)}">
        <span class="mark" aria-hidden="true">{esc(person["initials"])}</span>
        <span class="brand-name">{esc(person["name"])}</span>
      </a>
      <div class="header-tools">
        {nav_html(data["nav"], prefix)}
        {snow_button_html(site.get("snow"))}
        <button class="icon-btn" type="button" data-theme-toggle aria-label="Switch theme" aria-pressed="false">
          <svg class="icon-moon" viewBox="0 0 24 24" width="20" height="20" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M21 14.5A8.5 8.5 0 1 1 9.5 3 7 7 0 0 0 21 14.5z"/></svg>
          <svg class="icon-sun" viewBox="0 0 24 24" width="20" height="20" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><circle cx="12" cy="12" r="4"/><path d="M12 3v2M12 19v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M3 12h2M19 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></svg>
        </button>
        <button class="icon-btn menu-toggle" type="button" data-menu-toggle aria-expanded="false" aria-controls="site-nav" aria-label="Open menu">
          <svg class="icon-menu" viewBox="0 0 24 24" width="20" height="20" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><path d="M4 7h16M4 12h16M4 17h16"/></svg>
          <svg class="icon-close" viewBox="0 0 24 24" width="20" height="20" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><path d="M6 6l12 12M18 6L6 18"/></svg>
        </button>
      </div>
    </div>
  </header>
  <main id="main">{body}
  </main>
  <footer class="site-footer">
    <div class="wrap">
      <p>{esc(data["footer"])}</p>
      <p><a href="#top">Back to top</a></p>
    </div>
  </footer>
  <script src="{prefix}main.js"></script>
  {f'<script src="{prefix}snow.js" defer></script>' if site.get("snow") else ""}
</body>
</html>
"""


def canonical_url(data: dict) -> str:
    return data["site"]["url"].rstrip("/") + "/"


def write_robots(data: dict, paths: list[str]) -> None:
    url = canonical_url(data)
    (DIST / "robots.txt").write_text(
        "User-agent: *\nAllow: /\n\nSitemap: " + url + "sitemap.xml\n",
        encoding="utf-8",
    )
    entries = "".join(f"  <url>\n    <loc>{esc(url + p)}</loc>\n  </url>\n" for p in paths)
    (DIST / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        f"{entries}"
        "</urlset>\n",
        encoding="utf-8",
    )
    (DIST / ".nojekyll").write_text("", encoding="utf-8")


def generate_images(data: dict) -> None:
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        missing = [
            name
            for name in ("assets/og.png", "assets/apple-touch.png")
            if not (ROOT / name).exists()
        ]
        if missing:
            sys.exit("Pillow is not installed and these images are missing: " + ", ".join(missing))
        return

    def font(path: str, size: int):
        return ImageFont.truetype(path, size)

    serif_bold = "/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf"
    sans = "/usr/share/fonts/truetype/macos/Inter-Medium.ttf"
    sans_reg = "/usr/share/fonts/truetype/macos/Inter-Regular.ttf"
    if not Path(serif_bold).exists() or not Path(sans).exists():
        if not (ROOT / "assets" / "og.png").exists():
            sys.exit("System fonts for the social image are missing, and assets/og.png does not exist.")
        return

    person = data["person"]
    width, height = 1200, 630
    image = Image.new("RGB", (width, height), "#0c111c")
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, 16, height), fill="#f6c953")
    draw.text((80, 78), "GO BACKEND AND DISTRIBUTED SYSTEMS", font=font(sans, 20), fill="#f6c953")
    draw.text((80, 130), person["name"], font=font(serif_bold, 76), fill="#f3f4f7")
    draw.text((80, 240), person["positioning"], font=font(sans_reg, 32), fill="#aab3c5")
    draw.text((80, 292), person["eyebrow"], font=font(sans, 26), fill="#f3f4f7")
    draw.line((80, 360, 1120, 360), fill="#2a3347", width=2)
    highlights = [{"value": s["metric"], "label": s["metricLabel"]} for s in data["caseStudies"][:3]]
    x = 80
    for item in highlights:
        draw.text((x, 400), item["value"], font=font(serif_bold, 48), fill="#f6c953")
        label = item["label"]
        # wrap a long label onto two lines so cards stay inside the canvas
        words = label.split()
        line1: list[str] = []
        line2: list[str] = []
        label_font = font(sans_reg, 20)
        for word in words:
            trial = " ".join(line1 + [word])
            if draw.textlength(trial, font=label_font) < 300:
                line1.append(word)
            else:
                line2.append(word)
        if len(line2) == 1 and line1:
            line2.insert(0, line1.pop())
        draw.text((x, 464), " ".join(line1), font=font(sans_reg, 20), fill="#aab3c5")
        if line2:
            draw.text((x, 490), " ".join(line2), font=font(sans_reg, 20), fill="#aab3c5")
        x += 340
    parsed = urlparse(data["site"]["url"])
    public_path = (parsed.netloc + parsed.path).rstrip("/")
    draw.text((80, 568), public_path, font=font(sans, 20), fill="#8791a6")
    og_path = ROOT / "assets" / "og.png"
    image.save(og_path, "PNG", optimize=True)

    icon = Image.new("RGB", (180, 180), "#0c111c")
    idraw = ImageDraw.Draw(icon)
    idraw.rounded_rectangle((0, 0, 179, 179), radius=36, fill="#0c111c")
    mark = font(serif_bold, 58)
    box = idraw.textbbox((0, 0), person["initials"], font=mark)
    tw, th = box[2] - box[0], box[3] - box[1]
    idraw.text(((180 - tw) / 2, (180 - th) / 2 - 8), person["initials"], font=mark, fill="#f4f1ea")
    icon.save(ROOT / "assets" / "apple-touch.png", "PNG", optimize=True)


# ---------------------------------------------------------------- validation


def validate_page(data: dict, name: str, path: str, page: str, drafts: bool, errors: list[str]) -> None:
    for banned in BANNED_IN_HTML:
        if drafts and banned == "TODO":
            continue
        if banned in page:
            errors.append(f"{name} contains {banned!r}")
    if PHONE_DIGITS.search(page):
        errors.append(f"{name} contains a 10-digit number. Do not publish a phone number.")
    canonical = canonical_url(data) + path
    if f'rel="canonical" href="{esc(canonical)}"' not in page:
        errors.append(f"{name}: canonical URL is not {canonical}")
    if f'property="og:url" content="{esc(canonical)}"' not in page:
        errors.append(f"{name}: og:url is not {canonical}")
    if f'property="og:image" content="{esc(canonical_url(data) + data["site"]["ogImage"])}"' not in page:
        errors.append(f"{name}: og:image is not under the site URL")
    for token in ('href="/', 'src="/'):
        if token in page:
            errors.append(f"{name}: root-absolute path {token} found; use relative asset paths")


def validate(data: dict, pages: dict[str, tuple[str, str]], drafts: bool) -> None:
    errors: list[str] = []
    scan_strings(data, "", errors)
    for name, (path, page) in pages.items():
        validate_page(data, name, path, page, drafts, errors)
    combined = "\n".join(page for _, page in pages.values())
    for required in REQUIRED_IN_SITE + (data["person"]["email"],):
        if required not in combined:
            errors.append(f"site is missing {required!r}")
    home = pages["index.html"][1]
    for required in REQUIRED_ON_HOME:
        if required not in home:
            errors.append(f"home page is missing {required!r}")
    if errors:
        sys.exit("Build blocked:\n- " + "\n- ".join(errors))
    pdf = DIST / "assets" / "Ameet-Kumar-Rana-Resume.pdf"
    raw = pdf.read_bytes()
    # The source resume labels the number "Mobile :". Binary digit runs inside
    # the PDF are font and xref data, so only the label is checked here.
    if b"Mobile :" in raw or b"Mobile:" in raw:
        sys.exit("The resume PDF still has a mobile line. Remove the phone number before publishing.")


# ---------------------------------------------------------------- main


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--drafts", action="store_true", help="show TODO prompts inline; never deploy this build")
    args = parser.parse_args()
    drafts = args.drafts

    data = load()
    if DIST.exists():
        shutil.rmtree(DIST)
    DIST.mkdir(parents=True)
    generate_images(data)
    shutil.copytree(ROOT / "assets", DIST / "assets")
    shutil.copy(ROOT / "src" / "styles.css", DIST / "styles.css")
    shutil.copy(ROOT / "src" / "main.js", DIST / "main.js")
    shutil.copy(ROOT / "src" / "snow.js", DIST / "snow.js")

    site = data["site"]
    pages: dict[str, tuple[str, str]] = {}
    pages["index.html"] = (
        "",
        shell(
            data,
            body=home_body(data, drafts),
            title=site["title"],
            description=site["description"],
            path="",
            prefix="",
            drafts=drafts,
            ld=json_ld(data),
        ),
    )
    for index, study in enumerate(data["caseStudies"]):
        path = f"work/{study['id']}/"
        pages[path + "index.html"] = (
            path,
            shell(
                data,
                body=case_body(data, index, drafts),
                title=f"{study['title']} | Case study | {data['person']['name']}",
                description=study["summary"],
                path=path,
                prefix="../../",
                drafts=drafts,
                og_type="article",
            ),
        )
    for name, (_, page) in pages.items():
        target = DIST / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(page, encoding="utf-8")
    write_robots(data, [path for path, _ in pages.values()])
    validate(data, pages, drafts)

    print(f"Built {len(pages)} pages in {DIST}" + (" (DRAFTS: do not deploy)" if drafts else ""))
    print("Site-wide placeholders (not shown on the site):")
    for item in data.get("todos", []):
        print(f"- {item['field']}: {item['note']}")
    inline: list[tuple[str, str]] = []
    collect_todos(data, "", inline)
    print(f"Inline prompts for Ameet: {len(inline)} (see them with python3 build.py --drafts)")


if __name__ == "__main__":
    main()
