import React from "react";
import {
  AbsoluteFill,
  Audio,
  Img,
  Sequence,
  interpolate,
  spring,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import {getTimeline} from "./timeline";

const navy = "#050b2e";
const red = "#e11d2e";
const redLight = "#ff4d5e";
const muted = "#8fa2ba";
const TODAY = new Intl.DateTimeFormat("en-GB", {
  day: "numeric",
  month: "long",
  year: "numeric",
}).format(new Date());

const clamp01 = (value) => Math.max(0, Math.min(1, value));

const gridStyle = {
  backgroundImage:
    "linear-gradient(rgba(255,255,255,0.035) 1px, transparent 1px), linear-gradient(90deg, rgba(255,255,255,0.035) 1px, transparent 1px)",
  backgroundSize: "64px 64px",
  maskImage: "radial-gradient(circle at 50% 50%, black 0%, transparent 78%)",
  WebkitMaskImage: "radial-gradient(circle at 50% 50%, black 0%, transparent 78%)",
};

const CATEGORY_COLORS = {
  Politics: "#e11d2e",
  Economy: "#2f6bff",
  Local: "#5aa9ff",
  Health: "#ff4d5e",
  Weather: "#1e90ff",
  Technology: "#4b6bff",
  "UK News": "#bcd4ff",
};

const CATEGORY_RULES = [
  ["Politics", /\b(parliament|government|minister|mp|election|labour|conservative|westminster|policy|bill|commons|lords|downing street)\b/i],
  ["Economy", /\b(inflation|econom|bank of england|interest rate|jobs|employment|housing|cost of living|pound|budget|tax|wages|mortgage)\b/i],
  ["Health", /\b(nhs|health|hospital|doctor|medicine|mental health|ambulance|care)\b/i],
  ["Weather", /\b(weather|storm|rain|snow|flood|met office|temperature|heatwave|wind)\b/i],
  ["Technology", /\b(tech|artificial intelligence|\bai\b|software|cyber|google|apple|microsoft|data|online)\b/i],
  ["Local", /\b(manchester|birmingham|leeds|liverpool|glasgow|cardiff|belfast|london|scotland|wales|northern ireland|city|county|council)\b/i],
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
    return new URL(story?.source_url).hostname.replace(/^www\./, "") || "Source";
  } catch {
    return "Source";
  }
}

function BrandMark({size = 56}) {
  return (
    <Img
      src={staticFile("uk-now-logo.png")}
      style={{
        width: size,
        height: size,
        borderRadius: "50%",
        objectFit: "cover",
        flexShrink: 0,
        boxShadow: "0 12px 30px rgba(225,29,46,0.3)",
      }}
    />
  );
}

function Grid() {
  return <AbsoluteFill style={{...gridStyle, opacity: 0.65}} />;
}

function Orbs({vertical, frame}) {
  const t = frame / 30;
  const orbs = [
    {
      size: vertical ? 540 : 760,
      x: 18 + Math.sin(t * 0.6) * 9,
      y: 12 + Math.cos(t * 0.5) * 7,
      color: "rgba(225,29,46,0.24)",
    },
    {
      size: vertical ? 430 : 590,
      x: 78 + Math.cos(t * 0.4) * 7,
      y: 68 + Math.sin(t * 0.7) * 9,
      color: "rgba(60,130,246,0.18)",
    },
    {
      size: vertical ? 320 : 440,
      x: 54 + Math.sin(t * 0.8) * 11,
      y: 36 + Math.cos(t * 0.6) * 8,
      color: "rgba(255,255,255,0.07)",
    },
  ];
  return (
    <AbsoluteFill style={{overflow: "hidden"}}>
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
            filter: "blur(30px)",
          }}
        />
      ))}
    </AbsoluteFill>
  );
}

