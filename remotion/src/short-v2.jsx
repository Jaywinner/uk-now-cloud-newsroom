import React from "react";
import {
  AbsoluteFill,
  Img,
  interpolate,
  spring,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";

const paper = "#f4f0e8";
const paperLight = "#fbf7ef";
const ink = "#0c1734";
const inkSoft = "#344054";
const inkMuted = "#667085";
const brandRed = "#d92d3a";
const brandRedDeep = "#b31f2c";
const serifFamily = "'DM Serif Display', Georgia, 'Times New Roman', serif";
const GRAIN =
  "url(\"data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='180' height='180'%3E%3Cfilter id='n'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='0.78' numOctaves='4' stitchTiles='stitch'/%3E%3C/filter%3E%3Crect width='100%25' height='100%25' filter='url(%23n)' opacity='0.55'/%3E%3C/svg%3E\")";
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
  const end = Math.max(cut.lastIndexOf("."), cut.lastIndexOf("!"), cut.lastIndexOf("?"));
  if (end > limit * 0.55) return cut.slice(0, end + 1);
  return cut.replace(/\s+\S*$/, "") + "…";
}

function categoryFor(story) {
  return story?.category || "UK News";
}

function sourceLabel(story) {
  if (story?.source_name) return story.source_name;
  try {
    return new URL(story?.source_url).hostname.replace(/^www\./, "") || "Source";
  } catch {
    return "Source";
  }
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
        boxShadow: "0 10px 24px rgba(12,23,52,0.18)",
      }}
    />
  );
}

function editionDate(script) {
  return String(script?.date_label || TODAY).toUpperCase();
}

function PaperTexture() {
  return (
    <>
      <AbsoluteFill
        style={{
          backgroundImage: GRAIN,
          backgroundSize: "180px 180px",
          opacity: 0.035,
          mixBlendMode: "multiply",
        }}
      />
      <AbsoluteFill
        style={{
          backgroundImage:
            "repeating-linear-gradient(0deg, rgba(12,23,52,0.035) 0 1px, transparent 1px 44px)",
          opacity: 0.32,
        }}
      />
      <AbsoluteFill
        style={{
          background:
            "linear-gradient(90deg, rgba(255,255,255,0.32) 0%, transparent 18%, transparent 82%, rgba(12,23,52,0.035) 100%)",
        }}
      />
    </>
  );
}

function VerticalPaperFooter({ script }) {
  return (
    <div
      style={{
        position: "absolute",
        left: 58,
        right: 58,
        bottom: 44,
        height: 146,
        borderTop: "1px solid rgba(12,23,52,0.16)",
        display: "flex",
        alignItems: "flex-end",
        justifyContent: "space-between",
        gap: 20,
      }}
    >
      <div>
        <div
          style={{
            color: "rgba(12,23,52,0.34)",
            fontFamily: serifFamily,
            fontSize: 36,
            lineHeight: 0.9,
          }}
        >
          UK NOW
        </div>
        <div
          style={{
            marginTop: 8,
            color: "rgba(12,23,52,0.42)",
            fontSize: 9,
            fontWeight: 800,
            letterSpacing: 2.4,
          }}
        >
          THE BRIEFING · {editionDate(script)}
        </div>
      </div>
      <div
        style={{
          color: "rgba(12,23,52,0.42)",
          fontSize: 9,
          fontWeight: 800,
          letterSpacing: 2.2,
          textAlign: "right",
        }}
      >
        BRITAIN, INFORMED.
      </div>
    </div>
  );
}

