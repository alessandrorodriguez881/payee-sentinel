# Deploying the public demo

The public demo runs at <https://payee-sentinel.streamlit.app>, on Streamlit Community Cloud from this repository, and
needs no key. Without `.env` it opens on the replay of the run recorded on real Meko (`recordings/`), with the
model's answers recorded in that run (no model is called), and the ledger is a local SQLite copy
(`tests/test_app.py` clicks through exactly that, from the first screen to the end of week 3).

1. **The repository is public.** The hackathon asks for it.
2. **Create the app** at share.streamlit.io: from GitHub, repository `alessandrorodriguez881/payee-sentinel`, branch
   `main`, main file `app.py`. In the advanced settings choose Python 3.12, the version `requirements.txt` was tested
   on, and pick the app's address.
3. **Secrets: none are needed.**
   - Not needed for the model either: a run recorded with a model key keeps the model's answers, and the replay shows
     them. Optional: `GROQ_API_KEY` (free) or `ANTHROPIC_API_KEY` turns a live model on for every visitor, within that
     key's limits or billed to it. `python scripts/token_table.py --groq` measures what one explanation reads and costs
     on Groq, with Meko and without (`docs/TOKENS.md`).
   - Never put `MEKO_API_KEY` or the `MEKO_PG_*` values there. With them, visitors would get the "Real Meko, live"
     engine and write into the live Meko account and its Postgres ledger.
4. **Check it while logged out:** the scene on the first screen to its last button, Start, every step to the end (€0 against €85,250), then week 3.
5. **Put the link at the top of the README.**
6. **Keep it awake.** Free apps fall asleep after a while without visitors. A scheduled GitHub workflow can open the
   demo now and then and press the wake-up button if it sleeps: `.github/workflows/keep-demo-awake.yml` does that
   about every 40 minutes, in runs of about 5.5 hours that queue one after another, since GitHub starts scheduled
   workflows only when it can (asked for every hour, it started about two a day from 25 Nov to 14 Dec). Each visit is
   logged in its run's summary.
7. **After a push that changes `payee_sentinel/`, restart the app.** A running app reads `app.py` again on every
   visit but keeps the package modules it already imported, and the workflow above keeps it from ever sleeping and
   starting fresh. On 1 Dec 2026 the public demo ran the new `app.py` with an older `story.py` and stopped at the
   last step with a `KeyError`; on 4 Dec, after the week-3 push, it showed an `AttributeError` on the first screen
   until it restarted. A change to `requirements.txt` makes Streamlit Community Cloud reinstall and
   restart the app; so does *Reboot app* in its *Manage app* menu. Then walk it to the last step again.

Done on 17 Nov 2026: the app runs at `payee-sentinel.streamlit.app` (Python 3.12, no secrets) and was walked through
while logged out, from the first screen to the end of week 3, on a desktop and a phone-sized screen.