function StoryBackdrop({story, vertical, duration}) {
  const frame = useCurrentFrame();
  const [failed, setFailed] = React.useState(false);
  const image = story?.image_url;
  const category = categoryFor(story);
  const accent = CATEGORY_COLORS[category] || red;
  const scale = interpolate(frame, [0, Math.max(1, duration)], [1.05, 1.18], {
    extrapolateRight: "clamp",
  });
  const x = interpolate(frame, [0, Math.max(1, duration)], vertical ? [-12, 12] : [-24, 24], {
    extrapolateRight: "clamp",
  });
  const y = interpolate(frame, [0, Math.max(1, duration)], [8, -8], {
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
            transform: `scale(${scale}) translate(${x}px, ${y}px)`,
            opacity: 0.52,
            filter: "saturate(0.9) contrast(1.05)",
          }}
        />
      ) : (
        <>
          <AbsoluteFill
            style={{
              background: `radial-gradient(circle at 74% 26%, ${accent}38 0%, transparent 58%)`,
            }}
          />
          <div
            style={{
              position: "absolute",
              right: vertical ? "-6%" : "0%",
              top: vertical ? "8%" : "5%",
              fontSize: vertical ? 230 : 280,
              fontWeight: 900,
              letterSpacing: -12,
              lineHeight: 0.78,
              color: `${accent}1c`,
              textTransform: "uppercase",
              whiteSpace: "nowrap",
            }}
          >
            {category}
          </div>
          <div
            style={{
              position: "absolute",
              left: vertical ? "8%" : "4%",
              top: vertical ? "18%" : "15%",
              width: vertical ? 340 : 460,
              height: vertical ? 340 : 460,
              borderRadius: "50%",
              border: `2px solid ${accent}40`,
              boxShadow: `inset 0 0 90px ${accent}18`,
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
      <AbsoluteFill
        style={{
          background: vertical
            ? "linear-gradient(180deg, rgba(7,13,23,0.5) 0%, rgba(7,13,23,0.8) 52%, rgba(7,13,23,0.98) 100%)"
            : "linear-gradient(90deg, rgba(7,13,23,0.96) 0%, rgba(7,13,23,0.76) 48%, rgba(7,13,23,0.32) 100%)",
        }}
      />
      <AbsoluteFill
        style={{
          background: `radial-gradient(circle at 72% 28%, ${accent}29, transparent 46%)`,
        }}
      />
    </AbsoluteFill>
  );
}

function ProgressBar() {
  const frame = useCurrentFrame();
  const {durationInFrames} = useVideoConfig();
  const width = Math.min(100, (frame / Math.max(1, durationInFrames - 1)) * 100);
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
          boxShadow: "0 0 18px rgba(225,29,46,0.7)",
        }}
      />
    </div>
  );
}

function TopBar({vertical, index, total}) {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const slide = spring({frame, fps, config: {damping: 18, mass: 0.7}});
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
      <div style={{display: "flex", alignItems: "center", gap: vertical ? 16 : 18}}>
        <BrandMark size={vertical ? 54 : 58} />
        <div>
          <div style={{fontSize: vertical ? 28 : 30, fontWeight: 800, letterSpacing: 2}}>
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
      <div style={{textAlign: "right"}}>
        <div style={{fontSize: vertical ? 17 : 16, color: "#d7e1ee", letterSpacing: 1}}>
          {TODAY}
        </div>
        {total ? (
          <div style={{fontSize: vertical ? 15 : 14, color: muted, marginTop: 6}}>
            REPORT {String(index + 1).padStart(2, "0")} / {String(total).padStart(2, "0")}
          </div>
        ) : null}
      </div>
    </div>
  );
}

