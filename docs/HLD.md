# Ground Floor: High-Level Design (v1)

Status: v1, December 2026. This describes what is built; section 14 lists what is still uncertain.

## 1. Purpose

Ground Floor is a daily reader for robotics and deep tech. It answers two questions:

1. **Who just launched?** Shown with the founder's own post or video.
2. **Who left an early signal?** Shown with the public clue. Finding no announcement does not prove there was none.

It is not a growth leaderboard and not a general news feed.

### Goals
- Surface a new company within days of its launch, and sometimes before it.
- Show evidence for every item: a source link, and the clue that found it.
- Run daily without a laptop, at no extra cost by default.
- Keep publishing when any one source, or the Claude agent, fails.

### Non-goals for v1
- Searching profiles for the word "stealth".
- Any automation inside a logged-in LinkedIn or X account.
- Theme detection, portfolio tracking, question answering, prediction tracking (v2).

## 2. System overview

```mermaid
flowchart LR
  subgraph Sources
    A[Launch-video directories]
    B[Hugging Face]
    C[arXiv]
    D[YC, Hacker News, Bluesky]
    E[US Form D filings]
    F[Funding news feeds]
  end
  subgraph GitHub
    COL[Collector]
    PUB[Publisher]
    DATA[(data branch)]
    INBOX[/claude/findings branch/]
    PAGE[Public page]
    MAIL[GitHub issue, sent as email]
  end
  AGENT[Claude scheduled agent]
  WEB[Open web search]
  OWNER[Owner sends a link]

  A & B & C & D & E & F --> COL --> DATA
  DATA --> AGENT
  WEB --> AGENT --> INBOX --> PUB
  OWNER --> PUB
  DATA --> PUB
  PUB --> DATA
  PUB --> PAGE
  PUB --> MAIL
```

