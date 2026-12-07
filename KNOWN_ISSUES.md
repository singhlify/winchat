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

No eval case currently fails. Three were declared here and closed in December 2026 after
the move to `openai/gpt-oss-120b`; see "Resolved" at the end.

## 1. Single corpus, single institution

The system indexes one source, `ask.uwindsor.ca`, 556 articles. Retrieval, prompts, the
refusal threshold and the eval set are all tuned to it. The threshold in particular is
specific to this corpus and this embedding model and does not transfer.

## 2. No multi-hop support

Every case in the golden set is answerable from a single article. A question needing two
articles combined is not handled, and the suite does not currently contain a case that
proves the failure.

Status (2026-12-07): open. A fair multi-hop case needs two related articles read end to end
and an expected answer written from both, and the December fixes were made without read
access to the corpus outside CI. The next step is to add three two-article cases (for
example, a deadline from one article and the procedure it applies to from another) and run
them. Only if they fail is query decomposition worth building: split the question into
sub-questions, retrieve for each, and merge the results inside the six-source budget.

## 3. Superseded articles are not detected

The corpus has no notion of an article replacing another. Ingestion reconciles deletions
against the sitemap, so an unpublished article is removed, but two live articles covering
the same ground are both indexed and both retrievable. The answer now says so when two
retrieved articles disagree (see resolved issue A), which makes the conflict visible but
does not decide which article is right.

## 4. Judge-tier metrics have no interval below the aggregate

`evals/report.py` reports Wilson intervals per category, but the judge tier scores far fewer
cases than the deterministic tier, so several per-category judge intervals span most of the
range. They are shown rather than hidden, but they support very little.

Status (2026-12-07): open, and bounded by cost rather than code. The fix is more judged
cases, written from the corpus like the existing ones. Each costs two judge calls, roughly
3,800 judge tokens, and Groq's free tier allows the judge 200,000 tokens a day, so about 50
cases is the most a once-a-day full run can carry. At 50 cases a perfect score has a 95%
Wilson lower bound of 92.9%, against 87.1% at today's 26.

## 5. The Supabase pooler drops a connection mid-eval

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

Measured since: 0 occurrences in 8 completed eval runs and 2 corpus refreshes between
2026-12-02 and 2026-12-07. Still undiagnosed; the count is kept here so a recurrence can be
weighed against it.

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

### C. "Applied to graduate" was read as a graduate-program application (eval case `g008`)

At UWindsor "apply to graduate" means applying to receive a degree. Article 308, which
covers cancelling that application, was retrieved first, but the model read "graduate" as a
noun and answered with the steps for withdrawing an admission application. Two general
prompt rules did not fix it. Prompt rule 3c, which states the university's meaning of the
phrase, did. Two measurement bugs hid the fix at first: the model typeset the phone number
with non-breaking hyphens, so the exact-match check failed, and the judge made the same
misreading the model used to. Answers are now normalized before they are shown or checked,
and the case carries its intended reading for the judge. Passed 10 of 10 runs and was judged
correct.

### D. The weekly refresh had never caught a real change

From November 2026 every scheduled refresh aborted before the ingest, because
ask.uwindsor.ca answered the runner with 429s and the scraper counted each one as a lost
page. With backoff and retries, the 2026-12-06 run fetched 553 of 555 pages, found one
changed article, re-embedded it and replaced its vectors, and passed the deterministic
eval against the updated index.

The same run exposed a worse bug: the two pages that stayed throttled were missing from
`answers.jsonl`, so the ingest treated them as deleted and removed a_ids 332 and 990,
which were still live. A page that fails to download is now read from the scraper's
manifest and kept, and the scraper makes a second pass over failed pages after a two
minute pause. The next refresh restores both articles.
