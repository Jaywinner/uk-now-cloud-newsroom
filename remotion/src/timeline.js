// A rough starting estimate; calculateMetadata scales each segment to the real narration audio.
const WORDS_PER_SECOND = 2.5;

function framesForText(text, fps, minFrames, padFrames) {
  const words = String(text || "").trim().split(/\s+/).filter(Boolean).length;
  return Math.max(minFrames, Math.round((words / WORDS_PER_SECOND) * fps) + padFrames);
}

function framesFromSeconds(seconds, fps) {
  return Math.max(1, Math.round(Number(seconds) * fps));
}

/**
 * Build a deterministic timeline from the script text. When per-segment audio
 * timings are available they win: the visuals then use the exact voice duration
 * for the intro, every story and the outro. Otherwise every segment is scaled
 * proportionally to the real audio length so the visuals stay in sync with the
 * voice instead of leaving a silent tail or cutting the narration off.
 */
export function getTimeline(script, format, fps, audioSeconds, audioSegments) {
  const vertical = format === "vertical";
  const stories = Array.isArray(script?.stories) ? script.stories : [];

  if (
    Array.isArray(audioSegments) &&
    audioSegments.length === stories.length + 2 &&
    audioSegments.every((value) => Number.isFinite(Number(value)) && Number(value) > 0)
  ) {
    const introFrames = framesFromSeconds(audioSegments[0], fps);
    const storyFrames = audioSegments
      .slice(1, -1)
      .map((seconds) => framesFromSeconds(seconds, fps));
    let outroFrames = framesFromSeconds(audioSegments[audioSegments.length - 1], fps);
    let total =
      introFrames + outroFrames + storyFrames.reduce((sum, value) => sum + value, 0);
    const audioFrames = audioSeconds ? Math.ceil(audioSeconds * fps) + 2 : 0;
    if (audioFrames > total) {
      outroFrames += audioFrames - total;
      total = audioFrames;
    }
    return {introFrames, outroFrames, storyFrames, total};
  }

  const intro = framesForText(script?.intro, fps, vertical ? 120 : 150, vertical ? 30 : 45);
  const outro = framesForText(script?.outro, fps, vertical ? 120 : 150, vertical ? 30 : 45);
  const storyFrames = stories.map((s) =>
    framesForText(s?.narration, fps, vertical ? 240 : 300, vertical ? 60 : 75),
  );

  let segments = {introFrames: intro, outroFrames: outro, storyFrames};
  let content = intro + outro + storyFrames.reduce((a, b) => a + b, 0);

  const audioFrames = audioSeconds ? Math.ceil(audioSeconds * fps) + 15 : 0;
  if (audioFrames && content > 0) {
    const scale = audioFrames / content;
    segments = {
      introFrames: Math.max(1, Math.round(intro * scale)),
      outroFrames: Math.max(1, Math.round(outro * scale)),
      storyFrames: storyFrames.map((f) => Math.max(1, Math.round(f * scale))),
    };
    content =
      segments.introFrames + segments.outroFrames + segments.storyFrames.reduce((a, b) => a + b, 0);
  }

  const total = Math.max(content, audioFrames, Math.round(fps * 3));
  return {...segments, total};
}