| Part | Runs on | Job |
|---|---|---|
| Collector | GitHub Actions (GitHub's free job scheduler) | Reads the fixed sources with plain code. Same input, same output. |
| Claude agent | Claude scheduled cloud task | Searches the open web, judges what is a real launch, writes one-line summaries. |
| Publisher | GitHub Actions | Validates, merges, orders, builds the page, sends the digest. |
| Page | GitHub Pages (free static hosting) | Plain HTML with a small script for filters. No server. |

**Main design rule:** plain code collects and publishes; Claude only searches and judges. If Claude does not run, the page still updates, with fewer finds and plainer text.

## 3. Daily sequence

```mermaid
sequenceDiagram
  participant C as Collector
  participant D as data branch
  participant A as Claude agent
  participant P as Publisher
  C->>D: 06:45 IST, new signals and source health
  A->>D: 07:30 IST, reads today's signals and known companies
  A->>A: searches the web, checks each candidate
  A->>P: pushes one findings file on a claude/ branch
  P->>P: 08:47 and 11:17 IST: validate, merge, order
  P->>D: saves cards and run log
  P-->>P: deploys page, posts daily note
```

The Publisher runs twice in case Claude is late. Re-running a day gives the same result and sends no second email.

It is not triggered by Claude's push, although that would be faster. GitHub runs the workflow file from the branch that was pushed, so a web page that tricked Claude could have run its own code with write access.

## 4. Sources

| Source | What it gives | Section | Known limit |
|---|---|---|---|
| launchvideo.com, doomers.ai | X launch posts, videos, dates | Just launched | Can lag by days; run by marketing agencies, so coverage is their choice |
| Claude web search | Founder posts, launch pages, press | Just launched | Can miss launches; varies between runs |
| Hacker News | "Show HN" launches | Just launched | Mostly software |
| Bluesky | Posts reporting that a named company left stealth | Just launched | Mostly newsletters and bots, not founders |
| YC directory | New companies | Just launched | No founder names |
| Hugging Face | Robotics uploads from organisations opened in the last 18 months | About to launch | Many are students or tests, which are filtered by name |
| GitHub | New organisations about robots with their own, recently registered website | Early signals | Mostly clubs and blogs, so none is shown until Claude has checked it |
| Hacker News hiring thread | Robotics posts that say they are early stage | Early signals | Few posts a month; same check |
| US Form D filings | New private fundraises | About to launch | Name, date and place only; US only |
| arXiv, Hugging Face Papers | New robotics papers, linked code | Papers to watch | Company names often missing |
| Entrackr, TechCrunch | Funding rounds | Raised | Shown as published, with a link |
| Owner's links | Anything seen while scrolling | Any | Manual |

Every source is an adapter: a small module with one `fetch()` function that returns signals. Adding a source means one module and one settings entry.

**Left out:** Inc42 (terms ban automated access), YourStory (terms could not be read), Google News feeds (personal feed readers only), and X's paid API (possible later as an adapter).

## 5. Data model

Records are JSON Lines files (one JSON record per line) on a `data` branch, so history is public and can be compared day to day.

| Record | Meaning | Key fields |
|---|---|---|
| **Signal** | One observation from one source; never edited | id, source, url, title, published_at, first_seen_at, raw identifiers |
| **Company** | Signals that refer to the same company | id, names, website, X, Hugging Face and GitHub accounts, country, link confidence |
| **Person** | A founder or author, public professional details only | id, name, role, company ids, source urls |
| **Card** | What the reader sees | company id, section, date, summary, clue, reasons, evidence urls, status |
| **Round** | One funding round | company, amount, type, lead, sector, date, url |
| **Run** | Health of one run | start, end, per-source status, counts, errors |

`published_at` and `first_seen_at` are always separate, so the page never implies we knew earlier than we did.

## 6. Processing

### 6.1 Matching signals to one company
- **Confirmed:** they share a strong identifier, such as website, X account, Hugging Face or GitHub organisation, or arXiv ID.
- **Inferred:** same normalised name plus one supporting fact, such as city or founder. Labelled "probably the same".
- **Name only:** never merged.

### 6.2 Is it a new company?
Launch directories also list feature updates from large firms. A company counts as new with one strong clue or two weak ones.

- **Strong:** seed stage or earlier; a recent YC batch; reported leaving stealth; website registered in the last 24 months; Hugging Face account opened in the last 18 months; a first fundraising filing.
- **Weak:** a launch account under 10,000 followers; a post that introduces the company.
- **Ruled out regardless:** more than two launches on record, Series B or later, over 60,000 followers, a listed large company, a university, or dismissed by Claude with a reason.

These limits are starting guesses. The scorecard (section 10) is used to adjust them.

### 6.3 Order
1. Newest day first.
2. Then proof: one point each for a working demo, code, a paper, a filing or round, and a second independent source.
3. Then fit with the configured topics.

View counts are shown but never scored, because low-view launches are the ones others miss. India is a tag and a filter, not a boost. Each card's "why it's here" line is generated from these same values.

## 7. The Claude agent

**Input:** today's signals, known companies, topics, and a prompt stored in the repo.

**Steps**
1. Search with several phrasings per topic, and rotate them daily.
2. Drop companies already known, large firms and reposts.
3. Open the evidence. Record company, date, founders and what it does.
4. Write one plain line on what it does and one on why it matters.
5. Push a single findings file.

**Agent output is treated as untrusted.** The agent reads web pages, and a page could contain text that tries to steer it. So:
- The Publisher reads only the findings file. It never merges the agent's branch or runs anything from it.
- The file must match a strict schema. Text is escaped and length-limited.
- Each evidence link must open and mention the company. X links are checked with X's public embed lookup. LinkedIn links need a second source or are marked "link not checked".
- Rejected items are logged with the reason.
- The task gets no connectors such as email. They are included by default and must be removed at setup.

## 8. What the reader sees

- **Domains:** the first screen names five domains. Robotics is live, with tabs for launches, rounds, early signals and papers. Enterprise AI, Semiconductors, Defence and Space say "Coming soon". Chip, defence and space companies are already collected and appear in the digests. `sectors` in the settings turns a domain on.
- **Rows:** every tab uses one compact row: date, name, one plain sentence, money or place. A launch opens in place for the details.
- **Filter:** India only.
- **Fresh files:** style and script addresses carry a version, so a browser never pairs a new page with an old style file.
- **Card:** name, what it does, video or post, people, clue, reason, sources, dates.
- **Videos:** a still image that loads the X post only when clicked. This keeps the page fast and avoids loading X's scripts for every visitor.
- **Footer pages:** source health, scorecard, past digests.
- **Email:** a daily note as a comment on a GitHub issue and a weekly digest as a new issue. GitHub emails both to the owner, so no mail password is stored. Published digests are never edited.
- **Owner's links:** opened as a GitHub issue from a phone. Only issues opened by the repo owner are processed.

## 9. Reliability, security and conduct

| Concern | Design |
|---|---|
| A source fails | Timeout, two retries, then skip. Others continue; the page shows its last good date. |
| The agent fails | The page publishes from collector data and says so. |
| Bad data | Schema checks at every boundary. An unknown field shows "not stated". |
| Two jobs writing at once | Only one data-writing job may run at a time. |
| Secrets | None needed in v1 beyond GitHub's built-in job token. |
| Source rules | Public endpoints only, a named user agent, rate limits, and visible credit to directories. |
| People | Public professional information only, no contact details, and a removal request link. |
| Naming | No investor's name or branding. Tracked investors are only a setting. |

## 10. Testing and the scorecard

- **Unit tests:** parsers, matching, the new-company test, ordering and validation, run against saved real responses.
- **Safety tests:** findings files with bad links, oversized text, HTML and embedded instructions must be rejected or made harmless.
- **End-to-end test:** a full offline run from saved responses to a finished page.
- **Scorecard:** about 11 known launches, including April Robotics (26 Nov 2026).
  - *Replay:* could our sources find it today without its name? This does not prove we would have found it on time.
  - *Live:* for launches after go-live, the days between launch and first sight.
  - The two are reported separately, misses included.

## 11. Choices and trade-offs

| Choice | Instead of | Gain | Cost |
|---|---|---|---|
| Launch evidence | "Stealth" keyword search | Finds companies with something to show | Misses those that stay silent |
| Newest first | Growth ranking | Useful from day one | Doesn't show what lasts |
| Claude for search and judgement only | Claude running everything | Page survives a bad run; output can be checked | Two systems to connect |
| Files in git | A database | Free, open to inspection | Won't suit very large data |
| Static page | A web app | Nothing to keep running | No accounts or live queries |
| Public directories | Scraping X or LinkedIn | Stable and within the rules | Dependent on others' coverage and speed |

## 12. Repository layout

```
config/settings.yaml     topics, sources, tracked investors, India markers
src/dayzero/sources/     one adapter per source
src/dayzero/             models, matching, newness, ordering, validation, publishing
agent/PROMPT.md          instructions for the Claude task
site/                    page templates, styles, filter script
tests/                   tests and saved responses
scorecard/launches.yaml  known launches used for testing
.github/workflows/       collect, publish, test
docs/HLD.md              this document
```

Stack: Python 3.12, `httpx`, `pydantic`, `jinja2`, `pytest`, managed with `uv`.

## 13. Build order

| Step | Contents | Finished when |
|---|---|---|
| 1 | Models, settings, collector, data branch | A scheduled run saves real signals from every enabled source |
| 2 | Matching, new-company test, ordering, page | The live page shows real cards with reasons |
| 3 | Claude agent, validation, owner links | A findings file is checked and appears on the page |
| 4 | Digest, money section, scorecard | An email arrives and the scorecard is published |
| 5 | README, final tests, manual check of every card | Tests pass and every card's link has been opened |

## 14. Open risks

1. **Claude's scheduled tasks are in preview**, and web search inside one is untested here. Fallback: the Claude API's web search, at $10 per 1,000 searches plus model usage.
2. **Directories may lag or change.** Hugging Face, YC, filings and web search do not depend on them.
3. **Early signals can be wrong.** The section says we found no announcement, not that there was none. Each company is checked daily by name against launchvideo.com and doomers.ai, at any launch date.
4. **Little history at first.** "New" is only as good as the first day's baseline, so items from that run are marked as such.

## 15. Room for v2

Signals are never overwritten, so theme detection, portfolio tracking, question answering and prediction tracking can be added later as readers of the same data.
