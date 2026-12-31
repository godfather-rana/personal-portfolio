# Ameet Kumar Rana

Personal site for Ameet Kumar Rana, a Go backend and distributed systems engineer. It is a static page: one HTML file, one stylesheet, and a small script for the theme and the mobile menu. There is no server to run in production.

All public copy lives in [`content.json`](content.json). The layout does not need to change to add a project.

## Edit the content

1. Open `content.json`.
2. Change the text you want. Keep claims limited to what is true. The build rejects an em dash, an en dash, a phone number, and the word TODO in rendered fields. Notes for yourself go under a `todo` key, which is never rendered.
3. Rebuild:

```bash
python3 build.py
```

4. Preview the `dist/` folder:

```bash
python3 -m http.server 47321 --directory dist
```

Open `http://127.0.0.1:47321`.

`dist/` is generated. Do not edit it by hand. The next build overwrites it.

### Pages

- `index.html`: hero with the channel card, work, side project, videos, writing (once there is a post), experience, skills, about (with education), contact.
- `work/<id>/index.html`: one page per entry in `caseStudies`. Each has Problem, Constraints, Architecture (an inline SVG diagram generated from `diagram`), Key decisions and trade-offs, Failure modes, and Results.

### Add or edit a case study

Each entry in `caseStudies` has a card (`title`, `context`, `metric`, `metricLabel`, `summary`, `facts`) and `sections`. A section can hold any of:

```json
{
  "id": "failures",
  "title": "Failure modes, throttling and retries",
  "paragraphs": ["..."],
  "items": ["..."],
  "decisions": [{"title": "...", "body": "..."}],
  "stats": [{"value": "6M+", "label": "job requests"}],
  "diagram": {"title": "...", "desc": "...", "nodes": [{"label": "...", "sub": "...", "kind": "svc|ext|data"}], "side": [{"at": 1, "label": "...", "edge": "calls", "both": true}]},
  "caption": "...",
  "todo": ["Question for Ameet"]
}
```

A section with nothing but `todo` is left off the live page. `todo` is never rendered in a normal build.

### Drafts build: see the TODO prompts in place

```bash
python3 build.py --drafts
```

This shows every `todo` as a yellow callout and marks pages `noindex`. Never deploy it. Run `python3 build.py` again before you push.

### Side projects and writing

`sideProjects` renders as cards. An empty `links` list shows `status` instead (for example, a private repository). `writing.posts` takes `{"title", "date", "url", "summary"}`; with no posts the section and its menu link are hidden, and they return when you add one.

### Videos

`channel` drives the card beside the hero and the Videos section. Put newer videos at the top of `channel.videos` (`pattern`, `title`, `url`) and keep two or three. `cells` draws the number blocks from the video and `mark` lists the positions to colour yellow, counting from 0. `walls` draws the rain water picture instead. `channel.feature` is the large system design video. `channel.demo` is the "Move the zeroes" button in the hero card.

### Theme

The site opens in dark mode. A visitor's choice is saved only when they use the theme button.

### Winter snow

`site.snow` sets the season (`from` and `to`, as MM-DD). Inside it, `src/snow.js` draws falling snow and shows an on/off button in the header; outside it, neither appears. Snow starts off for visitors who prefer reduced motion or use data saver. The number of flakes follows the screen size; lower `AREA` in `src/snow.js` for heavier snow. Remove `site.snow` to drop the feature.

### Add a photo

The resume has no photo, so the header uses initials. To show a portrait, put an image in `assets/` and set:

```json
"photo": "assets/portrait.jpg",
"photoAlt": "Portrait of Ameet Kumar Rana"
```

Then rebuild. `photo: null` keeps the initials.

### Resume PDF

The downloadable file is `assets/Ameet-Kumar-Rana-Resume.pdf`. The mobile number has been removed from that file. If you replace it, remove the phone number before publishing.

### What is intentionally unfinished

`todos` in `content.json` is the list of placeholders. Those notes are not rendered. See the end of this file.

## Deploy to GitHub Pages

The repository is [godfather-rana/personal-portfolio](https://github.com/godfather-rana/personal-portfolio). GitHub Pages serves a project site from a subpath, not the user-site root:

`https://ameet-rana.vercel.app/`

1. Push the `main` branch to that repository.
2. In the repository, open Settings, then Pages. Under Build and deployment, set Source to GitHub Actions.
3. The workflow in `.github/workflows/pages.yml` runs `python3 build.py` and deploys the `dist/` folder.
4. After the first green run, the site is at `https://ameet-rana.vercel.app/`.

`site.url` in `content.json` is that address. The build writes it into the canonical link, Open Graph tags, JSON-LD, and `sitemap.xml`. Stylesheets, scripts, fonts, the resume, and images use relative paths (`styles.css`, `assets/...`), so they load under `/personal-portfolio/` and also when you open `dist/` on its own for a local preview. Do not switch those to root paths such as `/styles.css`. Those would skip the project folder and 404 on GitHub Pages.

## Layout

| File | Role |
| --- | --- |
| `content.json` | All copy, links, case studies, side projects, writing, skills, and placeholders |
| `build.py` | Writes `dist/` and checks the page for banned text |
| `src/styles.css` | Layout, light theme, dark theme |
| `src/main.js` | Theme toggle and mobile menu |
| `src/snow.js` | Seasonal snow and its toggle |
| `assets/` | Resume, fonts, favicon, social image |

IBM Plex Sans is included under the SIL Open Font License. The license text is in `assets/fonts/`.

## Placeholders

These are missing on purpose. They are listed in `content.json` under `todos` and are not shown to visitors.

- **Photo.** No portrait was on the resume. Set `person.photo` when you have one.
- **Case-study depth.** Every case study has `todo` prompts (constraints, failure modes, retries, trade-offs). Run `python3 build.py --drafts` to see them.
- **KarnaBaan.ai link.** The repository is private. Add `sideProjects[0].links` when it is public.
- **Writing.** No posts yet.
- **Phone number.** The mobile number is on the resume and is left out of the site and out of the downloadable PDF. Do not add it.
