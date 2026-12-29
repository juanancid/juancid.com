# Walking the Stack

The source of **[juancid.com](https://juancid.com/)**: every post since February 2022, the pages, the images they use, and the scripts that build and check the site. Plain Markdown in, static HTML out, nothing else in between.

```
  73 posts · 2 pages · 2022 → today · Spanish
  1 static site generator, pinned · 0 npm packages · 0 cookies
  150 URLs from the WordPress years, every one of them still answering
```

## How a post reaches the web

```mermaid
flowchart LR
    A["Markdown<br/>content/posts/"] --> B["Branch<br/>and its preview"]
    B --> C["Merge into main,<br/>on this machine"]
    C --> D{"tools/publish.sh<br/>build + checks"}
    D -- "fails" --> A
    D -- "ok" --> E["Push"]
    E --> F(("The site"))
```

What a reader can see goes through a branch and its preview first; the rest goes straight to `main`. Either way `publish.sh` builds the exact commit from a clean copy before pushing it, then waits until the site serves it: `/version.txt` says which commit that is. History is never rewritten: `main` accepts no force push and no deletion. Only text ready to be read enters this repository; drafts live elsewhere until they are.

## Build it

Hugo **v0.170.1**, the standard edition, pinned on purpose and upgraded on purpose. One script is the build, here and on the host: it downloads that release into `bin/` (ignored by git) if it is not there, verifies it against the release's checksum, builds into `public/` and runs the checks.

```sh
sh tools/build.sh                        # the build, checks included
bin/hugo server                          # preview at http://localhost:1313
```

`check_site.py` fails the build when:

- a URL listed in [`legacy-urls.txt`](legacy-urls.txt) no longer resolves: links shared since 2022 keep working;
- a draft is anywhere in `content/`;
- any local link, image or stylesheet in the built pages does not resolve.

## What lives where

| Path | What it holds |
|---|---|
| `content/posts/` | One Markdown file per post, front matter included |
| `content/*.md` | The page about the author and how to reach him, in Spanish and in English |
| `content/categories/`, `content/tags/` | Taxonomy pages, served at `/category/…` and `/tag/…` |
| `assets/wp-content/uploads/` | The images as originals, served at the paths WordPress gave them; readers get WebP at their screen's width |
| `layouts/`, `assets/css/` | The theme, written by hand, no theme module: `base.css` is what any theme needs, `theme.css` is the look, the archive as layers, one colour per year for good, the rule in `layouts/_partials/layer.html` |
| `static/` | `_headers`, the favicon, the picture for shared links, the font files (Archivo, SIL Open Font License, cut to Latin); `_redirects` is generated from every page's old addresses |
| `hugo.toml` | Site configuration and the permalink scheme |
| `legacy-urls.txt` | Every URL the WordPress site served, checked on every build |
| `tools/` | The scripts below |

## The tools

| Script | When it runs | What it does |
|---|---|---|
| [`build.sh`](tools/build.sh) | Every build | The pinned Hugo, checksum verified, then the build and the checks |
| [`publish.sh`](tools/publish.sh) | To publish `main` | Builds the commit from a clean copy, pushes it, waits until the site serves it |
| [`check_site.py`](tools/check_site.py) | Every build | Legacy URLs resolve, no drafts, no broken local link or image |
| [`check_theme.py`](tools/check_theme.py) | By hand, after a change of theme | Opens the site in a headless Chromium at four widths, light and dark: sideways scroll, contrast, tap size, images, fonts |
| [`import_wxr.py`](tools/import_wxr.py) | Once, at the migration | WordPress export (WXR) → Markdown, taking only published posts and the media they use |
| [`check_parity.py`](tools/check_parity.py) | Once, at the migration | Every post's visible text identical to the WordPress original, every URL and image present |

## From WordPress

The blog ran on WordPress.com from 2022 to 2026. The move kept what readers rely on: every post's permalink, every category and tag archive, every image URL. One post with a numeric slug took its title's slug, and its old address redirects. Comments did not come along.

## Rights

No license is granted. The text and the images are © Juanan Cid, all rights reserved; the code in `tools/` and `layouts/` is there to be read. Quoting with a link is always welcome.