function VerticalMasthead({ script, frame, compact = false }) {
  const enter = spring({
    frame: frame + 1,
    fps: 30,
    config: { damping: 22, mass: 0.8 },
  });
  return (
    <>
      <div
        style={{
          position: "absolute",
          top: compact ? 46 : 58,
          left: 58,
          right: 58,
          display: "flex",
          alignItems: "center",
          gap: 14,
          opacity: clamp01(enter),
          transform: revealTransform(enter, 8),
        }}
      >
        <BrandMark size={compact ? 42 : 50} />
        <div style={{ display: "flex", flexDirection: "column", gap: 3 }}>
          <div
            style={{
              display: "flex",
              alignItems: "baseline",
              gap: 6,
              color: ink,
              fontSize: compact ? 19 : 22,
              fontWeight: 900,
              letterSpacing: 1.2,
              lineHeight: 1,
            }}
          >
            <span>UK</span>
            <span style={{ color: brandRed }}>NOW</span>
          </div>
          <div
            style={{
              fontSize: compact ? 9 : 10,
              fontWeight: 800,
              letterSpacing: 2.8,
              color: inkMuted,
            }}
          >
            THE BRIEFING
          </div>
        </div>
        <div
          style={{
            marginLeft: "auto",
            textAlign: "right",
            display: "flex",
            flexDirection: "column",
            gap: 4,
          }}
        >
          <span
            style={{
              fontSize: compact ? 10 : 11,
              fontWeight: 800,
              letterSpacing: 2.1,
              color: inkSoft,
            }}
          >
            {editionDate(script)}
          </span>
          <span
            style={{
              fontSize: compact ? 9 : 10,
              fontWeight: 800,
              letterSpacing: 2.4,
              color: brandRed,
            }}
          >
            DAILY EDITION
          </span>
        </div>
      </div>
      <div
        style={{
          position: "absolute",
          top: compact ? 116 : 132,
          left: 58,
          right: 58,
          height: 1,
          background: "rgba(12,23,52,0.16)",
        }}
      />
    </>
  );
}

function VerticalPaperStage({ script, frame, children, compact = false }) {
  return (
    <AbsoluteFill style={{ background: ink, overflow: "hidden", color: ink }}>
      <AbsoluteFill
        style={{
          background: `
            radial-gradient(ellipse 80% 55% at 16% 0%, rgba(47,95,208,0.22) 0%, transparent 66%),
            radial-gradient(ellipse 70% 45% at 92% 100%, rgba(217,45,58,0.18) 0%, transparent 68%),
            linear-gradient(160deg, #101d42 0%, #0c1734 56%, #071026 100%)
          `,
        }}
      />
      <div
        style={{
          position: "absolute",
          top: 24,
          left: 24,
          right: 24,
          bottom: 24,
          borderRadius: 28,
          overflow: "hidden",
          background: paper,
          boxShadow:
            "0 32px 90px rgba(0,0,0,0.36), 0 0 0 1px rgba(255,255,255,0.08)",
        }}
      >
        <div
          style={{
            position: "absolute",
            top: 0,
            bottom: 0,
            left: 0,
            width: 9,
            background: brandRed,
          }}
        />
        <PaperTexture />
        <VerticalMasthead script={script} frame={frame} compact={compact} />
        {children}
        <VerticalPaperFooter script={script} />
        <div
          style={{
            position: "absolute",
            top: 0,
            bottom: 0,
            left: 0,
            right: 0,
            zIndex: 40,
            background: ink,
            transform: `translateX(${interpolate(
              spring({ frame, fps: 30, config: { damping: 22, mass: 0.8 } }),
              [0, 1],
              [0, 100],
              { extrapolateRight: "clamp" },
            )}%)`,
            pointerEvents: "none",
          }}
        >
          <div
            style={{
              position: "absolute",
              top: 0,
              bottom: 0,
              right: 0,
              width: 12,
              background: brandRed,
            }}
          />
        </div>
      </div>
    </AbsoluteFill>
  );
}

function PaperBottomBand({ children }) {
  const frame = useCurrentFrame();
  const enter = spring({ frame: frame + 2, fps: 30, config: { damping: 24, mass: 0.8 } });
  return (
    <div
      style={{
        position: "absolute",
        left: 9,
        right: 0,
        bottom: 410,
        height: 480,
        padding: "28px 58px 28px 88px",
        background: ink,
        color: paper,
        display: "flex",
        alignItems: "center",
        gap: 24,
        boxShadow: "0 -1px 0 rgba(255,255,255,0.10)",
        transform: revealTransform(enter, 26),
      }}
    >
      <div
        style={{
          position: "absolute",
          top: 0,
          left: 0,
          right: 0,
          height: 3,
          background: brandRed,
        }}
      />
      {children}
    </div>
  );
}

