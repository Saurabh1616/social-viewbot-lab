# Architecture notes

## Life of a simulated session

1. `ExperimentManager.start` validates the settings, builds a seeded plan and stores one `planned` session per entry, with its true type.
2. `ExperimentRunner` opens a new browser context when the session's arrival time comes and a slot is free, then loads the mock page with the session id as a token.
3. `tracker.js` in the page registers the session and sends events and watch time once a second. It knows nothing about the plan.
4. The runner performs the planned actions, flushes the tracker and closes the context.
5. `finish_session` reduces the events to a behaviour sequence and rescores the whole experiment, because each session's score depends on the others.

A manual visit is the same without steps 1, 2 and 4. It ends when the page is left, or after 30 seconds of silence.

## Decisions

**Playwright runs in its own thread and event loop.** Browser work cannot stall the web server, and it works on Windows, where the server may use an event loop that cannot start subprocesses.

**The runner reports through a small interface** (`SessionSink`). `automation/` does not import the backend, and tests can run it with a fake.

**The detector gets a dedicated type.** `SessionFeatures` has no field for the true type or profile, so ground truth cannot leak into a score by accident.

**Load-time pointer events are ignored.** Chromium sends a trusted `pointermove` when a page loads, even if nobody moved the pointer. Counting it would make idle bots look human, so the tracker only records changes of position.

**Aggregation happens in Python.** With at most 200 sessions per experiment, readable code is worth more than faster SQL. With hundreds of thousands of stored sessions, `backend/services/analytics.py` is the part to move into the database.

**The dashboard polls.** Once a second for the running experiment and every two seconds for its data. That is simpler than a push channel and fast enough for sessions that last seconds.

## Measurements

| Term | Definition |
| --- | --- |
| Play | A page load on which the video started |
| Counted view | A session that watched at least 1 s on Shortloop or 3 s on Longview |
| Verified view | A counted view whose session is not suspicious |
| Watch time | Time the video was actually playing. Capped by how long the session has existed |
| Page load | Navigation start until the tracker starts |
| First frame | Navigation start until playback begins |
