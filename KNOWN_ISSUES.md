# Known issues

Defects and limitations that are true today. Each has a reproduction. Eval cases listed here
stay in the suite and stay failing; the deterministic gate names them explicitly, so any
undeclared failure breaks the build and a fix here also breaks it until this file and
`KNOWN_DETERMINISTIC_FAILURES` are updated together.

Some of them fail only some of the time, because temperature 0.0 makes decoding greedy
without making a hosted provider reproducible. Those cases declare a pass-rate band and are
run several times, and the gate checks the measured rate against the band. Scoring them once
would report the sample rather than the defect, which is exactly how g004 briefly appeared
to be fixed. Never close one of these on a single run.

One eval case currently fails and is declared: issue 7. Two others were closed in December
2026 after the move to `openai/gpt-oss-120b`; see "Resolved" at the end.

## 1. Single corpus, single institution

The system indexes one source, `ask.uwindsor.ca`, 556 articles. Retrieval, prompts, the
refusal threshold and the eval set are all tuned to it. The threshold in particular is
specific to this corpus and this embedding model and does not transfer.

## 2. No multi-hop support

Every case in the golden set is answerable from a single article. A question needing two
articles combined is not handled, and the suite does not currently contain a case that
proves the failure.

## 3. Superseded articles are not detected

The corpus has no notion of an article replacing another. Ingestion reconciles deletions
against the sitemap, so an unpublished article is removed, but two live articles covering
the same ground are both indexed and both retrievable. The answer now says so when two
retrieved articles disagree (see resolved issue A), which makes the conflict visible but
does not decide which article is right.

## 4. The weekly refresh has never caught a real change

`.github/workflows/refresh.yml` runs weekly and was verified end to end against a live
scrape, but the corpus has not changed since it was built. From November 2026 every
scheduled run aborted before the ingest because ask.uwindsor.ca answered the runner with
429s and the scraper counted each one as a lost page. It now backs off and retries; the
first scheduled run after that change is the one to check. The path where an article's
content actually changes, gets re-embedded and replaces the old vectors has been exercised
only by the initial ingest, not by a scheduled run.

## 5. Judge-tier metrics have no interval below the aggregate

`evals/report.py` reports Wilson intervals per category, but the judge tier scores far fewer
cases than the deterministic tier, so several per-category judge intervals span most of the
range. They are shown rather than hidden, but they support very little.

## 6. The Supabase pooler drops a connection mid-eval

A full eval run died partway through with `asyncpg.exceptions.ConnectionDoesNotExistError`
raised from a query against the Supabase connection pooler. Rerunning the same command
immediately afterwards completed normally, with no configuration change in between.

It has not been investigated. Nothing here says what causes it, how often it happens, or
whether it correlates with run length, concurrency or idle time, because none of that has
been measured. There is no reliable reproduction: the run that failed and the run that
succeeded were the same command.

```bash
cd backend
uv run python -m winchat_api.evals.run --json eval-report.json
```

The consequence is specific. The eval gate runs unattended in CI, and a run that dies this
way exits non-zero and reads as a quality regression rather than an infrastructure blip.
Anyone acting on a red eval job should confirm the failure is a scored case before treating
it as one. A single retry is not a fix and has not been added, because retrying an
undiagnosed connection fault would hide the frequency that would tell us what it is.

## 7. "Applied to graduate" is read as a graduate-program application (eval case `g008`)

Question: "I applied to graduate but changed my mind. How do I cancel it?" At UWindsor
"apply to graduate" means applying for graduation, and article 308, which covers cancelling
that application and gives a number to call, is retrieved first. The model reads
"graduate" as a noun instead, answers with the steps from the article on withdrawing an
admission application, and drops the phone number. Failed all 4 runs on
`openai/gpt-oss-120b`, including after two prompt rules aimed at it: one telling the model
to answer the reading the top-ranked source covers, one forbidding it from applying a
source's steps to a situation the source does not describe.

Retrieval is right and the answer is wrong, so this is a generation defect. The next
candidate fix is institutional vocabulary in the prompt (this corpus's meaning of "apply to
graduate"), which has to be weighed against making the prompt corpus-specific.

## Resolved

### A. The corpus contradicts itself on graduate document deadlines (eval case `g004`)

`a_id 594` gives April 1 for a winter start and `a_id 604` gives March 1. Nothing could
establish which is current, so the fix is a policy rather than a choice: each source in the
context carries its last-modified date, and the prompt requires the answer to give both
values with their citations, say the articles disagree, and point to the office that can
confirm. Against `openai/gpt-oss-120b` this passed 10 of 10 runs in each of two separate
eval runs. The contradiction in the corpus itself is unchanged and is tracked as issue 3.

### B. Procedural answers dropped named UI elements (eval case `g005`)

The answer said "Class Search and Enroll tab" where article 49 says "click on the **Manage
Classes** tile". A prompt rule now requires button, tile and page names to be kept exactly
as written. It passed on every run since.
