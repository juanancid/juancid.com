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
    A["Markdown<br/>content/posts/"] --> B["Branch +<br/>pull request"]
    B --> C["hugo<br/>build"]
    C --> D{"tools/check_site.py"}
    D -- "fails" --> B
    D -- "ok" --> E["Merge<br/>into main"]
    E --> F(("juancid.com"))
```

`main` is protected: nothing lands on it without a pull request, and every merge is a deliberate yes. Only text ready to be read enters this repository; drafts live elsewhere until they are.

## Build it

Hugo **v0.170.1**, the standard edition, pinned on purpose and upgraded on purpose. Download it from the [release page](https://github.com/gohugoio/hugo/releases/tag/v0.170.1), verify it against that release's `hugo_0.170.1_checksums.txt`, and drop the binary in `bin/` (ignored by git).

```sh
bin/hugo server                          # preview at http://localhost:1313
bin/hugo --cleanDestinationDir           # build into public/
python3 -I tools/check_site.py           # the checks every build must pass
```

`check_site.py` fails the build when:

- a URL listed in [`legacy-urls.txt`](legacy-urls.txt) no longer resolves: links shared since 2022 keep working;
- a draft is anywhere in `content/`.

## What lives where

| Path | What it holds |
|---|---|
| `content/posts/` | One Markdown file per post, front matter included |
| `content/*.md` | The pages: about, contact |
| `content/categories/`, `content/tags/` | Taxonomy pages, served at `/category/…` and `/tag/…` |
| `static/wp-content/uploads/` | The images, at the paths WordPress gave them |
| `layouts/` | The theme, written by hand, no theme module |
| `hugo.toml` | Site configuration and the permalink scheme |
| `legacy-urls.txt` | Every URL the WordPress site served, checked on every build |
| `tools/` | The scripts below |

## The tools

| Script | When it runs | What it does |
|---|---|---|
| [`check_site.py`](tools/check_site.py) | Every build | Legacy URLs resolve, no drafts |
| [`import_wxr.py`](tools/import_wxr.py) | Once, at the migration | WordPress export (WXR) → Markdown, taking only published posts and the media they use |
| [`check_parity.py`](tools/check_parity.py) | Once, at the migration | Every post's visible text identical to the WordPress original, every URL and image present |

## From WordPress

The blog ran on WordPress.com from 2022 to 2026. The move kept what readers rely on: every post's permalink, every category and tag archive, every image URL. One post with a numeric slug took its title's slug, and its old address redirects. Comments did not come along.

## Rights

No license is granted. The text and the images are © Juanan Cid, all rights reserved; the code in `tools/` and `layouts/` is there to be read. Quoting with a link is always welcome.
