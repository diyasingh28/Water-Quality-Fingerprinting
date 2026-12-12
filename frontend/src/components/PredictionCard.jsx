// import React from "react";
// import { Link } from "react-router-dom";

// // Tier names match PredictionResponse in schemas.py
// const TIERS = {
//   fresh_lab: {
//     label: "Tier 1: Fresh lab",
//     hint: "BOD and coliform values were supplied with this reading",
//     bg: "#dcfce7", fg: "#166534", border: "#86efac",
//   },
//   lab_from_history: {
//     label: "Tier 2: Stale lab",
//     hint: "BOD and coliform values were copied from an earlier record",
//     bg: "#fef3c7", fg: "#92400e", border: "#fcd34d",
//   },
//   sensor_only: {
//     label: "Tier 3: Sensor-only",
//     hint: "No lab values available - sensors only",
//     bg: "#dbeafe", fg: "#1e40af", border: "#93c5fd",
//   },
// };

// const ABSTAIN_THRESHOLD = 0.8;
// const MAX_AGE_SCALE = 4; // years shown on the staleness bar

// function TierBadge({ tier }) {
//   const t = TIERS[tier];
//   if (!t) return null; // older readings have no tier -> no badge
//   return (
//     <span
//       title={t.hint}
//       style={{
//         display: "inline-block",
//         padding: "3px 10px",
//         borderRadius: 999,
//         fontSize: 12,
//         fontWeight: 600,
//         background: t.bg,
//         color: t.fg,
//         border: `1px solid ${t.border}`,
//       }}
//     >
//       {t.label}
//     </span>
//   );
// }

// function StalenessMeter({ year, labSourceYear }) {
//   if (labSourceYear == null || year == null) return null;
//   const age = year - labSourceYear;
//   const color = age <= 1 ? "#16a34a" : age === 2 ? "#d97706" : "#dc2626";
//   const fill = Math.min(Math.max(age, 0), MAX_AGE_SCALE) / MAX_AGE_SCALE * 100;
//   const ageText =
//     age > 0 ? `${age} year${age === 1 ? "" : "s"} old` : "from a different year";

//   return (
//     <div style={{ marginTop: 10 }}>
//       <p style={{ margin: "0 0 4px", fontSize: 13 }}>
//         Lab values from <strong>{labSourceYear}</strong> ({ageText})
//       </p>
//       <div style={{ height: 6, background: "#e5e7eb", borderRadius: 3, overflow: "hidden" }}>
//         <div style={{ width: `${Math.max(fill, 8)}%`, height: "100%", background: color }} />
//       </div>
//       {age >= 3 && (
//         <p style={{ margin: "6px 0 0", fontSize: 12, color: "#b91c1c" }}>
//           Lab data may be outdated. Consider taking a fresh sample.
//         </p>
//       )}
//     </div>
//   );
// }

// function AbstainCard({ confidencePct }) {
//   return (
//     <div
//       style={{
//         background: "#f3f4f6",
//         border: "1px dashed #9ca3af",
//         borderRadius: 8,
//         padding: "12px 14px",
//         marginTop: 8,
//       }}
//     >
//       <p style={{ margin: 0, fontWeight: 700, color: "#374151" }}>
//         Not enough evidence. Lab sample needed
//       </p>
//       <p style={{ margin: "6px 0 10px", fontSize: 13, color: "#4b5563" }}>
//         Sensor-only confidence is {confidencePct}%, below the{" "}
//         {Math.round(ABSTAIN_THRESHOLD * 100)}% threshold. A lab sample (BOD, fecal
//         and total coliform) is needed before this station can be classified.
//       </p>
//       <div style={{ position: "relative", height: 8, background: "#e5e7eb", borderRadius: 4 }}>
//         <div
//           style={{
//             width: `${confidencePct}%`,
//             height: "100%",
//             background: "#9ca3af",
//             borderRadius: 4,
//           }}
//         />
//         <div
//           title="80% threshold"
//           style={{
//             position: "absolute",
//             left: `${ABSTAIN_THRESHOLD * 100}%`,
//             top: -3,
//             width: 2,
//             height: 14,
//             background: "#111827",
//           }}
//         />
//       </div>
//       <p style={{ margin: "10px 0 0", fontSize: 13 }}>
//         <Link to="/lab-queue">View in Lab Queue &rarr;</Link>
//       </p>
//     </div>
//   );
// }

// export default function PredictionCard({ prediction }) {
//   if (!prediction) return null;

//   const confidencePct = Math.round((prediction.confidence || 0) * 100);
//   const abstained = prediction.needs_lab_sample === true;

//   return (
//     <div className="prediction-card">
//       <h3>Predicted Pollution Source</h3>

//       {prediction.tier && (
//         <div style={{ marginBottom: 8 }}>
//           <TierBadge tier={prediction.tier} />
//         </div>
//       )}

//       {abstained ? (
//         <AbstainCard confidencePct={confidencePct} />
//       ) : (
//         <>
//           <p className="prediction-source">{prediction.predicted_source}</p>
//           <div className="confidence-bar-track">
//             <div className="confidence-bar-fill" style={{ width: `${confidencePct}%` }} />
//           </div>
//           <p className="confidence-label">{confidencePct}% confidence</p>
//           {prediction.tier === "lab_from_history" && (
//             <StalenessMeter year={prediction.year} labSourceYear={prediction.lab_source_year} />
//           )}
//         </>
//       )}
//     </div>
//   );
// }