export function VerticalRail({ total, active }) {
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
        bottom: 352,
        pointerEvents: "none",
      }}
    >
      <div style={{ display: "flex", gap: 8 }}>
        {Array.from({ length: count }).map((_, index) => (
          <div
            key={index}
            style={{
              flex: 1,
              height: 4,
              borderRadius: 999,
              background: index <= active ? brandRed : "rgba(12,23,52,0.16)",
            }}
          />
        ))}
      </div>
      <div
        style={{
          marginTop: 14,
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          gap: 14,
        }}
      >
        <span
          style={{
            fontSize: 12,
            color: brandRed,
            letterSpacing: 2.4,
            fontWeight: 900,
          }}
        >
          UK NOW · THE BRIEFING
        </span>
        <span
          style={{
            fontSize: 12,
            color: inkMuted,
            letterSpacing: 2,
            fontWeight: 700,
          }}
        >
          {label}
        </span>
      </div>
    </div>
  );
}

export function PaperVerticalIntro({ script }) {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const stories = Array.isArray(script.stories) ? script.stories : [];
  const top = stories[0] || {};
  const title =
    script.short_hook ||
    script.short_title ||
    top.headline ||
    script.title ||
    "UK NOW Daily News";
  const words = String(title).split(/\s+/).filter(Boolean);
  const titleSize = words.length > 12 ? 78 : words.length > 9 ? 88 : 100;
  const categories = [...new Set(stories.map((story) => categoryFor(story)))].slice(0, 3);
  const subline = String(script.short_intro || script.intro || "").trim();
  const enter = spring({ frame: frame + 1, fps, config: { damping: 22, mass: 0.8 } });
  const rule = spring({ frame: frame + 2, fps, config: { damping: 24, mass: 0.7 } });

  return (
    <VerticalPaperStage script={script} frame={frame}>
      <div
        style={{
          position: "absolute",
          right: 38,
          bottom: 960,
          fontFamily: serifFamily,
          fontSize: 270,
          lineHeight: 0.7,
          color: "rgba(217,45,58,0.055)",
          pointerEvents: "none",
        }}
      >
        60
      </div>
      <div
        style={{
          position: "absolute",
          left: 97,
          right: 97,
          top: 228,
          bottom: 920,
          display: "flex",
          flexDirection: "column",
        }}
      >
        <div
          style={{
            display: "flex",
            alignItems: "center",
            gap: 12,
            opacity: clamp01(enter),
            transform: revealTransform(enter, 10),
          }}
        >
          <span
            style={{
              display: "block",
              width: interpolate(rule, [0, 1], [0, 34], {
                extrapolateRight: "clamp",
              }),
              height: 3,
              background: brandRed,
            }}
          />
          <span
            style={{
              fontSize: 12,
              fontWeight: 900,
              letterSpacing: 3.1,
              color: brandRed,
            }}
          >
            THE 60-SECOND BRIEFING
          </span>
        </div>

        <div
          style={{
            marginTop: 22,
            maxWidth: 860,
            color: ink,
            fontFamily: serifFamily,
            fontSize: titleSize,
            fontWeight: 400,
            lineHeight: 0.96,
            letterSpacing: -2,
            overflowWrap: "break-word",
          }}
        >
          {words.map((word, index) => {
            const reveal = spring({
              frame: frame + 4 - index * 0.8,
              fps,
              config: { damping: 22, mass: 0.65 },
            });
            return (
              <span
                key={index}
                style={{
                  display: "inline-block",
                  marginRight: 13,
                  paddingBottom: 4,
                  opacity: clamp01(reveal),
                  transform: revealTransform(reveal, 38),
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
              marginTop: 24,
              maxWidth: 790,
              color: inkSoft,
              fontSize: 30,
              fontWeight: 500,
              lineHeight: 1.42,
              opacity: clamp01(
                spring({ frame: frame - 8, fps, config: { damping: 24 } }),
              ),
            }}
          >
            {subline}
          </div>
        ) : null}

        <div
          style={{
            marginTop: 28,
            display: "flex",
            alignItems: "center",
            gap: 14,
            flexWrap: "wrap",
          }}
        >
          <div style={{ display: "flex", alignItems: "baseline", gap: 10 }}>
            <span
              style={{
                fontFamily: serifFamily,
                fontSize: 50,
                lineHeight: 1,
                color: brandRed,
              }}
            >
              {String(stories.length).padStart(2, "0")}
            </span>
            <span
              style={{
                fontSize: 11,
                color: inkMuted,
                letterSpacing: 2.8,
                fontWeight: 900,
              }}
            >
              {stories.length === 1 ? "STORY" : "STORIES"}
            </span>
          </div>
          <span style={{ width: 1, height: 26, background: "rgba(12,23,52,0.18)" }} />
          {categories.map((category) => (
            <span
              key={category}
              style={{
                padding: "8px 13px",
                borderRadius: 999,
                border: "1px solid rgba(12,23,52,0.18)",
                background: "rgba(255,255,255,0.36)",
                color: inkSoft,
                fontSize: 13,
                fontWeight: 700,
                letterSpacing: 0.6,
              }}
            >
              {category}
            </span>
          ))}
        </div>

      </div>
      <PaperBottomBand>
        <div style={{ flex: 1, minWidth: 0 }}>
          <div style={{ fontSize: 11, color: "#ff9aa3", letterSpacing: 3, fontWeight: 900 }}>
            IN THIS BRIEFING
          </div>
          <div style={{ marginTop: 12, display: "flex", flexDirection: "column" }}>
            {stories.map((story, index) => (
              <div
                key={index}
                style={{
                  display: "flex",
                  alignItems: "baseline",
                  gap: 12,
                  padding: "9px 0",
                  borderTop: index ? "1px solid rgba(255,255,255,0.13)" : "none",
                }}
              >
                <span style={{ width: 22, color: "#ff9aa3", fontFamily: serifFamily, fontSize: 16 }}>
                  {String(index + 1).padStart(2, "0")}
                </span>
                <span style={{ color: paper, fontSize: 21, fontWeight: 600, lineHeight: 1.25 }}>
                  {displayHeadline(story)}
                </span>
              </div>
            ))}
          </div>
        </div>
        <div
          style={{
            width: 168,
            flexShrink: 0,
            borderLeft: "1px solid rgba(255,255,255,0.18)",
            paddingLeft: 22,
            display: "flex",
            flexDirection: "column",
            justifyContent: "center",
          }}
        >
          <div style={{ fontFamily: serifFamily, fontSize: 86, lineHeight: 0.8, color: brandRed }}>
            {String(stories.length).padStart(2, "0")}
          </div>
          <div style={{ marginTop: 8, fontSize: 11, letterSpacing: 2.4, fontWeight: 900, color: paper }}>
            STORIES
          </div>
          <div style={{ marginTop: 3, fontSize: 10, letterSpacing: 2, color: "#aebbd0" }}>
            60 SECONDS
          </div>
        </div>
      </PaperBottomBand>
      <VerticalRail total={stories.length} active={-1} />
    </VerticalPaperStage>
  );
}

export function PaperVerticalStory({ story, index, total, duration, next }) {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const enter = spring({ frame: frame + 1, fps, config: { damping: 22, mass: 0.8 } });
  const words = String(story.headline || "").split(/\s+/).filter(Boolean);
  const headlineSize =
    words.length > 14 ? 52 : words.length > 11 ? 58 : words.length > 8 ? 66 : 76;
  const source = sourceLabel(story);
  const category = categoryFor(story);
  const points = Array.isArray(story.points) ? story.points.filter(Boolean) : [];
  const stem = (word) => word.replace(/(ing|ed|es|s)$/, "");
  const headlineText = String(story.headline || "").trim();
  const headlineWords = new Set(
    (headlineText.toLowerCase().match(/[a-z0-9]+/g) || []).map(stem),
  );
  const rawPoint = trimToSentence(points[0], 150);
  const pointWords = (String(rawPoint || "").toLowerCase().match(/[a-z0-9]+/g) || []).map(stem);
  const point =
    rawPoint && !pointWords.every((word) => headlineWords.has(word)) ? rawPoint : "";
  const why = trimToSentence(story.why_it_matters, 130);
  const context = !point && !why ? trimToSentence(story.summary, 150) : "";
  const detailReveal = spring({
    frame: Math.max(0, frame - Math.round(duration * 0.03)),
    fps,
    config: { damping: 24 },
  });
  const whyReveal = spring({
    frame: Math.max(0, frame - Math.round(duration * 0.10)),
    fps,
    config: { damping: 24 },
  });
  const rule = spring({ frame: frame + 2, fps, config: { damping: 24, mass: 0.7 } });

  return (
    <VerticalPaperStage script={{ ...story, stories: [story] }} frame={frame} compact>
      <div
        style={{
          position: "absolute",
          right: 46,
          top: 152,
          fontFamily: serifFamily,
          fontSize: 196,
          lineHeight: 1,
          color: "rgba(217,45,58,0.075)",
          pointerEvents: "none",
        }}
      >
        {String(index + 1).padStart(2, "0")}
      </div>
      <div
        style={{
          position: "absolute",
          left: 97,
          right: 97,
          top: 198,
          bottom: 920,
          display: "flex",
          flexDirection: "column",
          justifyContent: "center",
        }}
      >
        <div
          style={{
            display: "flex",
            alignItems: "center",
            gap: 12,
            opacity: clamp01(enter),
            transform: revealTransform(enter, 10),
          }}
        >
          <span
            style={{
              padding: "8px 13px",
              borderRadius: 999,
              background: brandRed,
              color: paperLight,
              fontSize: 12,
              fontWeight: 900,
              letterSpacing: 1.4,
              textTransform: "uppercase",
            }}
          >
            {category}
          </span>
          <span style={{ fontSize: 12, color: inkMuted, letterSpacing: 2.1, fontWeight: 800 }}>
            REPORT {String(index + 1).padStart(2, "0")} / {String(total).padStart(2, "0")}
          </span>
          <span
            style={{
              marginLeft: "auto",
              maxWidth: 300,
              overflow: "hidden",
              textOverflow: "ellipsis",
              whiteSpace: "nowrap",
              fontSize: 12,
              color: inkSoft,
              letterSpacing: 1.2,
              fontWeight: 700,
              textTransform: "uppercase",
            }}
          >
            {source}
          </span>
        </div>

        <div
          style={{
            marginTop: 34,
            maxWidth: 820,
            color: ink,
            fontFamily: serifFamily,
            fontSize: headlineSize,
            fontWeight: 400,
            lineHeight: 0.97,
            letterSpacing: -1.7,
            overflowWrap: "break-word",
          }}
        >
          {words.map((word, wordIndex) => {
            const reveal = spring({
              frame: frame + 5 - wordIndex * 0.7,
              fps,
              config: { damping: 22, mass: 0.65 },
            });
            return (
              <span
                key={wordIndex}
                style={{
                  display: "inline-block",
                  marginRight: 11,
                  paddingBottom: 4,
                  opacity: clamp01(reveal),
                  transform: revealTransform(reveal, 32),
                }}
              >
                {word}
              </span>
            );
          })}
        </div>

        <div
          style={{
            marginTop: 26,
            width: interpolate(rule, [0, 1], [0, 74], { extrapolateRight: "clamp" }),
            height: 4,
            background: brandRed,
          }}
        />

        {point ? (
          <div
            style={{
              marginTop: 24,
              opacity: clamp01(detailReveal),
              transform: revealTransform(detailReveal, 14),
            }}
          >
            <div
              style={{
                fontSize: 11,
                color: brandRed,
                letterSpacing: 3,
                fontWeight: 900,
              }}
            >
              THE DETAIL
            </div>
            <div
              style={{
                marginTop: 9,
                color: inkSoft,
                fontSize: 32,
                fontWeight: 500,
                lineHeight: 1.43,
              }}
            >
              {point}
            </div>
          </div>
        ) : null}

        {why ? (
          <div
            style={{
              marginTop: 24,
              padding: "22px 25px 23px",
              borderRadius: 16,
              background: ink,
              color: paper,
              transform: revealTransform(whyReveal, 16),
            }}
          >
            <div
              style={{
                fontSize: 11,
                color: "#ff9aa3",
                letterSpacing: 3,
                fontWeight: 900,
              }}
            >
              WHY IT MATTERS
            </div>
            <div
              style={{
                marginTop: 9,
                color: paper,
                fontSize: 28,
                fontWeight: 500,
                lineHeight: 1.42,
              }}
            >
              {why}
            </div>
          </div>
        ) : null}

        {context ? (
          <div style={{ marginTop: 22 }}>
            <div
              style={{
                fontSize: 11,
                color: brandRed,
                letterSpacing: 3,
                fontWeight: 900,
              }}
            >
              CONTEXT
            </div>
            <div
              style={{
                marginTop: 9,
                color: inkSoft,
                fontSize: 28,
                lineHeight: 1.45,
              }}
            >
              {context}
            </div>
          </div>
        ) : null}

      </div>
      <PaperBottomBand>
        <div style={{ flex: 1, minWidth: 0 }}>
          <div style={{ fontSize: 11, color: "#ff9aa3", letterSpacing: 3, fontWeight: 900 }}>
            {next ? "UP NEXT" : "THAT'S THE BRIEFING"}
          </div>
          <div style={{ marginTop: 10, color: paper, fontFamily: serifFamily, fontSize: 31, lineHeight: 1.08 }}>
            {next ? displayHeadline(next) : "Britain, informed."}
          </div>
          <div style={{ marginTop: 14, fontSize: 10, color: "#aebbd0", letterSpacing: 1.8, fontWeight: 700 }}>
            AI-ASSISTED · SOURCE CITED
          </div>
        </div>
        <div
          style={{
            width: 156,
            flexShrink: 0,
            borderLeft: "1px solid rgba(255,255,255,0.18)",
            paddingLeft: 22,
            display: "flex",
            flexDirection: "column",
            justifyContent: "center",
          }}
        >
          <div style={{ fontFamily: serifFamily, fontSize: 88, lineHeight: 0.8, color: brandRed }}>
            {String(index + 1).padStart(2, "0")}
          </div>
          <div style={{ marginTop: 8, fontSize: 10, letterSpacing: 2.2, fontWeight: 900, color: paper }}>
            REPORT / {String(total).padStart(2, "0")}
          </div>
        </div>
      </PaperBottomBand>
      <VerticalRail total={total} active={index} />
    </VerticalPaperStage>
  );
}

export function PaperVerticalOutro({ script }) {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const enter = spring({ frame: frame + 1, fps, config: { damping: 22, mass: 0.8 } });
  const stories = Array.isArray(script.stories) ? script.stories : [];
  const sources = [...new Set(stories.map((story) => story.source_name).filter(Boolean))].slice(0, 3);
  const outro = String(script.outro || "").trim();
  const isResearch = /research/i.test(`${script.title || ""} ${outro}`);
  const commentQuestion =
    String(script.comment_question || "").trim() ||
    (isResearch ? "Which research topic should we cover next?" : "Which UK story should we cover next?");
  const followLine = isResearch ? "FOR DAILY RESEARCH BRIEFINGS" : "FOR DAILY UK BRIEFINGS";

  return (
    <VerticalPaperStage script={script} frame={frame}>
      <div
        style={{
          position: "absolute",
          left: 78,
          top: 238,
          fontFamily: serifFamily,
          fontSize: 260,
          lineHeight: 0.7,
          color: "rgba(217,45,58,0.10)",
          pointerEvents: "none",
        }}
      >
        “
      </div>
      <div
        style={{
          position: "absolute",
          right: 60,
          bottom: 940,
          fontFamily: serifFamily,
          fontSize: 380,
          lineHeight: 0.65,
          color: "rgba(217,45,58,0.055)",
          pointerEvents: "none",
        }}
      >
        ?
      </div>
      <div
        style={{
          position: "absolute",
          left: 140,
          right: 140,
          top: 300,
          bottom: 900,
          display: "flex",
          flexDirection: "column",
          alignItems: "flex-start",
          justifyContent: "center",
          gap: 24,
        }}
      >
        <div
          style={{
            fontSize: 12,
            color: brandRed,
            letterSpacing: 3.4,
            fontWeight: 900,
            opacity: clamp01(enter),
            transform: revealTransform(enter, 10),
          }}
        >
          THAT'S THE BRIEFING
        </div>
        <div
          style={{
            color: ink,
            fontFamily: serifFamily,
            fontSize: 112,
            fontWeight: 400,
            lineHeight: 0.92,
            letterSpacing: -2.6,
            opacity: clamp01(enter),
            transform: revealTransform(enter, 24),
          }}
        >
          Your turn.
        </div>
        <div
          style={{
            maxWidth: 820,
            color: inkSoft,
            fontSize: 34,
            fontWeight: 500,
            lineHeight: 1.38,
            textWrap: "balance",
            opacity: clamp01(
              spring({ frame: frame - 8, fps, config: { damping: 24 } }),
            ),
          }}
        >
          {commentQuestion}
        </div>
        <div
          style={{
            marginTop: 4,
            display: "flex",
            flexDirection: "column",
            alignItems: "flex-start",
            gap: 12,
          }}
        >
          <div
            style={{
              display: "inline-flex",
              alignItems: "center",
              gap: 12,
              padding: "17px 30px",
              borderRadius: 999,
              background: brandRed,
              color: paperLight,
              boxShadow: "0 14px 34px rgba(217,45,58,0.26)",
              fontSize: 21,
              fontWeight: 900,
              letterSpacing: 2.6,
            }}
          >
            <span style={{ fontSize: 24 }}>▶</span>
            FOLLOW UK NOW
          </div>
          <div
            style={{
              fontSize: 15,
              color: brandRedDeep,
              letterSpacing: 2.2,
              fontWeight: 900,
            }}
          >
            {followLine}
          </div>
          <div style={{ fontSize: 17, color: inkMuted }}>
            AND COMMENT YOUR ANSWER BELOW
          </div>
        </div>
      </div>
      <PaperBottomBand>
        <div style={{ flex: 1, minWidth: 0 }}>
          <div style={{ fontSize: 11, color: "#ff9aa3", letterSpacing: 3, fontWeight: 900 }}>
            SOURCES
          </div>
          <div style={{ marginTop: 10, color: paper, fontSize: 16, lineHeight: 1.5, fontWeight: 600 }}>
            {sources.length ? sources.join(" · ").toUpperCase() : "UK NOW NEWSROOM"}
          </div>
        </div>
        <div
          style={{
            width: 190,
            flexShrink: 0,
            borderLeft: "1px solid rgba(255,255,255,0.18)",
            paddingLeft: 22,
            display: "flex",
            flexDirection: "column",
            justifyContent: "center",
          }}
        >
          <div style={{ color: paper, fontFamily: serifFamily, fontSize: 30, lineHeight: 1.0 }}>
            Britain,
            <br />
            informed.
          </div>
        </div>
      </PaperBottomBand>
      <VerticalRail total={stories.length} active={stories.length} />
    </VerticalPaperStage>
  );
}
