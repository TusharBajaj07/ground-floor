# Ground Floor

New startups in enterprise AI and deep tech: who launched and who raised, updated every morning. This is a robotics-first prototype: Robotics is live, and enterprise AI, semiconductors, defence and space come next.

**Live page: https://groundfloor-daily.netlify.app/**

## Why

By the time a new company reaches the funding news, everyone has seen it. The first public trace is usually smaller: a founder's launch video, a dataset uploaded from a new account, a fundraising filing. Ground Floor reads those places every morning and puts them on one page.

Launches are not ranked. The newest day comes first, and view counts never affect the order, because the launches worth finding are the ones few people saw.

## What's on the page

- **Just launched:** new companies, with the founder's own post where there is one.
- **Raised:** recent rounds, with amount and lead investor when stated.
- **Early signals:** young teams spotted from a small public clue (robot data, a fundraise filing, a new GitHub account, a hiring post), with no launch announcement that we found. None is shown until Claude has checked it. Each is checked daily by name against two launch directories, but some may already be selling.
- **Papers:** the robotics papers most voted for on Hugging Face's daily paper list, this week or this month.

A switch shows this week or this month, with a one-line summary: how many launches and rounds, the biggest round and the most-voted paper.

Every item links to its evidence and says why it's there.

## How it works

```
 06:45  code reads 13 public sources            -> data branch
 07:30  Claude searches the web for what they missed
        and writes one-line descriptions        -> one JSON file
 08:47  code checks that file, builds the page  -> GitHub Pages, email note
```

Times are for India. Plain code collects and publishes; Claude only searches and judges. If Claude doesn't run, the page still updates and says so.

Claude reads web pages, and a page can try to give it orders. So its output is treated as untrusted: the publisher takes one data file, checks it against a strict format, opens every evidence link, and rejects any item whose links don't name the company.

The full design is in [docs/HLD.md](docs/HLD.md).

## Does it work?

There is a [scorecard](https://groundfloor-daily.netlify.app/method.html) of 11 launches we heard about elsewhere. On 22 December 2026, 5 of them could be found in our sources without searching by name. The misses are listed too. This measures coverage, not speed; the page also tracks days from launch to first sight for everything found since it went live.

## Run it yourself

You need [uv](https://docs.astral.sh/uv/). No keys or accounts.

```
git clone https://github.com/TusharBajaj07/ground-floor && cd ground-floor
uv sync
uv run dayzero collect
uv run dayzero publish --out public
open public/index.html
```

Tests: `uv run pytest`. Topics, sources and tracked investors are in `config/settings.yaml`.

To run it daily on a fork: turn on GitHub Pages with "GitHub Actions" as the source, then run the Daily workflow. For the web search step, schedule a Claude cloud task on the repository with the prompt "Follow agent/PROMPT.md", and remove all its connectors.

Spotted something while scrolling? Open an issue titled "Add" with the link. Only the repository owner's issues are processed.

## Choices and trade-offs

| Choice | Instead of | Cost |
|---|---|---|
| Look for launches: posts, videos, uploads, filings | Searching profiles for "stealth" | Misses companies that stay silent |
| Never touch LinkedIn or X while logged in | Scraping them | Depends on directories and web search to see those posts |
| Newest first | Ranking by growth | Doesn't show what lasts |
| Rules that explain themselves | A model's score | Thresholds are hand-tuned guesses |
| Papers ranked by readers' votes on Hugging Face | Claude picking the best | Favours papers that got attention, and papers only on arXiv are never ranked |
| Files in git | A database | Won't suit very large data |

## Known limits

- The launch directories choose what they list, and can be days late.
- "Looks new" is inferred. Established companies with small accounts can slip through until Claude rules them out.
- India coverage is thinner than the US, because most of the structured sources are American.

## Credits

Launch listings from [launchvideo.com](https://www.launchvideo.com) and [doomers.ai](https://doomers.ai). Also Y Combinator (via [yc-oss](https://github.com/yc-oss/api)), Hacker News, Bluesky, Hugging Face, SEC EDGAR, arXiv, Entrackr and TechCrunch. arXiv is not affiliated with this project. The font is a trimmed, renamed copy of Mona Sans, under the SIL Open Font License (`site/static/OFL-*.txt`).

If you're listed and would rather not be, [open an issue](https://github.com/TusharBajaj07/ground-floor/issues/new).

MIT licence.
