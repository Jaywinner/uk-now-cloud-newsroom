import React from "react";
import {
  AbsoluteFill,
  Audio,
  Img,
  Sequence,
  continueRender,
  delayRender,
  interpolate,
  spring,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import { getTimeline } from "./timeline";
import {
  PaperVerticalIntro,
  PaperVerticalStory,
  PaperVerticalOutro,
} from "./short-v2";

const navy = "#050b2e";
const red = "#e11d2e";
const redLight = "#ff4d5e";
const muted = "#8fa2ba";
const verticalRightSafe = 140;
const fontStyle = {
  fontFamily: "'Inter', 'Arial', sans-serif",
  fontSynthesis: "none",
  textRendering: "geometricPrecision",
  WebkitFontSmoothing: "antialiased",
  fontKerning: "normal",
};

function FontLoader() {
  const [handle] = React.useState(() => delayRender("Loading Inter"));
  React.useEffect(() => {
    const face = `@font-face{font-family:'Inter';src:url(${staticFile(
      "fonts/InterVariable.woff2",
    )}) format('woff2');font-weight:100 900;font-style:normal;font-display:block;}
    @font-face{font-family:'DM Serif Display';src:url(${staticFile(
      "fonts/DMSerifDisplay-Regular.ttf",
    )}) format('truetype');font-weight:400;font-style:normal;font-display:block;}
    @font-face{font-family:'DM Serif Display';src:url(${staticFile(
      "fonts/DMSerifDisplay-Italic.ttf",
    )}) format('truetype');font-weight:400;font-style:italic;font-display:block;}`;
    const style = document.createElement("style");
    style.textContent = face;
    document.head.appendChild(style);
    Promise.all([
      document.fonts.load("400 16px Inter"),
      document.fonts.load("900 16px Inter"),
      document.fonts.load("400 16px 'DM Serif Display'"),
    ])
      .then(() => continueRender(handle))
      .catch(() => continueRender(handle));
    return () => style.remove();
  }, [handle]);
  return null;
}
const TODAY = new Intl.DateTimeFormat("en-GB", {
  day: "numeric",
  month: "long",
  year: "numeric",
}).format(new Date());

const clamp01 = (value) => Math.max(0, Math.min(1, value));

const revealTransform = (progress, distance) =>
  progress >= 0.999
    ? "none"
    : `translateY(${interpolate(progress, [0, 1], [distance, 0], {
        extrapolateRight: "clamp",
      })}px)`;

function trimToSentence(value, limit) {
  const text = String(value || "")
    .replace(/\s+/g, " ")
    .trim();
  if (text.length <= limit) return text;
  const cut = text.slice(0, limit);
  const end = Math.max(
    cut.lastIndexOf("."),
    cut.lastIndexOf("!"),
    cut.lastIndexOf("?"),
  );
  if (end > limit * 0.55) return cut.slice(0, end + 1);
  return cut.replace(/\s+\S*$/, "") + "…";
}

const gridStyle = {
  backgroundImage:
    "linear-gradient(rgba(255,255,255,0.035) 1px, transparent 1px), linear-gradient(90deg, rgba(255,255,255,0.035) 1px, transparent 1px)",
  backgroundSize: "64px 64px",
  maskImage: "radial-gradient(circle at 50% 50%, black 0%, transparent 78%)",
  WebkitMaskImage:
    "radial-gradient(circle at 50% 50%, black 0%, transparent 78%)",
};

const CATEGORY_COLORS = {
  Sport: "#00d084",
  Politics: "#e11d2e",
  Economy: "#2f6bff",
  Local: "#5aa9ff",
  Health: "#ff4d5e",
  Weather: "#1e90ff",
  Technology: "#4b6bff",
  "UK News": "#bcd4ff",
};

const CATEGORY_RULES = [
  [
    "Sport",
    /\b(football|premier league|championship|arsenal|aston villa|bournemouth|brentford|brighton|chelsea|crystal palace|everton|fulham|liverpool|man city|manchester city|man utd|manchester united|newcastle|nottingham forest|tottenham|spurs|west ham|wolves|cricket|test match|ashes|rugby|six nations|f1|formula one|boxing|darts|tennis|wimbledon|golf|ryder cup|olympic|paralympic|sport|match report|kick-off|hat-trick|relegation|title race|sports personality)\b/i,
  ],
  [
    "Politics",
    /\b(parliament|government|minister|mp|election|labour|conservative|westminster|policy|bill|commons|lords|downing street)\b/i,
  ],
  [
    "Economy",
    /\b(inflation|econom|bank of england|interest rate|jobs|employment|housing|cost of living|pound|budget|tax|wages|mortgage)\b/i,
  ],
  [
    "Health",
    /\b(nhs|health|hospital|doctor|medicine|mental health|ambulance|care)\b/i,
  ],
  [
    "Weather",
    /\b(weather|storm|rain|snow|flood|met office|temperature|heatwave|wind)\b/i,
  ],
  [
    "Technology",
    /\b(tech|artificial intelligence|\bai\b|software|cyber|google|apple|microsoft|data|online)\b/i,
  ],
  [
    "Local",
    /\b(manchester|birmingham|leeds|liverpool|glasgow|cardiff|belfast|london|scotland|wales|northern ireland|city|county|council)\b/i,
  ],
];

function categoryFor(story) {
  if (story?.category) return story.category;
  const text = `${story?.headline || ""} ${story?.summary || ""}`;
  for (const [name, pattern] of CATEGORY_RULES) {
    if (pattern.test(text)) return name;
  }
  return "UK News";
}

function sourceLabel(story) {
  if (story?.source_name) return story.source_name;
  try {
    return (
      new URL(story?.source_url).hostname.replace(/^www\./, "") || "Source"
    );
  } catch {
    return "Source";
  }
}

function BrandMark({ size = 56 }) {
  return (
    <Img
      src={staticFile("uk-now-logo.png")}
      style={{
        width: size,
        height: size,
        borderRadius: "50%",
        objectFit: "cover",
        flexShrink: 0,
        boxShadow: "0 12px 30px rgba(225,29,46,0.16)",
      }}
    />
  );
}

function Grid() {
  return <AbsoluteFill style={{ ...gridStyle, opacity: 0.65 }} />;
}

function Orbs({ vertical, frame }) {
  const t = frame / 30;
  const orbs = [
    {
      size: vertical ? 540 : 760,
      x: 18 + Math.sin(t * 0.6) * 9,
      y: 12 + Math.cos(t * 0.5) * 7,
      color: "rgba(225,29,46,0.05)",
    },
    {
      size: vertical ? 430 : 590,
      x: 78 + Math.cos(t * 0.4) * 7,
      y: 68 + Math.sin(t * 0.7) * 9,
      color: "rgba(60,130,246,0.08)",
    },
    {
      size: vertical ? 320 : 440,
      x: 54 + Math.sin(t * 0.8) * 11,
      y: 36 + Math.cos(t * 0.6) * 8,
      color: "rgba(255,255,255,0.04)",
    },
  ];
  return (
    <AbsoluteFill style={{ overflow: "hidden" }}>
      {orbs.map((orb, index) => (
        <div
          key={index}
          style={{
            position: "absolute",
            width: orb.size,
            height: orb.size,
            borderRadius: "50%",
            left: `${orb.x}%`,
            top: `${orb.y}%`,
            transform: "translate(-50%, -50%)",
            background: `radial-gradient(circle, ${orb.color} 0%, transparent 70%)`,
            filter: "blur(40px)",
          }}
        />
      ))}
    </AbsoluteFill>
  );
}


const GRAIN =
  "url(\"data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='180' height='180'%3E%3Cfilter id='n'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='0.78' numOctaves='4' stitchTiles='stitch'/%3E%3C/filter%3E%3Crect width='100%25' height='100%25' filter='url(%23n)' opacity='0.55'/%3E%3C/svg%3E\")";

function VerticalAtmosphere({ story, frame, duration, accent = red }) {
  const t = frame / 30;
  const driftX = Math.sin(t * 0.24) * 28;
  const driftY = Math.cos(t * 0.19) * 22;
  const image = story?.image_url;
  return (
    <AbsoluteFill style={{ background: "#020617", overflow: "hidden" }}>
      <AbsoluteFill
        style={{
          background: `
            radial-gradient(ellipse 90% 60% at 16% 6%, rgba(39,92,220,0.30) 0%, transparent 62%),
            radial-gradient(ellipse 75% 48% at 88% 20%, ${accent}22 0%, transparent 64%),
            radial-gradient(ellipse 120% 75% at 50% 105%, rgba(20,48,135,0.42) 0%, transparent 72%),
            linear-gradient(180deg, #071536 0%, #030a20 48%, #01040d 100%)
          `,
        }}
      />
      <div
        style={{
          position: "absolute",
          width: "95%",
          height: "72%",
          left: "-28%",
          top: "-16%",
          borderRadius: "50%",
          background:
            "radial-gradient(ellipse at center, rgba(55,120,255,0.30) 0%, rgba(55,120,255,0.08) 45%, transparent 70%)",
          transform: `translate(${driftX}px, ${driftY}px) scale(1.08)`,
          mixBlendMode: "screen",
        }}
      />
      <div
        style={{
          position: "absolute",
          width: "88%",
          height: "66%",
          right: "-30%",
          top: "42%",
          borderRadius: "50%",
          background: `radial-gradient(ellipse at center, ${accent}2e 0%, ${accent}0a 46%, transparent 70%)`,
          transform: `translate(${-driftX * 0.8}px, ${-driftY}px) scale(1.06)`,
          mixBlendMode: "screen",
        }}
      />
      {image ? (
        <Img
          src={image}
          style={{
            width: "100%",
            height: "100%",
            objectFit: "cover",
            opacity: 0.32,
            filter: "blur(26px) saturate(1.12) brightness(0.52)",
            transform: "scale(1.14)",
          }}
        />
      ) : null}
      <div
        style={{
          position: "absolute",
          left: "50%",
          top: "38%",
          width: 1240,
          height: 1240,
          marginLeft: -620,
          marginTop: -620,
          borderRadius: "50%",
          border: "1px solid rgba(255,255,255,0.045)",
          transform: `rotate(${t * 1.2}deg)`,
        }}
      />
      <div
        style={{
          position: "absolute",
          left: "50%",
          top: "38%",
          width: 980,
          height: 980,
          marginLeft: -490,
          marginTop: -490,
          borderRadius: "50%",
          border: `1px solid ${accent}18`,
          transform: `rotate(${-t * 0.8}deg)`,
        }}
      />
      <div
        style={{
          position: "absolute",
          left: "-18%",
          right: "-18%",
          top: "44%",
          height: 1,
          background: `linear-gradient(90deg, transparent, ${accent}66, transparent)`,
          transform: "rotate(-11deg)",
          opacity: 0.45,
        }}
      />
      <AbsoluteFill
        style={{
          backgroundImage: GRAIN,
          backgroundSize: "180px 180px",
          opacity: 0.05,
          mixBlendMode: "overlay",
        }}
      />
      <AbsoluteFill
        style={{
          background:
            "radial-gradient(ellipse at 50% 42%, transparent 30%, rgba(1,4,14,0.74) 100%)",
        }}
      />
    </AbsoluteFill>
  );
}

function StoryBackdrop({ story, vertical, duration }) {
  const frame = useCurrentFrame();
  const [failed, setFailed] = React.useState(false);
  const image = story?.image_url;
  const category = categoryFor(story);
  const accent = vertical ? red : CATEGORY_COLORS[category] || red;
  const scale = interpolate(frame, [0, Math.max(1, duration)], [1.05, 1.18], {
    extrapolateRight: "clamp",
  });
  const x = interpolate(
    frame,
    [0, Math.max(1, duration)],
    vertical ? [-12, 12] : [-24, 24],
    {
      extrapolateRight: "clamp",
    },
  );
  const y = interpolate(frame, [0, Math.max(1, duration)], [8, -8], {
    extrapolateRight: "clamp",
  });
  const sweep = interpolate(frame, [0, Math.max(1, duration)], [-420, 1500], {
    extrapolateRight: "clamp",
  });

  return (
    <AbsoluteFill>
      <AbsoluteFill
        style={{
          background:
            "radial-gradient(circle at 30% 20%, #0b1b4d 0%, #050b2e 55%, #020617 100%)",
        }}
      />
      {image && !failed ? (
        <Img
          src={image}
          onError={() => setFailed(true)}
          style={{
            width: "100%",
            height: "100%",
            objectFit: "cover",
            objectPosition: vertical ? "center 28%" : "center",
            transform: `scale(${scale}) translate(${x}px, ${y}px)`,
            opacity: vertical ? 0.68 : 0.52,
            filter: vertical
              ? "saturate(1.05) contrast(1.06)"
              : "saturate(0.9) contrast(1.05)",
          }}
        />
      ) : (
        <>
          <AbsoluteFill
            style={{
              background: `radial-gradient(circle at 74% 26%, ${accent}18 0%, transparent 58%)`,
            }}
          />
          <div
            style={{
              position: "absolute",
              left: vertical ? "8%" : "4%",
              top: vertical ? "18%" : "15%",
              width: vertical ? 340 : 460,
              height: vertical ? 340 : 460,
              borderRadius: "50%",
              border: `2px solid ${accent}24`,
              boxShadow: `inset 0 0 90px ${accent}0a`,
            }}
          />
          <div
            style={{
              position: "absolute",
              left: vertical ? "14%" : "8%",
              top: vertical ? "24%" : "21%",
              width: vertical ? 150 : 190,
              height: vertical ? 150 : 190,
              borderRadius: "50%",
              border: `1px solid ${accent}70`,
            }}
          />
          <div
            style={{
              position: "absolute",
              left: vertical ? "22%" : "14%",
              top: vertical ? "29%" : "25%",
              width: vertical ? 56 : 70,
              height: vertical ? 56 : 70,
              borderRadius: "50%",
              background: `${accent}55`,
              filter: "blur(2px)",
            }}
          />
        </>
      )}
      <div
        style={{
          position: "absolute",
          left: sweep,
          top: 0,
          width: 180,
          height: "100%",
          background: `linear-gradient(90deg, transparent, ${accent}22, transparent)`,
          transform: "skewX(-14deg)",
          filter: "blur(18px)",
        }}
      />
      <div
        style={{
          position: "absolute",
          left: "-12%",
          right: "-12%",
          top: vertical ? "42%" : "54%",
          height: 2,
          background: `linear-gradient(90deg, transparent, ${accent}88, transparent)`,
          transform: "rotate(-8deg)",
          opacity: 0.6,
        }}
      />
      <div
        style={{
          position: "absolute",
          left: "-12%",
          right: "-12%",
          top: vertical ? "58%" : "62%",
          height: 1,
          background: `linear-gradient(90deg, transparent, ${accent}44, transparent)`,
          transform: "rotate(-8deg)",
          opacity: 0.7,
        }}
      />
      <AbsoluteFill
        style={{
          backgroundImage:
            "repeating-linear-gradient(0deg, rgba(255,255,255,0.025) 0px, rgba(255,255,255,0.025) 1px, transparent 1px, transparent 4px)",
          opacity: 0.55,
          pointerEvents: "none",
        }}
      />
      <AbsoluteFill
        style={{
          background: vertical
            ? "linear-gradient(180deg, rgba(7,13,23,0.46) 0%, rgba(7,13,23,0.36) 36%, rgba(7,13,23,0.94) 100%)"
            : "linear-gradient(90deg, rgba(7,13,23,0.96) 0%, rgba(7,13,23,0.76) 48%, rgba(7,13,23,0.32) 100%)",
        }}
      />
      <AbsoluteFill
        style={{
          background: `radial-gradient(circle at 72% 28%, ${accent}12, transparent 46%)`,
        }}
      />
    </AbsoluteFill>
  );
}

function ProgressBar() {
  const frame = useCurrentFrame();
  const { durationInFrames } = useVideoConfig();
  const width = Math.min(
    100,
    (frame / Math.max(1, durationInFrames - 1)) * 100,
  );
  return (
    <div
      style={{
        position: "absolute",
        top: 0,
        left: 0,
        right: 0,
        height: 6,
        background: "rgba(255,255,255,0.08)",
        zIndex: 20,
      }}
    >
      <div
        style={{
          height: "100%",
          width: `${width}%`,
          background: `linear-gradient(90deg, #a80f1f, ${redLight})`,
          boxShadow: "0 0 12px rgba(225,29,46,0.32)",
        }}
      />
    </div>
  );
}

function TopBar({ vertical, index, total }) {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const slide = spring({ frame, fps, config: { damping: 18, mass: 0.7 } });
  return (
    <div
      style={{
        position: "absolute",
        top: vertical ? 70 : 54,
        left: vertical ? 64 : 80,
        right: vertical ? 64 : 80,
        display: "flex",
        alignItems: "center",
        justifyContent: "space-between",
        transform: `translateY(${interpolate(slide, [0, 1], [-30, 0], {
          extrapolateRight: "clamp",
        })}px)`,
        opacity: clamp01(slide),
        zIndex: 10,
      }}
    >
      <div
        style={{
          display: "flex",
          alignItems: "center",
          gap: vertical ? 16 : 18,
        }}
      >
        <BrandMark size={vertical ? 54 : 58} />
        <div>
          <div
            style={{
              fontSize: vertical ? 28 : 30,
              fontWeight: 800,
              letterSpacing: 2,
            }}
          >
            UK NOW
          </div>
          <div
            style={{
              fontSize: vertical ? 16 : 15,
              color: red,
              letterSpacing: 4,
              fontWeight: 700,
            }}
          >
            DAILY BRIEFING
          </div>
          <div
            style={{
              marginTop: 4,
              fontSize: vertical ? 13 : 12,
              color: muted,
              letterSpacing: 3,
            }}
          >
            AI-ASSISTED
          </div>
        </div>
      </div>
      <div style={{ textAlign: "right" }}>
        <div
          style={{
            fontSize: vertical ? 17 : 16,
            color: "#d7e1ee",
            letterSpacing: 1,
          }}
        >
          {TODAY}
        </div>
        {total ? (
          <div
            style={{ fontSize: vertical ? 15 : 14, color: muted, marginTop: 6 }}
          >
            REPORT {String(index + 1).padStart(2, "0")} /{" "}
            {String(total).padStart(2, "0")}
          </div>
        ) : null}
      </div>
    </div>
  );
}

function Waveform({ vertical }) {
  const frame = useCurrentFrame();
  const bars = vertical ? 28 : 40;
  return (
    <div
      style={{
        display: "flex",
        alignItems: "flex-end",
        gap: vertical ? 5 : 6,
        height: vertical ? 54 : 46,
        opacity: 0.85,
      }}
    >
      {Array.from({ length: bars }).map((_, index) => {
        const height =
          8 +
          Math.abs(Math.sin((frame + index * 9) / 9)) * (vertical ? 38 : 34) +
          Math.abs(Math.cos((frame + index * 3) / 13)) * 10;
        return (
          <div
            key={index}
            style={{
              width: vertical ? 5 : 6,
              height,
              borderRadius: 4,
              background: index % 5 === 0 ? red : "rgba(255,255,255,0.55)",
            }}
          />
        );
      })}
    </div>
  );
}

function Ticker({ headlines, vertical, duration }) {
  const frame = useCurrentFrame();
  const text = (headlines || []).join("  •  ") || "UK NOW Daily Briefing";
  const distance = Math.max(
    vertical ? 1400 : 2000,
    text.length * (vertical ? 10 : 9),
  );
  const x = interpolate(
    frame,
    [0, Math.max(1, duration)],
    [vertical ? 1080 : 1920, -distance],
    {
      extrapolateRight: "clamp",
    },
  );
  return (
    <div
      style={{
        position: "absolute",
        left: 0,
        right: 0,
        bottom: vertical ? 190 : 118,
        height: vertical ? 46 : 42,
        overflow: "hidden",
        borderTop: "1px solid rgba(225,29,46,0.3)",
        borderBottom: "1px solid rgba(225,29,46,0.15)",
        background: "rgba(7,13,23,0.82)",
      }}
    >
      <div
        style={{
          position: "absolute",
          whiteSpace: "nowrap",
          top: vertical ? 10 : 9,
          transform: `translateX(${x}px)`,
          fontSize: vertical ? 18 : 17,
          color: "#dbe6f3",
          letterSpacing: 0.5,
        }}
      >
        <span style={{ color: red, fontWeight: 800, marginRight: 18 }}>
          MORE HEADLINES
        </span>
        {text}
      </div>
    </div>
  );
}

function VerticalIntro({ script }) {
  const frame = useCurrentFrame();
  const { fps, durationInFrames } = useVideoConfig();
  const stories = Array.isArray(script.stories) ? script.stories : [];
  const top = stories[0] || {};
  const title =
    script.short_hook ||
    script.short_title ||
    top.headline ||
    script.title ||
    "UK NOW Daily News";
  const words = String(title).split(/\s+/).filter(Boolean);
  const titleSize = words.length > 12 ? 58 : words.length > 9 ? 66 : 80;
  const categories = [
    ...new Set(stories.map((story) => categoryFor(story))),
  ].slice(0, 3);
  const subline = String(script.short_intro || script.intro || "").trim();
  const enter = spring({
    frame: frame + 2,
    fps,
    config: { damping: 18 },
  });

  return (
    <AbsoluteFill style={{ color: "white", overflow: "hidden" }}>
      <VerticalAtmosphere
        story={top}
        frame={frame}
        duration={durationInFrames}
        accent={CATEGORY_COLORS[categories[0]] || red}
      />
      <div
        style={{
          position: "absolute",
          top: 58,
          left: "50%",
          width: 520,
          height: 520,
          marginLeft: -260,
          borderRadius: "50%",
          background:
            "radial-gradient(circle, rgba(225,29,46,0.24) 0%, rgba(47,107,255,0.10) 42%, transparent 70%)",
          opacity: clamp01(enter),
          transform: `scale(${interpolate(enter, [0, 1], [0.8, 1], {
            extrapolateRight: "clamp",
          })})`,
        }}
      />
      <div
        style={{
          position: "absolute",
          top: 112,
          left: 0,
          right: 0,
          display: "flex",
          justifyContent: "center",
          opacity: clamp01(enter),
          transform: `translateY(${interpolate(enter, [0, 1], [12, 0], {
            extrapolateRight: "clamp",
          })}px)`,
        }}
      >
        <div
          style={{
            padding: 8,
            borderRadius: "50%",
            background: "transparent",
            border: "1px solid rgba(255,255,255,0.20)",
            boxShadow:
              "0 0 0 10px rgba(255,255,255,0.025), 0 24px 70px rgba(0,0,0,0.48), 0 0 52px rgba(225,29,46,0.18), inset 0 1px 0 rgba(255,255,255,0.18)",
          }}
        >
          <BrandMark size={112} />
        </div>
      </div>
      <div
        style={{
          position: "absolute",
          left: 97,
          right: 97,
          top: 260,
          bottom: 260,
          paddingBottom: 300,
          display: "flex",
          flexDirection: "column",
          justifyContent: "center",
          alignItems: "center",
          textAlign: "center",
        }}
      >
        <div
          style={{
            display: "inline-flex",
            alignItems: "center",
            justifyContent: "center",
            gap: 12,
            padding: "10px 20px",
            borderRadius: 999,
            background: "rgba(255,255,255,0.055)",
            border: "1px solid rgba(255,255,255,0.14)",
            boxShadow: "inset 0 1px 0 rgba(255,255,255,0.10)",
            opacity: clamp01(enter),
            transform: revealTransform(enter, 18),
          }}
        >
          <span
            style={{
              width: 7,
              height: 7,
              borderRadius: "50%",
              background: "#ff4d5e",
              boxShadow: "0 0 12px rgba(255,77,94,0.85)",
            }}
          />
          <span
            style={{
              fontSize: 17,
              color: "#ffd6da",
              letterSpacing: 4.2,
              fontWeight: 800,
            }}
          >
            UK NOW · 60-SECOND BRIEFING
          </span>
        </div>
        <div
          style={{
            marginTop: 24,
            fontSize: titleSize,
            fontWeight: 900,
            lineHeight: 1.02,
            letterSpacing: -2.8,
            overflowWrap: "break-word",
            textAlign: "center",
            textShadow: "0 4px 14px rgba(0,0,0,0.55)",
          }}
        >
          {words.map((word, index) => {
            const reveal = spring({
              frame: frame + 4 - index,
              fps,
              config: { damping: 16, mass: 0.7 },
            });
            return (
              <span
                key={index}
                style={{
                  display: "inline-block",
                  marginRight: 16,
                  opacity: clamp01(reveal),
                  transform: revealTransform(reveal, 54),
                }}
              >
                {word}
              </span>
            );
          })}
        </div>
        {subline ? (
          <div
            style={{
              marginTop: 28,
              maxWidth: 860,
              fontSize: 30,
              fontWeight: 500,
              lineHeight: 1.38,
              color: "#eaf2fa",
              textAlign: "center",
              textShadow: "0 2px 10px rgba(0,0,0,0.35)",
            }}
          >
            {subline}
          </div>
        ) : null}
        <div
          style={{
            marginTop: 30,
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            gap: 14,
            flexWrap: "wrap",
            opacity: clamp01(enter),
            transform: revealTransform(enter, 20),
          }}
        >
          <div style={{ display: "flex", alignItems: "baseline", gap: 10 }}>
            <span style={{ fontSize: 40, fontWeight: 900, lineHeight: 1 }}>
              {String(stories.length).padStart(2, "0")}
            </span>
            <span
              style={{
                fontSize: 16,
                color: "#ff7b87",
                letterSpacing: 3,
                fontWeight: 900,
              }}
            >
              {stories.length === 1 ? "STORY" : "STORIES"}
            </span>
          </div>
          {categories.map((category) => (
            <span
              key={category}
              style={{
                padding: "9px 14px",
                borderRadius: 999,
                border: "1px solid rgba(225,29,46,0.45)",
                background: "rgba(225,29,46,0.12)",
                color: "#ffb3bb",
                fontSize: 16,
                letterSpacing: 1,
              }}
            >
              {category}
            </span>
          ))}
        </div>
      </div>
      <div
        style={{
          position: "absolute",
          left: 97,
          right: 97,
          bottom: 548,
          padding: "26px 30px 28px",
          borderRadius: 28,
          background:
            "linear-gradient(160deg, rgba(17,30,70,0.78) 0%, rgba(5,12,34,0.90) 100%)",
          border: "1px solid rgba(255,255,255,0.11)",
          boxShadow:
            "0 24px 70px rgba(0,0,0,0.38), inset 0 1px 0 rgba(255,255,255,0.08)",
          backdropFilter: "blur(18px)",
          opacity: clamp01(enter),
        }}
      >
        <div
          style={{
            textAlign: "center",
            fontSize: 16,
            color: "#ff8e98",
            letterSpacing: 3.4,
            fontWeight: 900,
          }}
        >
          IN THIS BRIEFING
        </div>
        <div
          style={{
            marginTop: 16,
            display: "flex",
            flexDirection: "column",
            gap: 12,
          }}
        >
          {stories.map((story, index) => (
            <div
              key={index}
              style={{
                display: "flex",
                alignItems: "baseline",
                justifyContent: "center",
                gap: 14,
              }}
            >
              <span
                style={{
                  fontSize: 17,
                  color: red,
                  fontWeight: 900,
                  letterSpacing: 1.5,
                }}
              >
                {String(index + 1).padStart(2, "0")}
              </span>
              <span style={{ fontSize: 23, color: "#dbe6f3" }}>
                {displayHeadline(story)}
              </span>
            </div>
          ))}
        </div>
      </div>
      <VerticalRail total={stories.length} active={-1} />
    </AbsoluteFill>
  );
}

function displayHeadline(story) {
  return String(story?.headline || "")
    .replace(/\s+/g, " ")
    .trim();
}

function storyCue(story) {
  const text = `${story?.headline || ""} ${story?.summary || ""}`;
  const match = text.match(
    /(?:£|\$)?\b\d[\d,.]*\s*(?:%|bn|billion|million|m|years?|months?|weeks?|days?)?/i,
  );
  return (match ? match[0] : categoryFor(story) || "UK NOW").toUpperCase();
}

function VerticalRail({ total, active }) {
  const count = Math.max(0, Number(total) || 0);
  const label =
    active < 0
      ? `${count} STORIES · 60-SECOND BRIEFING`
      : active >= count
        ? "THAT'S THE BRIEFING"
        : `REPORT ${String(active + 1).padStart(2, "0")} / ${String(count).padStart(2, "0")}`;
  return (
    <div
      style={{
        position: "absolute",
        left: 97,
        right: 97,
        bottom: 400,
        pointerEvents: "none",
      }}
    >
      <div style={{ display: "flex", gap: 9 }}>
        {Array.from({ length: count }).map((_, index) => (
          <div
            key={index}
            style={{
              flex: 1,
              height: 7,
              borderRadius: 999,
              background: index <= active ? red : "rgba(255,255,255,0.18)",
              boxShadow:
                index === active ? "0 0 12px rgba(225,29,46,0.22)" : "none",
            }}
          />
        ))}
      </div>
      <div
        style={{
          marginTop: 16,
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          gap: 14,
        }}
      >
        <span
          style={{
            fontSize: 17,
            color: red,
            letterSpacing: 3,
            fontWeight: 900,
          }}
        >
          UK NOW
        </span>
        <span style={{ fontSize: 17, color: "#c7d5e5", letterSpacing: 2 }}>
          {label}
        </span>
      </div>
    </div>
  );
}

function VerticalStory({ story, index, total, duration, next }) {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const enter = spring({
    frame: frame + 12,
    fps,
    config: { damping: 18, mass: 0.8 },
  });
  const words = String(story.headline || "")
    .split(/\s+/)
    .filter(Boolean);
  const headlineSize =
    words.length > 14 ? 50 : words.length > 11 ? 56 : words.length > 8 ? 62 : 70;
  const source = sourceLabel(story);
  const category = categoryFor(story);
  const accent = red;
  const points = Array.isArray(story.points)
    ? story.points.filter(Boolean)
    : [];
  const stem = (word) => word.replace(/(ing|ed|es|s)$/, "");
  const headlineText = String(story.headline || "").trim();
  const headlineWords = new Set(
    (headlineText.toLowerCase().match(/[a-z0-9]+/g) || []).map(stem),
  );
  const rawPoint = trimToSentence(points[0], 150);
  const pointWords = (
    String(rawPoint || "")
      .toLowerCase()
      .match(/[a-z0-9]+/g) || []
  ).map(stem);
  const point =
    rawPoint && !pointWords.every((word) => headlineWords.has(word))
      ? rawPoint
      : "";
  const why = trimToSentence(story.why_it_matters, 130);
  const context = !point && !why ? trimToSentence(story.summary, 150) : "";
  const cue = storyCue(story);
  const detailReveal = spring({
    frame: Math.max(0, frame - Math.round(duration * 0.02)),
    fps,
    config: { damping: 18 },
  });
  const whyReveal = spring({
    frame: Math.max(0, frame - Math.round(duration * 0.10)),
    fps,
    config: { damping: 18 },
  });
  return (
    <AbsoluteFill style={{ color: "white", overflow: "hidden" }}>
      <VerticalAtmosphere story={story} frame={frame} duration={duration} />
      <div
        style={{
          position: "absolute",
          top: 150,
          left: 0,
          right: 0,
          overflow: "hidden",
          textAlign: "center",
          whiteSpace: "nowrap",
          fontSize: 130,
          lineHeight: 1,
          fontWeight: 900,
          letterSpacing: -6,
          color: `${accent}0d`,
          WebkitTextStroke: `1px ${accent}38`,
          transform: `translateY(${interpolate(
            frame,
            [0, Math.max(1, duration)],
            [18, -18],
            {
              extrapolateRight: "clamp",
            },
          )}px)`,
        }}
      >
        {cue}
      </div>
      <div
        style={{
          position: "absolute",
          left: 97,
          right: 97,
          top: 120,
          bottom: 460,
          display: "flex",
          flexDirection: "column",
          justifyContent: "center",
        }}
      >
        <div
          style={{
            position: "relative",
            flexShrink: 0,
            padding: 2,
            borderRadius: 36,
            background: `linear-gradient(135deg, rgba(255,255,255,0.34) 0%, rgba(255,255,255,0.07) 22%, ${accent}66 50%, rgba(255,255,255,0.08) 76%, rgba(255,255,255,0.28) 100%)`,
            boxShadow:
              "0 34px 96px rgba(0,0,0,0.56), 0 0 70px rgba(225,29,46,0.10)",
            opacity: clamp01(enter),
            transform:
              enter >= 0.999
                ? "none"
                : `translateY(${interpolate(enter, [0, 1], [42, 0], {
                    extrapolateRight: "clamp",
                  })}px)`,
          }}
        >
          <div
            style={{
              position: "relative",
              overflow: "hidden",
              padding: "96px 52px 86px",
              borderRadius: 34,
              background:
                "linear-gradient(158deg, rgba(18,31,72,0.97) 0%, rgba(7,14,42,0.985) 46%, rgba(3,8,24,0.995) 100%)",
              border: "1px solid rgba(255,255,255,0.08)",
              textAlign: "center",
            }}
          >
            <div
              style={{
                position: "absolute",
                top: 0,
                left: 44,
                right: 44,
                height: 3,
                borderRadius: 999,
                background: `linear-gradient(90deg, transparent, ${accent}, #ff8d98, transparent)`,
                opacity: 0.95,
              }}
            />
            <div
              style={{
                position: "absolute",
                top: -180,
                left: "50%",
                marginLeft: -220,
                width: 440,
                height: 440,
                borderRadius: "50%",
                background: `radial-gradient(circle, ${accent}26 0%, transparent 68%)`,
              }}
            />
            <div
              style={{
                position: "absolute",
                inset: 0,
                background:
                  "linear-gradient(180deg, rgba(255,255,255,0.07) 0%, transparent 16%)",
                pointerEvents: "none",
              }}
            />
            <div
              style={{
                position: "absolute",
                top: 0,
                bottom: 0,
                left: `${interpolate(frame, [0, Math.max(1, duration)], [-38, 132], { extrapolateRight: "clamp" })}%`,
                width: "32%",
                background:
                  "linear-gradient(90deg, transparent, rgba(255,255,255,0.055), transparent)",
                transform: "skewX(-14deg)",
                pointerEvents: "none",
              }}
            />
            <div
              style={{
                position: "absolute",
                inset: 0,
                backgroundImage: GRAIN,
                backgroundSize: "180px 180px",
                opacity: 0.035,
                mixBlendMode: "overlay",
                pointerEvents: "none",
              }}
            />
          <div
            style={{
              position: "relative",
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
              flexWrap: "wrap",
              gap: 12,
            }}
          >
            <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
              <span
                style={{
                  padding: "8px 13px",
                  borderRadius: 999,
                  background: `${accent}26`,
                  border: `1px solid ${accent}77`,
                  color: accent,
                  fontSize: 22,
                  fontWeight: 900,
                  letterSpacing: 1.4,
                }}
              >
                {category}
              </span>
              <span
                style={{ fontSize: 18, color: "#d7e3f0", letterSpacing: 2 }}
              >
                REPORT {String(index + 1).padStart(2, "0")} /{" "}
                {String(total).padStart(2, "0")}
              </span>
            </div>
            <span style={{ fontSize: 18, color: "#c7d5e5", letterSpacing: 1 }}>
              {source}
            </span>
          </div>
          <div
            style={{
              position: "relative",
              marginTop: 30,
              fontSize: headlineSize,
              fontWeight: 900,
              lineHeight: 1.06,
              letterSpacing: -1.6,
              overflowWrap: "break-word",
              textAlign: "center",
              textShadow: "0 2px 8px rgba(0,0,0,0.35)",
            }}
          >
            {words.map((word, wordIndex) => {
              const reveal = spring({
                frame: frame + 40 - wordIndex,
                fps,
                config: { damping: 16, mass: 0.7 },
              });
              return (
                <span
                  key={wordIndex}
                  style={{
                    display: "inline-block",
                    marginRight: 12,
                    opacity: clamp01(reveal),
                    transform: revealTransform(reveal, 36),
                  }}
                >
                  {word}
                </span>
              );
            })}
          </div>
          {point ? (
            <div
              style={{
                position: "relative",
                marginTop: 38,
                paddingTop: 28,
                borderTop: "1px solid rgba(255,255,255,0.14)",
                opacity: clamp01(detailReveal),
                transform: revealTransform(detailReveal, 18),
              }}
            >
              <div
                style={{
                  fontSize: 18,
                  color: accent,
                  letterSpacing: 3,
                  fontWeight: 900,
                }}
              >
                THE DETAIL
              </div>
              <div
                style={{
                  marginTop: 12,
                  fontSize: 36,
                  lineHeight: 1.45,
                  color: "#eef4fb",
                }}
              >
                {point}
              </div>
            </div>
          ) : null}
          {why ? (
            <div
              style={{
                position: "relative",
                marginTop: 30,
                opacity: clamp01(whyReveal),
                transform: revealTransform(whyReveal, 18),
              }}
            >
              <div
                style={{
                  fontSize: 18,
                  color: "#ff7b87",
                  letterSpacing: 3,
                  fontWeight: 900,
                }}
              >
                WHY IT MATTERS
              </div>
              <div
                style={{
                  marginTop: 12,
                  fontSize: 32,
                  lineHeight: 1.5,
                  color: "#dbe6f3",
                }}
              >
                {why}
              </div>
            </div>
          ) : null}
          {context ? (
            <div style={{ position: "relative", marginTop: 30 }}>
              <div
                style={{
                  fontSize: 18,
                  color: accent,
                  letterSpacing: 3,
                  fontWeight: 900,
                }}
              >
                CONTEXT
              </div>
              <div
                style={{
                  marginTop: 12,
                  fontSize: 32,
                  lineHeight: 1.5,
                  color: "#dbe6f3",
                }}
              >
                {context}
              </div>
            </div>
          ) : null}
          <div
            style={{
              position: "relative",
              marginTop: 32,
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
              gap: 24,
            }}
          >
            <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
              <span
                style={{
                  width: 8,
                  height: 8,
                  borderRadius: "50%",
                  background: accent,
                  boxShadow: `0 0 14px ${accent}`,
                  opacity: 0.9,
                }}
              />
              <span
                style={{
                  fontSize: 19,
                  color: "#ff9aa3",
                  letterSpacing: 2.5,
                  fontWeight: 900,
                }}
              >
                UK NOW
              </span>
              <span
                style={{
                  width: 1,
                  height: 18,
                  background: "rgba(255,255,255,0.20)",
                }}
              />
              <span
                style={{ fontSize: 17, color: "#b9c8dc", letterSpacing: 1.2 }}
              >
                AI-ASSISTED · SOURCE CITED
              </span>
            </div>
          </div>
          </div>
        </div>
        <div style={{ marginTop: 48, textAlign: "center" }}>
          <div
            style={{
              fontSize: 16,
              color: red,
              letterSpacing: 3.4,
              fontWeight: 900,
            }}
          >
            {next ? "NEXT" : "THAT'S THE BRIEFING"}
          </div>
          <div style={{ marginTop: 12, fontSize: 24, color: "#dbe6f3" }}>
            {next ? displayHeadline(next) : "Britain, informed."}
          </div>
        </div>
      </div>
      <VerticalRail total={total} active={index} />
    </AbsoluteFill>
  );
}

function VerticalOutro({ script }) {
  const frame = useCurrentFrame();
  const { fps, durationInFrames } = useVideoConfig();
  const enter = spring({ frame: frame + 12, fps, config: { damping: 16 } });
  const stories = Array.isArray(script.stories) ? script.stories : [];
  const top = stories[stories.length - 1] || {};
  const sources = [
    ...new Set(stories.map((story) => story.source_name).filter(Boolean)),
  ].slice(0, 3);
  const outro = String(script.outro || "").trim();
  const isResearch = /research/i.test(`${script.title || ""} ${outro}`);
  const commentQuestion =
    String(script.comment_question || "").trim() ||
    (isResearch
      ? "Which research topic should we cover next?"
      : "Which UK story should we cover next?");
  const followLine = isResearch
    ? "FOR DAILY RESEARCH BRIEFINGS"
    : "FOR DAILY UK BRIEFINGS";

  return (
    <AbsoluteFill style={{ overflow: "hidden", color: "white" }}>
      <VerticalAtmosphere
        story={top}
        frame={frame}
        duration={durationInFrames}
      />
      <div
        style={{
          position: "absolute",
          left: 97,
          right: 97,
          top: 352,
          bottom: 600,
          borderRadius: 40,
          background:
            "linear-gradient(158deg, rgba(18,31,72,0.70) 0%, rgba(6,13,38,0.86) 54%, rgba(3,8,24,0.92) 100%)",
          border: "1px solid rgba(255,255,255,0.11)",
          boxShadow:
            "0 34px 100px rgba(0,0,0,0.42), inset 0 1px 0 rgba(255,255,255,0.08)",
          backdropFilter: "blur(20px)",
        }}
      >
        <div
          style={{
            position: "absolute",
            top: 0,
            left: 48,
            right: 48,
            height: 2,
            borderRadius: 999,
            background:
              "linear-gradient(90deg, transparent, rgba(255,255,255,0.26), rgba(225,29,46,0.55), transparent)",
          }}
        />
      </div>
      <div
        style={{
          position: "absolute",
          top: 356,
          left: "50%",
          width: 620,
          height: 620,
          marginLeft: -310,
          borderRadius: "50%",
          background:
            "radial-gradient(circle, rgba(225,29,46,0.18) 0%, rgba(47,107,255,0.10) 44%, transparent 70%)",
        }}
      />
      <div
        style={{
          position: "absolute",
          left: 140,
          right: 140,
          top: 160,
          bottom: 420,
          display: "flex",
          flexDirection: "column",
          justifyContent: "center",
          alignItems: "center",
          gap: 38,
          textAlign: "center",
        }}
      >
        <div
          style={{
            display: "flex",
            flexDirection: "column",
            alignItems: "center",
            gap: 22,
            transform: `scale(${interpolate(enter, [0, 1], [0.72, 1], {
              extrapolateRight: "clamp",
            })})`,
            opacity: clamp01(enter),
          }}
        >
          <div
            style={{
              padding: 8,
              borderRadius: "50%",
              background: "transparent",
              border: "1px solid rgba(255,255,255,0.20)",
              boxShadow:
                "0 0 0 10px rgba(255,255,255,0.025), 0 22px 64px rgba(0,0,0,0.45), 0 0 52px rgba(225,29,46,0.18), inset 0 1px 0 rgba(255,255,255,0.18)",
            }}
          >
            <BrandMark size={116} />
          </div>
          <div
            style={{
              fontSize: 20,
              color: "#ffb3bb",
              letterSpacing: 4,
              fontWeight: 900,
            }}
          >
            THAT'S THE BRIEFING
          </div>
        </div>
        <div
          style={{
            fontSize: 88,
            fontWeight: 900,
            lineHeight: 1.04,
            letterSpacing: -1.8,
          }}
        >
          Your turn.
        </div>
        <div
          style={{
            maxWidth: 900,
            fontSize: 32,
            lineHeight: 1.35,
            color: "#e8f0f8",
            textWrap: "balance",
          }}
        >
          {commentQuestion}
        </div>
        <div
          style={{
            display: "flex",
            flexDirection: "column",
            alignItems: "center",
            gap: 18,
          }}
        >
          <div
            style={{
              display: "inline-flex",
              alignItems: "center",
              gap: 12,
              padding: "19px 36px",
              borderRadius: 999,
              background:
                "linear-gradient(135deg, #ff3d52 0%, #e11d2e 48%, #b00f20 100%)",
              border: "1px solid rgba(255,255,255,0.24)",
              boxShadow:
                "0 18px 48px rgba(225,29,46,0.28), inset 0 1px 0 rgba(255,255,255,0.25)",
              fontSize: 24,
              fontWeight: 900,
              letterSpacing: 3,
            }}
          >
            <span style={{ fontSize: 27 }}>▶</span>
            FOLLOW UK NOW
          </div>
          <div
            style={{
              fontSize: 24,
              color: "#ff7b87",
              letterSpacing: 2.4,
              fontWeight: 900,
            }}
          >
            {followLine}
          </div>
        </div>
        <div style={{ fontSize: 20, color: "#c7d5e5" }}>
          AND COMMENT YOUR ANSWER BELOW
        </div>
      </div>
      {sources.length ? (
        <div
          style={{
            position: "absolute",
            left: 97,
            right: 97,
            bottom: 500,
            textAlign: "center",
            fontSize: 17,
            color: "#9fb1c5",
            letterSpacing: 2,
          }}
        >
          SOURCES · {sources.join(" · ").toUpperCase()}
        </div>
      ) : null}
      <VerticalRail total={stories.length} active={stories.length} />
    </AbsoluteFill>
  );
}

function Intro({ script, vertical }) {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const mark = spring({ frame, fps, config: { damping: 14, mass: 0.8 } });
  const line = spring({
    frame: Math.max(0, frame - 20),
    fps,
    config: { damping: 20 },
  });
  const intro = spring({
    frame: Math.max(0, frame - 24),
    fps,
    config: { damping: 18 },
  });
  const words = String(
    script.hook || script.title || "UK NOW Daily News",
  ).split(" ");
  const stories = Array.isArray(script.stories) ? script.stories : [];
  const categories = [
    ...new Set(stories.map((story) => categoryFor(story))),
  ].slice(0, 4);

  return (
    <AbsoluteFill
      style={{ background: navy, overflow: "hidden", color: "white" }}
    >
      <Orbs vertical={vertical} frame={frame} />
      <Grid />
      <AbsoluteFill
        style={{
          justifyContent: "center",
          alignItems: vertical ? "center" : "flex-start",
          padding: vertical ? 80 : 120,
          textAlign: vertical ? "center" : "left",
        }}
      >
        <div
          style={{
            transform: `scale(${interpolate(mark, [0, 1], [0.6, 1], {
              extrapolateRight: "clamp",
            })})`,
            opacity: clamp01(mark),
          }}
        >
          <BrandMark size={vertical ? 110 : 130} />
        </div>
        <div
          style={{
            marginTop: vertical ? 50 : 40,
            fontSize: 22,
            color: red,
            letterSpacing: 8,
            fontWeight: 800,
            opacity: clamp01(mark),
          }}
        >
          UK NOW · DAILY BRIEFING
        </div>
        <div
          style={{
            marginTop: vertical ? 28 : 24,
            maxWidth: vertical ? 900 : 1300,
            fontSize: vertical ? 82 : 96,
            fontWeight: 900,
            lineHeight: 1.02,
            letterSpacing: -2,
          }}
        >
          {words.map((word, index) => {
            const reveal = spring({
              frame: Math.max(0, frame - 12 - index * 4),
              fps,
              config: { damping: 16, mass: 0.7 },
            });
            return (
              <span
                key={index}
                style={{
                  display: "inline-block",
                  marginRight: vertical ? 18 : 22,
                  opacity: clamp01(reveal),
                  transform: revealTransform(reveal, 60),
                }}
              >
                {word}
              </span>
            );
          })}
        </div>
        <div
          style={{
            height: 6,
            width: interpolate(line, [0, 1], [0, vertical ? 520 : 640], {
              extrapolateRight: "clamp",
            }),
            background: red,
            marginTop: vertical ? 38 : 34,
            borderRadius: 3,
            boxShadow: "0 0 24px rgba(225,29,46,0.6)",
          }}
        />
        <div
          style={{
            marginTop: vertical ? 38 : 34,
            maxWidth: vertical ? 820 : 1000,
            display: "flex",
            alignItems: "center",
            justifyContent: vertical ? "center" : "flex-start",
            flexWrap: "wrap",
            gap: vertical ? 16 : 18,
            opacity: clamp01(intro),
            transform: `translateY(${interpolate(intro, [0, 1], [24, 0], {
              extrapolateRight: "clamp",
            })}px)`,
          }}
        >
          <span
            style={{
              fontSize: vertical ? 46 : 54,
              fontWeight: 900,
              lineHeight: 1,
              letterSpacing: -2,
            }}
          >
            {String(stories.length).padStart(2, "0")}
            <span
              style={{
                marginLeft: 12,
                fontSize: vertical ? 18 : 20,
                color: red,
                letterSpacing: 4,
              }}
            >
              REPORTS
            </span>
          </span>
          {categories.map((category) => (
            <span
              key={category}
              style={{
                padding: vertical ? "10px 16px" : "9px 15px",
                borderRadius: 999,
                border: "1px solid rgba(201,214,230,0.28)",
                background: "rgba(255,255,255,0.06)",
                color: "#dbe6f3",
                fontSize: vertical ? 18 : 17,
                letterSpacing: 1.2,
              }}
            >
              {category}
            </span>
          ))}
        </div>
      </AbsoluteFill>
      <div
        style={{
          position: "absolute",
          bottom: vertical ? 80 : 60,
          left: vertical ? 80 : 120,
          right: vertical ? 80 : 120,
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          color: muted,
          fontSize: vertical ? 18 : 17,
          letterSpacing: 3,
        }}
      >
        <span>BRITAIN, INFORMED.</span>
        <span style={{ color: red, fontWeight: 800 }}>AI-ASSISTED</span>
        <span>{TODAY}</span>
      </div>
    </AbsoluteFill>
  );
}

function Story({ story, index, total, format, duration, headlines }) {
  const vertical = format === "vertical";
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const enter = spring({ frame, fps, config: { damping: 18, mass: 0.8 } });
  const words = String(story.headline || "").split(" ");
  const source = sourceLabel(story);
  const category = categoryFor(story);
  const accent = CATEGORY_COLORS[category] || red;
  const points = Array.isArray(story.points)
    ? story.points.filter(Boolean).slice(0, vertical ? 2 : 3)
    : [];
  const why = String(story.why_it_matters || "").trim();

  return (
    <AbsoluteFill style={{ color: "white", overflow: "hidden" }}>
      <StoryBackdrop story={story} vertical={vertical} duration={duration} />
      <Orbs vertical={vertical} frame={frame} />
      <Grid />
      <TopBar vertical={vertical} index={index} total={total} />
      <div
        style={{
          position: "absolute",
          left: vertical ? 70 : 100,
          right: vertical ? 70 : 100,
          top: vertical ? 300 : 270,
          bottom: vertical ? 260 : 180,
          display: "flex",
          flexDirection: "column",
          justifyContent: vertical ? "flex-end" : "center",
        }}
      >
        <div
          style={{
            display: "flex",
            alignItems: "center",
            gap: 14,
            opacity: clamp01(enter),
          }}
        >
          <div
            style={{
              width: vertical ? 54 : 60,
              height: 4,
              background: red,
              borderRadius: 2,
            }}
          />
          <div
            style={{
              fontSize: vertical ? 19 : 18,
              color: red,
              letterSpacing: 5,
              fontWeight: 800,
            }}
          >
            REPORT {String(index + 1).padStart(2, "0")}
          </div>
        </div>
        <div
          style={{
            marginTop: vertical ? 28 : 24,
            maxWidth: vertical ? 920 : 1280,
            fontSize: vertical ? 66 : 74,
            fontWeight: 900,
            lineHeight: 1.06,
            letterSpacing: -1.5,
            textShadow: "0 4px 16px rgba(0,0,0,0.5)",
          }}
        >
          {words.map((word, wordIndex) => {
            const reveal = spring({
              frame: Math.max(0, frame - 8 - wordIndex * 3),
              fps,
              config: { damping: 16, mass: 0.7 },
            });
            return (
              <span
                key={wordIndex}
                style={{
                  display: "inline-block",
                  marginRight: vertical ? 14 : 16,
                  opacity: clamp01(reveal),
                  transform: revealTransform(reveal, 50),
                }}
              >
                {word}
              </span>
            );
          })}
        </div>
        {points.length ? (
          <div
            style={{
              marginTop: vertical ? 24 : 26,
              maxWidth: vertical ? 920 : 1040,
              display: "flex",
              flexDirection: "column",
              gap: vertical ? 10 : 12,
              opacity: clamp01(enter),
              transform: revealTransform(enter, 24),
            }}
          >
            {points.map((point, pointIndex) => (
              <div
                key={pointIndex}
                style={{ display: "flex", alignItems: "flex-start", gap: 14 }}
              >
                <div
                  style={{
                    width: 8,
                    height: 8,
                    borderRadius: 2,
                    background: accent,
                    marginTop: vertical ? 10 : 12,
                    flexShrink: 0,
                  }}
                />
                <div
                  style={{
                    fontSize: vertical ? 24 : 26,
                    lineHeight: 1.35,
                    color: "#d5e0ee",
                  }}
                >
                  {point}
                </div>
              </div>
            ))}
          </div>
        ) : why ? (
          <div
            style={{
              marginTop: vertical ? 26 : 30,
              maxWidth: vertical ? 860 : 1000,
              display: "flex",
              flexDirection: vertical ? "column" : "row",
              alignItems: vertical ? "flex-start" : "baseline",
              gap: 12,
              opacity: clamp01(enter),
              transform: revealTransform(enter, 24),
            }}
          >
            <span
              style={{
                fontSize: 15,
                color: accent,
                letterSpacing: 3,
                fontWeight: 800,
                whiteSpace: "nowrap",
              }}
            >
              WHY IT MATTERS
            </span>
            <span
              style={{
                fontSize: vertical ? 24 : 26,
                lineHeight: 1.35,
                color: "#c9d6e6",
              }}
            >
              {why}
            </span>
          </div>
        ) : null}
        {!vertical && why && points.length ? (
          <div
            style={{
              marginTop: 20,
              maxWidth: 1000,
              display: "flex",
              alignItems: "baseline",
              gap: 14,
              opacity: clamp01(enter),
              transform: revealTransform(enter, 24),
            }}
          >
            <span
              style={{
                fontSize: 15,
                color: accent,
                letterSpacing: 3,
                fontWeight: 800,
                whiteSpace: "nowrap",
              }}
            >
              WHY IT MATTERS
            </span>
            <span style={{ fontSize: 23, lineHeight: 1.35, color: "#c9d6e6" }}>
              {why}
            </span>
          </div>
        ) : null}
        <div
          style={{
            marginTop: vertical ? 38 : 34,
            display: "flex",
            alignItems: "center",
            gap: vertical ? 14 : 16,
            flexWrap: "wrap",
            opacity: clamp01(enter),
          }}
        >
          <div
            style={{
              padding: vertical ? "12px 18px" : "10px 16px",
              borderRadius: 999,
              background: `${accent}22`,
              border: `1px solid ${accent}66`,
              color: accent,
              fontSize: vertical ? 18 : 17,
              fontWeight: 800,
              letterSpacing: 1.5,
            }}
          >
            {category}
          </div>
          <div
            style={{
              padding: vertical ? "12px 18px" : "10px 16px",
              borderRadius: 999,
              background: "rgba(225,29,46,0.14)",
              border: "1px solid rgba(225,29,46,0.45)",
              color: red,
              fontSize: vertical ? 18 : 17,
              fontWeight: 800,
              letterSpacing: 1.5,
            }}
          >
            {source}
          </div>
          <Waveform vertical={vertical} />
        </div>
      </div>
      <Ticker headlines={headlines} vertical={vertical} duration={duration} />
      <div
        style={{
          position: "absolute",
          bottom: vertical ? 70 : 42,
          left: vertical ? 70 : 100,
          right: vertical ? 70 : 100,
          display: "flex",
          justifyContent: "space-between",
          color: muted,
          fontSize: vertical ? 16 : 15,
          letterSpacing: 1,
        }}
      >
        <span>UK NOW · AI-ASSISTED</span>
        <span>SOURCE: {source}</span>
      </div>
    </AbsoluteFill>
  );
}

function Outro({ script, vertical }) {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const enter = spring({ frame, fps, config: { damping: 16 } });
  const stories = Array.isArray(script.stories) ? script.stories : [];
  const sources = [
    ...new Set(stories.map((story) => story.source_name).filter(Boolean)),
  ];
  const categories = [
    ...new Set(stories.map((story) => categoryFor(story))),
  ].slice(0, 4);

  return (
    <AbsoluteFill
      style={{ background: navy, overflow: "hidden", color: "white" }}
    >
      <Orbs vertical={vertical} frame={frame} />
      <Grid />
      <AbsoluteFill
        style={{
          justifyContent: "center",
          alignItems: "center",
          padding: vertical ? 80 : 120,
          textAlign: "center",
        }}
      >
        <div
          style={{
            transform: `scale(${interpolate(enter, [0, 1], [0.7, 1], {
              extrapolateRight: "clamp",
            })})`,
            opacity: clamp01(enter),
          }}
        >
          <BrandMark size={vertical ? 100 : 180} />
        </div>
        <div
          style={{
            marginTop: vertical ? 40 : 38,
            fontSize: vertical ? 22 : 40,
            color: red,
            letterSpacing: vertical ? 8 : 9,
            fontWeight: 800,
            opacity: clamp01(enter),
          }}
        >
          NEXT BRIEFING
        </div>
        <div
          style={{
            marginTop: 16,
            fontSize: vertical ? 17 : 26,
            color: muted,
            letterSpacing: 4,
            opacity: clamp01(enter),
          }}
        >
          {stories.length} REPORTS · {TODAY} · AI-ASSISTED
        </div>
        <div
          style={{
            marginTop: vertical ? 30 : 26,
            display: "flex",
            gap: vertical ? 12 : 14,
            flexWrap: "wrap",
            justifyContent: "center",
            opacity: clamp01(enter),
          }}
        >
          {categories.map((category) => (
            <span
              key={category}
              style={{
                padding: vertical ? "10px 16px" : "14px 22px",
                borderRadius: 999,
                background: "rgba(255,255,255,0.06)",
                border: "1px solid rgba(201,214,230,0.28)",
                color: "#dbe6f3",
                fontSize: vertical ? 18 : 26,
                letterSpacing: 1.2,
              }}
            >
              {category}
            </span>
          ))}
        </div>
        <div
          style={{
            marginTop: vertical ? 40 : 34,
            display: "inline-flex",
            alignItems: "center",
            gap: 12,
            padding: vertical ? "16px 28px" : "22px 38px",
            borderRadius: 999,
            background: red,
            boxShadow: "0 12px 34px rgba(225,29,46,0.35)",
            opacity: clamp01(enter),
            transform: `scale(${interpolate(enter, [0, 1], [0.9, 1], {
              extrapolateRight: "clamp",
            })})`,
          }}
        >
          <span style={{ fontSize: vertical ? 24 : 34 }}>▶</span>
          <span
            style={{
              fontSize: vertical ? 20 : 30,
              fontWeight: 900,
              letterSpacing: 3,
            }}
          >
            SUBSCRIBE
          </span>
        </div>
        <div
          style={{
            marginTop: vertical ? 40 : 36,
            display: "flex",
            gap: vertical ? 18 : 22,
            flexWrap: "wrap",
            justifyContent: "center",
          }}
        >
          {sources.slice(0, 4).map((source, index) => (
            <span
              key={index}
              style={{
                padding: vertical ? "10px 16px" : "13px 20px",
                borderRadius: 999,
                border: "1px solid rgba(225,29,46,0.35)",
                color: "#dbe6f3",
                fontSize: vertical ? 17 : 24,
                letterSpacing: 1,
              }}
            >
              {source}
            </span>
          ))}
        </div>
        <div
          style={{
            marginTop: vertical ? 50 : 46,
            fontSize: vertical ? 18 : 28,
            color: red,
            letterSpacing: vertical ? 5 : 8,
            fontWeight: 800,
          }}
        >
          BRITAIN, INFORMED.
        </div>
      </AbsoluteFill>
    </AbsoluteFill>
  );
}

function coverPhrase(value, maxWords = 4) {
  let text = String(value || "")
    .replace(/\s+/g, " ")
    .replace(/[.]+$/, "")
    .trim();
  text = text.replace(
    /\s+(?:the|a|an|of|to|in|on|for|and|is|are|was|were)$/i,
    "",
  );
  const words = text.split(" ").filter(Boolean);
  if (words.length > maxWords) text = words.slice(0, maxWords).join(" ");
  return text;
}

function coverDeck(script, top, phrase) {
  const options = [
    script?.short_hook,
    script?.hook,
    script?.short_intro,
    script?.intro,
    top?.summary,
    top?.why_it_matters,
  ];
  const normalizedPhrase = phrase.toLowerCase();
  for (const option of options) {
    const text = String(option || "").replace(/\s+/g, " ").trim();
    if (!text) continue;
    const normalized = text.toLowerCase();
    if (
      normalized.startsWith(normalizedPhrase) ||
      normalizedPhrase.startsWith(normalized)
    ) {
      continue;
    }
    return text;
  }
  return "";
}

export function ShortCover({ script }) {
  const stories = Array.isArray(script?.short_clips)
    ? script.short_clips
    : Array.isArray(script?.stories)
      ? script.stories
      : [];
  const top = stories[0] || {};
  const raw = String(
    script?.short_thumbnail_text ||
      script?.thumbnail_text ||
      script?.short_title ||
      top.headline ||
      script?.title ||
      "UK NOW",
  ).trim();
  const phrase = coverPhrase(raw);
  const words = phrase.split(" ").filter(Boolean);
  const accentIndex = words.length - 1;
  const category = String(
    script?.thumbnail_badge || categoryFor(top) || "UK NOW",
  )
    .trim()
    .toUpperCase()
    .slice(0, 18);
  const deck = trimToSentence(
    coverDeck(script, top, phrase) || top.headline || "",
    118,
  );
  const date = String(script?.date_label || TODAY).toUpperCase();
  const storyRows = (stories.length ? stories : [top])
    .filter((story) => story?.headline)
    .slice(0, 3);
  if (!storyRows.length && phrase) {
    storyRows.push({
      headline: script?.short_title || script?.title || phrase,
    });
  }
  const size =
    words.length <= 2
      ? phrase.length > 12
        ? 108
        : 128
      : words.length === 3
        ? 100
        : 82;

  return (
    <AbsoluteFill
      style={{
        ...fontStyle,
        background: "#0c1734",
        color: "#0c1734",
        overflow: "hidden",
      }}
    >
      <FontLoader />
      <AbsoluteFill style={{ background: "#f4f0e8" }} />
      <AbsoluteFill
        style={{
          background:
            "radial-gradient(ellipse 62% 55% at 18% 0%, rgba(255,255,255,0.9), transparent 68%), radial-gradient(ellipse 52% 46% at 94% 8%, rgba(217,45,58,0.09), transparent 70%)",
        }}
      />
      <div
        style={{
          position: "absolute",
          left: 0,
          top: 0,
          bottom: 0,
          width: 13,
          background: "#d92d3a",
        }}
      />
      <div
        style={{
          position: "absolute",
          inset: 0,
          border: "10px solid #0c1734",
          pointerEvents: "none",
        }}
      />
      <div
        style={{
          position: "absolute",
          left: 0,
          right: 0,
          top: 0,
          height: 6,
          background: "#0c1734",
        }}
      />

      <div
        style={{
          position: "absolute",
          left: 52,
          right: 52,
          top: 38,
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          gap: 24,
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: 16 }}>
          <BrandMark size={56} />
          <div>
            <div style={{ fontSize: 27, fontWeight: 900, letterSpacing: 2 }}>
              UK <span style={{ color: "#d92d3a" }}>NOW</span>
            </div>
            <div
              style={{
                marginTop: 3,
                fontSize: 10,
                fontWeight: 900,
                letterSpacing: 3,
                color: "#667085",
              }}
            >
              THE BRIEFING
            </div>
          </div>
        </div>
        <div style={{ textAlign: "right" }}>
          <div
            style={{
              fontSize: 14,
              fontWeight: 900,
              letterSpacing: 1.4,
              color: "#0c1734",
            }}
          >
            {date}
          </div>
          <div
            style={{
              marginTop: 4,
              fontSize: 10,
              fontWeight: 900,
              letterSpacing: 3,
              color: "#b31f2c",
            }}
          >
            DAILY EDITION
          </div>
        </div>
      </div>

      <div
        style={{
          position: "absolute",
          left: 52,
          right: 52,
          top: 118,
          height: 1,
          background: "rgba(12,23,52,0.18)",
        }}
      />
      <div
        style={{
          position: "absolute",
          right: 54,
          bottom: 158,
          fontFamily: "'DM Serif Display', Georgia, serif",
          fontSize: 210,
          lineHeight: 0.7,
          color: "rgba(12,23,52,0.055)",
          pointerEvents: "none",
        }}
      >
        60
      </div>

      <div
        style={{
          position: "absolute",
          left: 52,
          top: 152,
          display: "flex",
          alignItems: "center",
          gap: 16,
        }}
      >
        <div
          style={{
            display: "flex",
            alignItems: "center",
            gap: 9,
            background: "#d92d3a",
            color: "#fbf7ef",
            borderRadius: 999,
            padding: "10px 17px",
            fontSize: 12,
            fontWeight: 900,
            letterSpacing: 2.2,
          }}
        >
          <span style={{ fontSize: 14 }}>▶</span> WATCH · 60 SECONDS
        </div>
        <div
          style={{
            color: "#b31f2c",
            fontSize: 12,
            fontWeight: 900,
            letterSpacing: 3,
          }}
        >
          {category}
        </div>
      </div>

      <div
        style={{
          position: "absolute",
          left: 48,
          right: 92,
          top: 205,
          display: "flex",
          flexDirection: "column",
          alignItems: "flex-start",
        }}
      >
        <div
          style={{
            fontFamily: "'DM Serif Display', Georgia, serif",
            fontSize: size,
            lineHeight: 0.9,
            letterSpacing: -2.5,
            textTransform: "uppercase",
            textWrap: "balance",
          }}
        >
          {words.map((word, index) => (
            <span
              key={`${word}-${index}`}
              style={{
                display: "inline-block",
                marginRight: 16,
                color: index === accentIndex ? "#d92d3a" : "#0c1734",
              }}
            >
              {word}
            </span>
          ))}
        </div>

        {deck ? (
          <div
            style={{
              marginTop: 18,
              maxWidth: 1010,
              color: "#344054",
              fontSize: 25,
              lineHeight: 1.32,
              fontWeight: 500,
            }}
          >
            {deck}
          </div>
        ) : null}

        <div
          style={{
            marginTop: 28,
            display: "flex",
            alignItems: "center",
            gap: 18,
          }}
        >
          <div
            style={{
              width: 58,
              height: 4,
              background: "#d92d3a",
            }}
          />
          <div
            style={{
              color: "#b31f2c",
              fontSize: 11,
              fontWeight: 900,
              letterSpacing: 2.6,
            }}
          >
            {storyRows.length || 1} {storyRows.length === 1 ? "STORY" : "STORIES"} · UNDER A MINUTE
          </div>
        </div>
      </div>

      <div
        style={{
          position: "absolute",
          left: 52,
          right: 52,
          bottom: 140,
          height: 1,
          background: "rgba(12,23,52,0.16)",
        }}
      />

      <div
        style={{
          position: "absolute",
          left: 0,
          right: 0,
          bottom: 0,
          height: 140,
          background: "#0c1734",
        }}
      >
        <div
          style={{
            position: "absolute",
            left: 0,
            right: 0,
            top: 0,
            height: 4,
            background: "#d92d3a",
          }}
        />
        <div
          style={{
            position: "absolute",
            left: 52,
            top: 25,
            color: "#ff9aa3",
            fontSize: 10,
            fontWeight: 900,
            letterSpacing: 3,
          }}
        >
          IN THIS BRIEFING
        </div>
        <div
          style={{
            position: "absolute",
            left: 52,
            right: 330,
            top: 50,
            display: "flex",
            flexDirection: "column",
            gap: 6,
          }}
        >
          {storyRows.map((story, index) => (
            <div
              key={`${story.headline}-${index}`}
              style={{
                display: "flex",
                alignItems: "baseline",
                gap: 12,
                color: "#f4f0e8",
                fontSize: 18,
                fontWeight: 700,
                whiteSpace: "nowrap",
                overflow: "hidden",
                textOverflow: "ellipsis",
              }}
            >
              <span
                style={{
                  color: "#ff6470",
                  fontFamily: "'DM Serif Display', Georgia, serif",
                  fontSize: 16,
                  minWidth: 20,
                }}
              >
                {String(index + 1).padStart(2, "0")}
              </span>
              <span style={{ overflow: "hidden", textOverflow: "ellipsis" }}>
                {story.headline}
              </span>
            </div>
          ))}
        </div>
        <div
          style={{
            position: "absolute",
            right: 46,
            top: 25,
            textAlign: "right",
          }}
        >
          <div
            style={{
              color: "#f4f0e8",
              fontFamily: "'DM Serif Display', Georgia, serif",
              fontSize: 66,
              lineHeight: 0.8,
            }}
          >
            {String(storyRows.length || 1).padStart(2, "0")}
          </div>
          <div
            style={{
              marginTop: 10,
              color: "#ff9aa3",
              fontSize: 9,
              fontWeight: 900,
              letterSpacing: 2.6,
            }}
          >
            STORIES
          </div>
        </div>
      </div>
    </AbsoluteFill>
  );
}

export function Thumbnail({ script, format }) {
  const vertical = format === "vertical";
  const stories = Array.isArray(script?.stories) ? script.stories : [];
  const top = stories[0] || {};
  const [failed, setFailed] = React.useState(false);
  const text = String(
    script?.thumbnail_text ||
      script?.short_title ||
      top.headline ||
      script?.title ||
      "UK NOW",
  ).trim();
  const words = text.split(/\s+/).filter(Boolean).slice(0, 6);
  const category = categoryFor(top);
  const accent = vertical ? red : CATEGORY_COLORS[category] || red;
  const image = top.image_url;
  const badge = String(
    script?.thumbnail_badge || (vertical ? "60-SECOND BRIEF" : "THE BIG STORY"),
  )
    .trim()
    .toUpperCase()
    .slice(0, 18);
  const size = vertical
    ? words.length > 5
      ? 104
      : words.length > 3
        ? 126
        : 158
    : words.length > 5
      ? 82
      : words.length > 3
        ? 104
        : 132;

  return (
    <AbsoluteFill
      style={{
        ...fontStyle,
        background: navy,
        color: "white",
        overflow: "hidden",
      }}
    >
      <FontLoader />
      {image && !failed ? (
        <Img
          src={image}
          onError={() => setFailed(true)}
          style={{
            width: "100%",
            height: "100%",
            objectFit: "cover",
            objectPosition: vertical ? "center 30%" : "center",
            opacity: 0.72,
            filter: "saturate(1.08) contrast(1.06)",
          }}
        />
      ) : (
        <AbsoluteFill
          style={{
            background: `radial-gradient(circle at 76% 22%, ${accent}66 0%, transparent 52%), linear-gradient(135deg, #071331 0%, #050b2e 60%, #020617 100%)`,
          }}
        />
      )}
      <AbsoluteFill
        style={{
          background: vertical
            ? "linear-gradient(180deg, rgba(5,11,46,0.12) 0%, rgba(5,11,46,0.54) 42%, rgba(5,11,46,0.98) 100%)"
            : "linear-gradient(90deg, rgba(5,11,46,0.98) 0%, rgba(5,11,46,0.84) 55%, rgba(5,11,46,0.28) 100%)",
        }}
      />
      <div
        style={{
          position: "absolute",
          left: vertical ? -60 : -40,
          right: vertical ? -60 : -40,
          top: vertical ? "62%" : "57%",
          height: vertical ? 18 : 14,
          background: red,
          transform: "rotate(-5deg)",
          boxShadow: "0 0 28px rgba(225,29,46,0.55)",
        }}
      />
      <div
        style={{
          position: "absolute",
          left: vertical ? 54 : 64,
          top: vertical ? 54 : 46,
          display: "flex",
          alignItems: "center",
          gap: vertical ? 18 : 20,
        }}
      >
        <BrandMark size={vertical ? 74 : 78} />
        <div>
          <div
            style={{
              fontSize: vertical ? 36 : 38,
              fontWeight: 900,
              letterSpacing: 3,
            }}
          >
            UK NOW
          </div>
          <div
            style={{
              marginTop: 4,
              fontSize: vertical ? 15 : 16,
              color: red,
              letterSpacing: 4,
              fontWeight: 800,
            }}
          >
            UK NEWS EXPLAINED
          </div>
        </div>
      </div>
      <div
        style={{
          position: "absolute",
          right: vertical ? 54 : 64,
          top: vertical ? 58 : 46,
          padding: vertical ? "12px 20px" : "11px 18px",
          border: `2px solid rgba(255,255,255,0.18)`,
          borderRadius: 999,
          fontSize: vertical ? 19 : 18,
          fontWeight: 900,
          letterSpacing: 2,
          color: "white",
          background: red,
          boxShadow: "0 12px 32px rgba(225,29,46,0.38)",
        }}
      >
        {badge}
      </div>
      <div
        style={{
          position: "absolute",
          left: vertical ? 54 : 64,
          right: vertical ? 54 : 220,
          top: vertical ? 300 : 170,
          bottom: vertical ? 430 : 150,
          display: "flex",
          flexDirection: "column",
          justifyContent: "center",
        }}
      >
        <div
          style={{
            alignSelf: "flex-start",
            padding: vertical ? "10px 18px" : "9px 16px",
            borderRadius: 999,
            background: accent,
            fontSize: vertical ? 21 : 20,
            fontWeight: 900,
            letterSpacing: 3,
            textTransform: "uppercase",
          }}
        >
          {category}
        </div>
        <div
          style={{
            marginTop: vertical ? 28 : 24,
            fontSize: size,
            fontWeight: 900,
            lineHeight: 0.92,
            letterSpacing: -3,
            textTransform: "uppercase",
            textShadow: "0 6px 20px rgba(0,0,0,0.65)",
            WebkitTextStroke: "2px rgba(0,0,0,0.18)",
          }}
        >
          {words.map((word, index) => (
            <span
              key={index}
              style={{
                display: "inline-block",
                marginRight: vertical ? 18 : 16,
                color:
                  index === words.length - 1 && words.length > 2
                    ? "#ffd166"
                    : "white",
              }}
            >
              {word}
            </span>
          ))}
        </div>
        <div
          style={{
            marginTop: vertical ? 34 : 30,
            display: "flex",
            alignItems: "center",
            gap: 16,
            flexWrap: "wrap",
          }}
        >
          <span
            style={{
              background: red,
              padding: vertical ? "13px 22px" : "12px 20px",
              borderRadius: 8,
              fontSize: vertical ? 24 : 22,
              fontWeight: 900,
              letterSpacing: 2,
              boxShadow: "0 12px 30px rgba(225,29,46,0.36)",
            }}
          >
            ▶ WATCH NOW
          </span>
          <span
            style={{
              fontSize: vertical ? 18 : 17,
              color: "#dbe6f3",
              letterSpacing: 2,
            }}
          >
            {TODAY}
          </span>
        </div>
      </div>
      <div
        style={{
          position: "absolute",
          right: vertical ? 54 : 64,
          bottom: vertical ? 54 : 42,
          fontSize: vertical ? 17 : 16,
          color: muted,
          letterSpacing: 3,
        }}
      >
        BRITAIN, INFORMED.
      </div>
    </AbsoluteFill>
  );
}

export function UKNews({
  script,
  format,
  audioAvailable,
  audioDurationInSeconds,
  audioSegments,
}) {
  const { fps } = useVideoConfig();
  const vertical = format === "vertical";
  const stories = script.stories || [];
  const timeline = getTimeline(
    script,
    format,
    fps,
    audioDurationInSeconds,
    audioSegments,
  );
  const headlines = stories.map((story) => story.headline).filter(Boolean);

  let from = timeline.introFrames;
  const starts = timeline.storyFrames.map((duration) => {
    const start = from;
    from += duration;
    return { start, duration };
  });
  const outroFrom = from;

  return (
    <AbsoluteFill style={{ ...fontStyle, background: navy }}>
      <FontLoader />
      <ProgressBar />
      {audioAvailable !== false ? (
        <Audio src={staticFile(`narration-${format}.mp3`)} volume={0.98} />
      ) : null}
      <Sequence from={0} durationInFrames={timeline.introFrames}>
        {vertical ? (
          <PaperVerticalIntro script={script} />
        ) : (
          <Intro script={script} vertical={vertical} />
        )}
      </Sequence>
      {stories.map((story, index) => (
        <Sequence
          key={index}
          from={starts[index].start}
          durationInFrames={starts[index].duration}
        >
          {vertical ? (
            <PaperVerticalStory
              story={story}
              index={index}
              total={stories.length}
              duration={starts[index].duration}
              next={stories[index + 1] || null}
            />
          ) : (
            <Story
              story={story}
              index={index}
              total={stories.length}
              format={format}
              duration={starts[index].duration}
              headlines={headlines.filter(
                (_, headlineIndex) => headlineIndex !== index,
              )}
            />
          )}
        </Sequence>
      ))}
      <Sequence from={outroFrom} durationInFrames={timeline.outroFrames}>
        {vertical ? (
          <PaperVerticalOutro script={script} />
        ) : (
          <Outro script={script} vertical={vertical} />
        )}
      </Sequence>
    </AbsoluteFill>
  );
}
