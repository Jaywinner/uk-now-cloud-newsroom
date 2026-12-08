import React from "react";
import {
  AbsoluteFill,
  Audio,
  Sequence,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
  interpolate,
} from "remotion";
import {getTimeline} from "./timeline";

const navy = "#101a2b";
const gold = "#e0ad55";

function sourceLabel(story) {
  if (story?.source_name) return story.source_name;
  try {
    return new URL(story?.source_url).hostname.replace(/^www\./, "") || "Source";
  } catch {
    return "Source";
  }
}

function Intro({script}) {
  const f = useCurrentFrame();
  return (
    <AbsoluteFill
      style={{
        background: navy,
        color: "white",
        justifyContent: "center",
        alignItems: "center",
        fontFamily: "Arial",
      }}
    >
      <div style={{fontSize: 34, color: gold, letterSpacing: 12}}>UK NOW</div>
      <div style={{fontSize: 70, fontWeight: 800, marginTop: 25, textAlign: "center"}}>{script.title}</div>
      <div style={{fontSize: 27, color: "#c7d3e3", marginTop: 25, textAlign: "center"}}>{script.intro}</div>
      <div
        style={{
          position: "absolute",
          bottom: 55,
          fontSize: 19,
          color: gold,
          opacity: interpolate(f, [0, 25], [0, 1], {extrapolateRight: "clamp"}),
        }}
      >
        BRITAIN, INFORMED.
      </div>
    </AbsoluteFill>
  );
}

function Story({story, index, format}) {
  const vertical = format === "vertical";
  return (
    <AbsoluteFill
      style={{
        background: navy,
        color: "white",
        fontFamily: "Arial",
        padding: vertical ? 65 : 90,
        justifyContent: "center",
      }}
    >
      <div style={{color: gold, fontSize: vertical ? 25 : 28, letterSpacing: 5, fontWeight: 700}}>
        UK NOW · NEWS REPORT {index + 1}
      </div>
      <div style={{fontSize: vertical ? 54 : 68, fontWeight: 800, lineHeight: 1.12, marginTop: 45}}>
        {story.headline}
      </div>
      <div style={{fontSize: vertical ? 32 : 34, lineHeight: 1.45, color: "#dce4ef", marginTop: 45}}>
        {story.narration}
      </div>
      <div
        style={{
          position: "absolute",
          bottom: 60,
          left: vertical ? 65 : 90,
          right: vertical ? 65 : 90,
          borderTop: `3px solid ${gold}`,
          paddingTop: 18,
          fontSize: vertical ? 21 : 22,
          color: "#b9c7d8",
        }}
      >
        {sourceLabel(story)} · Original reporting linked in video description
      </div>
      <div style={{position: "absolute", top: 55, right: 60, fontSize: 22, color: gold}}>UK NOW</div>
    </AbsoluteFill>
  );
}

export function UKNews({script, format, audioAvailable, audioDurationInSeconds}) {
  const {fps} = useVideoConfig();
  const vertical = format === "vertical";
  const stories = script.stories || [];
  const timeline = getTimeline(script, format, fps, audioDurationInSeconds);

  let from = timeline.introFrames;
  const starts = timeline.storyFrames.map((duration) => {
    const start = from;
    from += duration;
    return {start, duration};
  });
  const outroFrom = from;

  return (
    <AbsoluteFill style={{background: navy}}>
      {audioAvailable !== false ? (
        <Audio src={staticFile(`narration-${format}.mp3`)} volume={0.95} />
      ) : null}
      <Sequence from={0} durationInFrames={timeline.introFrames}>
        <Intro script={script} />
      </Sequence>
      {stories.map((story, i) => (
        <Sequence key={i} from={starts[i].start} durationInFrames={starts[i].duration}>
          <Story story={story} index={i} format={format} />
        </Sequence>
      ))}
      <Sequence from={outroFrom} durationInFrames={timeline.outroFrames}>
        <AbsoluteFill
          style={{
            background: navy,
            color: "white",
            justifyContent: "center",
            alignItems: "center",
            fontFamily: "Arial",
            padding: 60,
            textAlign: "center",
          }}
        >
          <div style={{fontSize: vertical ? 48 : 64, fontWeight: 800}}>UK NOW</div>
          <div style={{fontSize: vertical ? 30 : 34, marginTop: 30}}>{script.outro}</div>
          <div style={{fontSize: 20, color: gold, marginTop: 50}}>BRITAIN, INFORMED.</div>
        </AbsoluteFill>
      </Sequence>
    </AbsoluteFill>
  );
}
