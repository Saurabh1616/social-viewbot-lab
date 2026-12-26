/* Player controls and the view counter. */
(() => {
  const video = document.querySelector("video");
  const toggle = document.querySelector("#play-toggle");
  const seek = document.querySelector("#seek");
  const time = document.querySelector("#time");
  const speed = document.querySelector("#speed");
  const views = document.querySelector("#views");

  const clock = (s) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;
  const total = Number(document.body.dataset.duration);

  const playPause = () => (video.paused ? video.play() : video.pause());
  const skip = (by) => {
    video.currentTime = Math.min(total - 0.1, Math.max(0, video.currentTime + by));
  };

  const paint = () => {
    toggle.dataset.playing = String(!video.paused);
    toggle.setAttribute("aria-label", video.paused ? "Play" : "Pause");
    seek.value = String(video.currentTime);
    seek.style.setProperty("--done", `${(video.currentTime / total) * 100}%`);
    time.textContent = `${clock(video.currentTime)} / ${clock(total)}`;
  };
  for (const name of ["play", "pause", "timeupdate", "seeked", "ended"]) {
    video.addEventListener(name, paint);
  }

  toggle.addEventListener("click", playPause);
  video.addEventListener("click", playPause);
  seek.addEventListener("input", () => { video.currentTime = Number(seek.value); });
  speed?.addEventListener("click", () => {
    const steps = [1, 1.5, 2, 0.5];
    video.playbackRate = steps[(steps.indexOf(video.playbackRate) + 1) % steps.length];
    speed.textContent = `${video.playbackRate}×`;
  });

  addEventListener("keydown", (e) => {
    if (e.target.closest?.("button, a, input")) return;
    if (e.key === " ") { e.preventDefault(); playPause(); }
    if (e.key === "ArrowRight") skip(5);
    if (e.key === "ArrowLeft") skip(-5);
    if (e.key === "ArrowDown") document.querySelector("#next")?.click();
    if (e.key === "ArrowUp") document.querySelector("#previous")?.click();
  });

  const refreshViews = async () => {
    try {
      const res = await fetch(`/mock/api/videos/${document.body.dataset.video}/views`);
      if (res.ok) views.textContent = (await res.json()).views.toLocaleString();
    } catch { /* keep the last known count */ }
  };
  setInterval(refreshViews, 3000);

  video.play().catch(() => {}); // autoplay refused: the play button is right there
  paint();
})();
