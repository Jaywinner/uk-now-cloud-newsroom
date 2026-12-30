import React from "react";
import {registerRoot, Composition, staticFile} from "remotion";
import {getAudioDurationInSeconds} from "@remotion/media-utils";
import {Thumbnail, UKNews} from "./news";
import {ShortCoverVertical} from "./short-v2";
import {getTimeline} from "./timeline";

const FPS = 30;

const makeMetadata = (format) => async ({props}) => {
  const script = props?.script ?? {};
  let audioSeconds = null;
  let audioSegments = null;
  try {
    audioSeconds = await getAudioDurationInSeconds(staticFile(`narration-${format}.mp3`));
  } catch {
    // No narration track (for example in local Studio): fall back to text timing.
  }
  try {
    const response = await fetch(staticFile(`narration-timings-${format}.json`));
    if (response.ok) {
      const data = await response.json();
      const segments = Array.isArray(data?.segments) ? data.segments : [];
      const durations = segments
        .map((segment) => Number(segment?.duration))
        .filter((value) => Number.isFinite(value) && value > 0);
      if (durations.length === (script.stories || []).length + 2) {
        audioSegments = durations;
      }
    }
  } catch {
    // Timings are optional; the word-count estimate is the fallback.
  }
  const timeline = getTimeline(script, format, FPS, audioSeconds, audioSegments);
  return {
    durationInFrames: timeline.total,
    props: {
      ...props,
      format,
      audioDurationInSeconds: audioSeconds,
      audioAvailable: audioSeconds !== null,
      audioSegments,
    },
  };
};

const Root = () => (
  <>
    <Composition
      id="UKNowLandscape"
      component={UKNews}
      durationInFrames={1800}
      fps={FPS}
      width={1920}
      height={1080}
      defaultProps={{
        format: "landscape",
        script: {
          title: "UK NOW Daily News",
          intro: "The latest developments across the United Kingdom.",
          stories: [],
          outro: "That is your UK NOW briefing.",
        },
      }}
      calculateMetadata={makeMetadata("landscape")}
    />
    <Composition
      id="UKNowVertical"
      component={UKNews}
      durationInFrames={600}
      fps={FPS}
      width={1080}
      height={1920}
      defaultProps={{
        format: "vertical",
        script: {
          title: "UK NOW News Brief",
          intro: "The latest UK headlines.",
          stories: [],
          outro: "Follow UK NOW for more updates.",
        },
      }}
      calculateMetadata={makeMetadata("vertical")}
    />
    <Composition
      id="UKNowThumbnailLandscape"
      component={Thumbnail}
      durationInFrames={1}
      fps={FPS}
      width={1280}
      height={720}
      defaultProps={{
        format: "landscape",
        script: {
          title: "UK NOW Daily News",
          thumbnail_text: "The UK story that matters",
          stories: [],
        },
      }}
    />
    <Composition
      id="UKNowShortCover"
      component={ShortCoverVertical}
      durationInFrames={1}
      fps={FPS}
      width={1080}
      height={1920}
      defaultProps={{
        script: {
          title: "UK NOW News Brief",
          short_title: "The UK story that matters",
          thumbnail_text: "THE UK STORY THAT MATTERS",
          thumbnail_badge: "UK NEWS",
        },
      }}
    />
    <Composition
      id="UKNowThumbnailVertical"
      component={Thumbnail}
      durationInFrames={1}
      fps={FPS}
      width={1080}
      height={1920}
      defaultProps={{
        format: "vertical",
        script: {
          title: "UK NOW News Brief",
          thumbnail_text: "The UK story that matters",
          stories: [],
        },
      }}
    />
  </>
);

registerRoot(Root);
