/* Session telemetry for the mock platforms. Reports only to the local lab. */
(() => {
  const body = document.body.dataset;
  const video = document.querySelector("video");
  const token = new URLSearchParams(location.search).get("session");

  let sessionId = null;
  let closed = false;
  let clockOffset = 0; // adds earlier page loads of the same session
  let watchBefore = 0;
  let watched = 0;
  let playingSince = null;
  let firstFrame = null;
  let queue = [];
  let sending = Promise.resolve();

  const watchMs = () =>
    watchBefore + watched + (playingSince === null ? 0 : performance.now() - playingSince);

  const record = (type, trusted) => {
    if (!closed) queue.push({ type, at: performance.now(), position: video.currentTime, trusted });
  };

  const startWatch = () => { playingSince ??= performance.now(); };
  const stopWatch = () => {
    if (playingSince !== null) watched += performance.now() - playingSince;
    playingSince = null;
  };

  /* Playback */
  video.addEventListener("play", () => record("play"));
  video.addEventListener("playing", () => {
    if (firstFrame === null) {
      firstFrame = Math.round(performance.now());
      record("first_frame");
      tracker.playing = true;
      flush();
    }
    startWatch();
  });
  video.addEventListener("waiting", stopWatch);
  video.addEventListener("pause", () => { stopWatch(); if (!video.ended) record("pause"); });
  video.addEventListener("ended", () => { stopWatch(); record("ended"); });
  video.addEventListener("seeking", () => {
    const looped = video.loop && video.currentTime < 0.05 && !video.paused;
    if (!looped) record("seek");
  });
  document.addEventListener("visibilitychange", () =>
    record(document.hidden ? "hidden" : "visible"));

  /* Interaction. isTrusted separates real browser input from scripted events. */
  const throttled = (type, everyMs) => {
    let last = -Infinity;
    return (e) => {
      if (performance.now() - last < everyMs) return;
      last = performance.now();
      record(type, e.isTrusted);
    };
  };
  const passive = { capture: true, passive: true };
  /* Browsers send a trusted pointermove on page load, before anyone moves the
     pointer. Only a change of position is a movement. */
  const pointer = throttled("pointer", 250);
  let lastPosition = null;
  addEventListener("pointermove", (e) => {
    const position = `${e.screenX},${e.screenY}`;
    const moved = lastPosition !== null && position !== lastPosition;
    lastPosition = position;
    if (moved) pointer(e);
  }, passive);
  addEventListener("wheel", throttled("scroll", 250), passive);
  addEventListener("touchmove", throttled("scroll", 250), passive);
  addEventListener("click", (e) => record("click", e.isTrusted), passive);
  addEventListener("keydown", (e) => { if (!e.repeat) record("key", e.isTrusted); }, passive);

  const payload = (events, ended) => ({
    watch_ms: Math.round(watchMs()),
    first_frame_ms: firstFrame,
    ended,
    events: events.map((e) => ({
      type: e.type,
      t_ms: Math.max(0, Math.round(e.at + clockOffset)),
      position_ms: Math.round(e.position * 1000),
      ...(e.trusted === undefined ? {} : { trusted: e.trusted }),
    })),
  });

  const post = (url, data) =>
    fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(data),
    });

  /* Batches go out one at a time, so they arrive in order. */
  function flush() {
    sending = sending.then(async () => {
      if (!sessionId || closed) return;
      const events = queue.splice(0, 200);
      try {
        const res = await post(`/mock/api/sessions/${sessionId}/events`, payload(events, false));
        if (res.status === 404 || res.status === 409) closed = true;
      } catch {
        queue.unshift(...events); // server unreachable: retry on the next tick
      }
    });
    return sending;
  }

  function end() {
    if (!sessionId || closed) return;
    stopWatch();
    const data = JSON.stringify(payload(queue.splice(0, 200), true));
    navigator.sendBeacon(`/mock/api/sessions/${sessionId}/events`,
      new Blob([data], { type: "application/json" }));
    closed = true;
  }

  async function start() {
    const res = await post("/mock/api/sessions", {
      token,
      platform: body.platform,
      video_id: body.video,
      viewport: `${innerWidth}x${innerHeight}`,
      language: navigator.language,
      webdriver: navigator.webdriver === true,
      page_load_ms: Math.round(performance.now()),
    });
    if (!res.ok) {
      document.querySelector("[data-status]").textContent =
        "This session link has expired. Reload without it to start a new session.";
      closed = true;
      return;
    }
    const session = await res.json();
    sessionId = session.id;
    clockOffset = session.elapsed_ms - performance.now();
    watchBefore = session.watch_ms;
    if (parent !== window) {
      parent.postMessage({ source: "viewbot-lab", sessionId }, location.origin);
    }
    flush();
    setInterval(flush, 1000);
  }

  addEventListener("pagehide", end);
  addEventListener("pageshow", (e) => { if (e.persisted) location.reload(); });

  const tracker = { playing: false, flush };
  window.labTracker = tracker;
  start();
})();