import React from "react";
import { Link } from "react-router-dom";

// Tier names match PredictionResponse in schemas.py
const TIERS = {
  fresh_lab: {
    label: "Tier 1: Fresh lab",
    hint: "BOD and coliform values were supplied with this reading",
    bg: "#dcfce7", fg: "#166534", border: "#86efac",
  },
  lab_from_history: {
    label: "Tier 2: Stale lab",
    hint: "BOD and coliform values were copied from an earlier record",
    bg: "#fef3c7", fg: "#92400e", border: "#fcd34d",
  },
  sensor_only: {
    label: "Tier 3: Sensor-only",
    hint: "No lab values available - sensors only",
    bg: "#dbeafe", fg: "#1e40af", border: "#93c5fd",
  },
};

const ABSTAIN_THRESHOLD = 0.8;
const MAX_AGE_SCALE = 4; // years shown on the staleness bar

function TierBadge({ tier }) {
  const t = TIERS[tier];
  if (!t) return null; // older readings have no tier -> no badge
  return (
    <span
      title={t.hint}
      style={{
        display: "inline-block",
        padding: "3px 10px",
        borderRadius: 999,
        fontSize: 12,
        fontWeight: 600,
        background: t.bg,
        color: t.fg,
        border: `1px solid ${t.border}`,
      }}
    >
      {t.label}
    </span>
  );
}

function StalenessMeter({ year, labSourceYear }) {
  if (labSourceYear == null || year == null) return null;
  const age = year - labSourceYear;
  const color = age <= 1 ? "#16a34a" : age === 2 ? "#d97706" : "#dc2626";
  const fill = Math.min(Math.max(age, 0), MAX_AGE_SCALE) / MAX_AGE_SCALE * 100;
  const ageText =
    age > 0 ? `${age} year${age === 1 ? "" : "s"} old` : "from a different year";

  return (
    <div style={{ marginTop: 10 }}>
      <p style={{ margin: "0 0 4px", fontSize: 13 }}>
        Lab values from <strong>{labSourceYear}</strong> ({ageText})
      </p>
      <div style={{ height: 6, background: "#e5e7eb", borderRadius: 3, overflow: "hidden" }}>
        <div style={{ width: `${Math.max(fill, 8)}%`, height: "100%", background: color }} />
      </div>
      {age >= 3 && (
        <p style={{ margin: "6px 0 0", fontSize: 12, color: "#b91c1c" }}>
          Lab data may be outdated. Consider taking a fresh sample.
        </p>
      )}
    </div>
  );
}

function AbstainCard({ confidence }) {
  const confidencePct = Math.round(confidence * 100);
  const confidenceText = (confidence * 100).toFixed(1);
  return (
    <div
      style={{
        background: "#f3f4f6",
        border: "1px dashed #9ca3af",
        borderRadius: 8,
        padding: "12px 14px",
        marginTop: 8,
      }}
    >
      <p style={{ margin: 0, fontWeight: 700, color: "#374151" }}>
        Not enough evidence. Lab sample needed
      </p>
      <p style={{ margin: "6px 0 10px", fontSize: 13, color: "#4b5563" }}>
        Sensor-only confidence is {confidenceText}%, below the{" "}
        {Math.round(ABSTAIN_THRESHOLD * 100)}% threshold. A lab sample (BOD, fecal
        and total coliform) is needed before this station can be classified.
      </p>
      <div style={{ position: "relative", height: 8, background: "#e5e7eb", borderRadius: 4 }}>
        <div
          style={{
            width: `${confidencePct}%`,
            height: "100%",
            background: "#9ca3af",
            borderRadius: 4,
          }}
        />
        <div
          title="80% threshold"
          style={{
            position: "absolute",
            left: `${ABSTAIN_THRESHOLD * 100}%`,
            top: -3,
            width: 2,
            height: 14,
            background: "#111827",
          }}
        />
      </div>
      <p style={{ margin: "10px 0 0", fontSize: 13 }}>
        <Link to="/lab-queue">View in Lab Queue &rarr;</Link>
      </p>
    </div>
  );
}

export default function PredictionCard({ prediction }) {
  if (!prediction) return null;

  const confidencePct = Math.round((prediction.confidence || 0) * 100);
  const abstained = prediction.needs_lab_sample === true;

  return (
    <div className="prediction-card">
      <h3>Predicted Pollution Source</h3>

      {prediction.tier && (
        <div style={{ marginBottom: 8 }}>
          <TierBadge tier={prediction.tier} />
        </div>
      )}

      {abstained ? (
        <AbstainCard confidence={prediction.confidence || 0} />
      ) : (
        <>
          <p className="prediction-source">{prediction.predicted_source}</p>
          <div className="confidence-bar-track">
            <div className="confidence-bar-fill" style={{ width: `${confidencePct}%` }} />
          </div>
          <p className="confidence-label">{confidencePct}% confidence</p>
          {prediction.tier === "lab_from_history" && (
            <StalenessMeter year={prediction.year} labSourceYear={prediction.lab_source_year} />
          )}
        </>
      )}
    </div>
  );
}