function Waveform({vertical}) {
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
      {Array.from({length: bars}).map((_, index) => {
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

function Ticker({headlines, vertical, duration}) {
  const frame = useCurrentFrame();
  const text = (headlines || []).join("  •  ") || "UK NOW Daily Briefing";
  const distance = Math.max(vertical ? 1400 : 2000, text.length * (vertical ? 10 : 9));
  const x = interpolate(frame, [0, Math.max(1, duration)], [vertical ? 1080 : 1920, -distance], {
    extrapolateRight: "clamp",
  });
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
        background: "rgba(7,13,23,0.55)",
        backdropFilter: "blur(10px)",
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
        <span style={{color: red, fontWeight: 800, marginRight: 18}}>MORE HEADLINES</span>
        {text}
      </div>
    </div>
  );
}

function Intro({script, vertical}) {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const mark = spring({frame, fps, config: {damping: 14, mass: 0.8}});
  const line = spring({frame: Math.max(0, frame - 20), fps, config: {damping: 20}});
  const intro = spring({frame: Math.max(0, frame - 24), fps, config: {damping: 18}});
  const words = String(script.title || "UK NOW Daily News").split(" ");
  const stories = Array.isArray(script.stories) ? script.stories : [];
  const categories = [...new Set(stories.map((story) => categoryFor(story)))].slice(0, 4);

  return (
    <AbsoluteFill style={{background: navy, overflow: "hidden", color: "white"}}>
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
              config: {damping: 16, mass: 0.7},
            });
            return (
              <span
                key={index}
                style={{
                  display: "inline-block",
                  marginRight: vertical ? 18 : 22,
                  opacity: clamp01(reveal),
                  transform: `translateY(${interpolate(reveal, [0, 1], [60, 0], {
                    extrapolateRight: "clamp",
                  })}px)`,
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
        <span style={{color: red, fontWeight: 800}}>AI-ASSISTED</span>
        <span>{TODAY}</span>
      </div>
    </AbsoluteFill>
  );
}

function Story({story, index, total, format, duration, headlines}) {
  const vertical = format === "vertical";
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const enter = spring({frame, fps, config: {damping: 18, mass: 0.8}});
  const words = String(story.headline || "").split(" ");
  const source = sourceLabel(story);
  const category = categoryFor(story);
  const accent = CATEGORY_COLORS[category] || red;
  const points = Array.isArray(story.points)
    ? story.points.filter(Boolean).slice(0, vertical ? 2 : 3)
    : [];
  const why = String(story.why_it_matters || "").trim();

  return (
    <AbsoluteFill style={{color: "white", overflow: "hidden"}}>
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
        <div style={{display: "flex", alignItems: "center", gap: 14, opacity: clamp01(enter)}}>
          <div style={{width: vertical ? 54 : 60, height: 4, background: red, borderRadius: 2}} />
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
            textShadow: "0 12px 40px rgba(0,0,0,0.55)",
          }}
        >
          {words.map((word, wordIndex) => {
            const reveal = spring({
              frame: Math.max(0, frame - 8 - wordIndex * 3),
              fps,
              config: {damping: 16, mass: 0.7},
            });
            return (
              <span
                key={wordIndex}
                style={{
                  display: "inline-block",
                  marginRight: vertical ? 14 : 16,
                  opacity: clamp01(reveal),
                  transform: `translateY(${interpolate(reveal, [0, 1], [50, 0], {
                    extrapolateRight: "clamp",
                  })}px)`,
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
              transform: `translateY(${interpolate(enter, [0, 1], [24, 0], {
                extrapolateRight: "clamp",
              })}px)`,
            }}
          >
            {points.map((point, pointIndex) => (
              <div key={pointIndex} style={{display: "flex", alignItems: "flex-start", gap: 14}}>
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
              transform: `translateY(${interpolate(enter, [0, 1], [24, 0], {
                extrapolateRight: "clamp",
              })}px)`,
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
            <span style={{fontSize: vertical ? 24 : 26, lineHeight: 1.35, color: "#c9d6e6"}}>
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
              transform: `translateY(${interpolate(enter, [0, 1], [24, 0], {
                extrapolateRight: "clamp",
              })}px)`,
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
            <span style={{fontSize: 23, lineHeight: 1.35, color: "#c9d6e6"}}>{why}</span>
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

function Outro({script, vertical}) {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const enter = spring({frame, fps, config: {damping: 16}});
  const stories = Array.isArray(script.stories) ? script.stories : [];
  const sources = [...new Set(stories.map((story) => story.source_name).filter(Boolean))];
  const categories = [...new Set(stories.map((story) => categoryFor(story)))].slice(0, 4);

  return (
    <AbsoluteFill style={{background: navy, overflow: "hidden", color: "white"}}>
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
          <BrandMark size={vertical ? 100 : 120} />
        </div>
        <div
          style={{
            marginTop: vertical ? 40 : 36,
            fontSize: 22,
            color: red,
            letterSpacing: 8,
            fontWeight: 800,
            opacity: clamp01(enter),
          }}
        >
          NEXT BRIEFING
        </div>
        <div
          style={{
            marginTop: 16,
            fontSize: vertical ? 17 : 16,
            color: muted,
            letterSpacing: 3,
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
                padding: vertical ? "10px 16px" : "9px 15px",
                borderRadius: 999,
                background: "rgba(255,255,255,0.06)",
                border: "1px solid rgba(201,214,230,0.28)",
                color: "#dbe6f3",
                fontSize: vertical ? 18 : 17,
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
            padding: vertical ? "16px 28px" : "14px 24px",
            borderRadius: 999,
            background: red,
            boxShadow: "0 12px 34px rgba(225,29,46,0.35)",
            opacity: clamp01(enter),
            transform: `scale(${interpolate(enter, [0, 1], [0.9, 1], {
              extrapolateRight: "clamp",
            })})`,
          }}
        >
          <span style={{fontSize: vertical ? 24 : 22}}>▶</span>
          <span style={{fontSize: vertical ? 20 : 18, fontWeight: 900, letterSpacing: 3}}>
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
                padding: "10px 16px",
                borderRadius: 999,
                border: "1px solid rgba(225,29,46,0.35)",
                color: "#dbe6f3",
                fontSize: vertical ? 17 : 16,
                letterSpacing: 1,
              }}
            >
              {source}
            </span>
          ))}
        </div>
        <div
          style={{
            marginTop: vertical ? 50 : 44,
            fontSize: vertical ? 18 : 17,
            color: red,
            letterSpacing: 5,
            fontWeight: 800,
          }}
        >
          BRITAIN, INFORMED.
        </div>
      </AbsoluteFill>
    </AbsoluteFill>
  );
}

export function UKNews({script, format, audioAvailable, audioDurationInSeconds, audioSegments}) {
  const {fps} = useVideoConfig();
  const vertical = format === "vertical";
  const stories = script.stories || [];
  const timeline = getTimeline(script, format, fps, audioDurationInSeconds, audioSegments);
  const headlines = stories.map((story) => story.headline).filter(Boolean);

  let from = timeline.introFrames;
  const starts = timeline.storyFrames.map((duration) => {
    const start = from;
    from += duration;
    return {start, duration};
  });
  const outroFrom = from;

  return (
    <AbsoluteFill style={{background: navy}}>
      <ProgressBar />
      {audioAvailable !== false ? (
        <Audio src={staticFile(`narration-${format}.mp3`)} volume={0.98} />
      ) : null}
      <Sequence from={0} durationInFrames={timeline.introFrames}>
        <Intro script={script} vertical={vertical} />
      </Sequence>
      {stories.map((story, index) => (
        <Sequence
          key={index}
          from={starts[index].start}
          durationInFrames={starts[index].duration}
        >
          <Story
            story={story}
            index={index}
            total={stories.length}
            format={format}
            duration={starts[index].duration}
            headlines={headlines.filter((_, headlineIndex) => headlineIndex !== index)}
          />
        </Sequence>
      ))}
      <Sequence from={outroFrom} durationInFrames={timeline.outroFrames}>
        <Outro script={script} vertical={vertical} />
      </Sequence>
    </AbsoluteFill>
  );
}
