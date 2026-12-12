// import React, { useState, useEffect, useCallback } from "react";
// import { Link } from "react-router-dom";
// import { getLabQueue, submitLabValues } from "../services/api";

// const TIER_LABEL = {
//   fresh_lab: "Tier 1: Fresh lab",
//   lab_from_history: "Tier 2: Stale lab",
//   sensor_only: "Tier 3: Sensor-only",
// };

// const FIELDS = [
//   { key: "bod", label: "BOD", unit: "mg/L" },
//   { key: "fecal_coliform", label: "Fecal coliform", unit: "MPN/100 ml" },
//   { key: "total_coliform", label: "Total coliform", unit: "MPN/100 ml" },
// ];

// const pretty = (s) =>
//   s ? s.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase()) : "-";
// const pct = (c) => (c == null ? "-" : `${(c * 100).toFixed(1)}%`);
// const emptyForm = () =>
//   Object.fromEntries(FIELDS.flatMap((f) => [[`${f.key}_min`, ""], [`${f.key}_max`, ""]]));

// function errorText(err) {
//   const d = err?.response?.data?.detail;
//   if (Array.isArray(d)) return d.map((x) => x.msg).join("; ");
//   return d || err.message || "Something went wrong";
// }

// const card = {
//   background: "#fff",
//   border: "1px solid #e5e7eb",
//   borderRadius: 10,
//   padding: "14px 18px",
// };
// const th = { textAlign: "left", fontSize: 12, color: "#6b7280", padding: "8px 10px", textTransform: "uppercase" };
// const td = { padding: "10px", borderTop: "1px solid #f3f4f6", fontSize: 14, verticalAlign: "top" };

// function Snapshot({ label, tier, source, confidence }) {
//   return (
//     <span>
//       <span style={{ color: "#6b7280" }}>{label}: </span>
//       {TIER_LABEL[tier] || "-"} &middot; <strong>{pretty(source)}</strong> ({pct(confidence)})
//     </span>
//   );
// }

// function LabForm({ item, onDone }) {
//   const [form, setForm] = useState(emptyForm());
//   const [submitting, setSubmitting] = useState(false);
//   const [error, setError] = useState(null);

//   const set = (k, v) => setForm((f) => ({ ...f, [k]: v }));

//   const submit = async (e) => {
//     e.preventDefault();
//     setError(null);
//     const payload = {};
//     for (const f of FIELDS) {
//       const lo = form[`${f.key}_min`];
//       const hi = form[`${f.key}_max`];
//       if (lo === "" || hi === "") {
//         setError(`Enter both min and max for ${f.label}.`);
//         return;
//       }
//       const a = Number(lo);
//       const b = Number(hi);
//       if (Number.isNaN(a) || Number.isNaN(b) || a < 0 || b < 0) {
//         setError(`${f.label} must be a number of 0 or more.`);
//         return;
//       }
//       if (a > b) {
//         setError(`${f.label}: min cannot be greater than max.`);
//         return;
//       }
//       payload[`${f.key}_min`] = a;
//       payload[`${f.key}_max`] = b;
//     }
//     setSubmitting(true);
//     try {
//       const result = await submitLabValues(item.id, payload);
//       onDone(result);
//     } catch (err) {
//       setError(errorText(err));
//     } finally {
//       setSubmitting(false);
//     }
//   };

//   const input = { width: 90, padding: "5px 8px", border: "1px solid #d1d5db", borderRadius: 6 };

//   return (
//     <form onSubmit={submit} style={{ background: "#f9fafb", borderRadius: 8, padding: 14 }}>
//       <p style={{ margin: "0 0 10px", fontSize: 13, color: "#4b5563" }}>
//         Enter the laboratory results for this station-year (annual min and max).
//       </p>
//       {FIELDS.map((f) => (
//         <div key={f.key} style={{ display: "flex", alignItems: "center", gap: 10, marginBottom: 8 }}>
//           <span style={{ width: 120, fontSize: 14 }}>{f.label}</span>
//           <input type="number" step="any" min="0" placeholder="min" style={input}
//             value={form[`${f.key}_min`]} onChange={(e) => set(`${f.key}_min`, e.target.value)} />
//           <input type="number" step="any" min="0" placeholder="max" style={input}
//             value={form[`${f.key}_max`]} onChange={(e) => set(`${f.key}_max`, e.target.value)} />
//           <span style={{ fontSize: 12, color: "#6b7280" }}>{f.unit}</span>
//         </div>
//       ))}
//       {error && <p style={{ color: "#b91c1c", fontSize: 13, margin: "8px 0" }}>{error}</p>}
//       <button type="submit" disabled={submitting}>
//         {submitting ? "Re-running prediction..." : "Submit lab values"}
//       </button>
//     </form>
//   );
// }

// export default function LabQueuePage() {
//   const [items, setItems] = useState([]);
//   const [loading, setLoading] = useState(true);
//   const [error, setError] = useState(null);
//   const [openId, setOpenId] = useState(null);
//   const [lastResult, setLastResult] = useState(null);

//   const load = useCallback(() => {
//     setLoading(true);
//     getLabQueue()
//       .then((data) => { setItems(data); setError(null); })
//       .catch((err) => setError(errorText(err)))
//       .finally(() => setLoading(false));
//   }, []);

//   useEffect(() => { load(); }, [load]);

//   const pending = items.filter((i) => i.status === "pending");
//   const completed = items.filter((i) => i.status === "completed");

//   const handleDone = (result) => {
//     setLastResult({ ...result, name: items.find((i) => i.id === result.id)?.station_name });
//     setOpenId(null);
//     load();
//   };

//   return (
//     <div style={{ maxWidth: 1000, margin: "0 auto" }}>
//       <h2 style={{ marginBottom: 4 }}>Lab Queue</h2>
//       <p style={{ marginTop: 0, color: "#6b7280" }}>
//         Readings the model would not classify from sensors alone. Enter lab results to upgrade them.
//       </p>

//       <div style={{ display: "flex", gap: 12, margin: "14px 0" }}>
//         <div style={{ ...card, borderLeft: "4px solid #d97706", minWidth: 130, textAlign: "center" }}>
//           <div style={{ fontSize: 26, fontWeight: 700 }}>{pending.length}</div>
//           <div style={{ fontSize: 13, color: "#6b7280" }}>Pending</div>
//         </div>
//         <div style={{ ...card, borderLeft: "4px solid #16a34a", minWidth: 130, textAlign: "center" }}>
//           <div style={{ fontSize: 26, fontWeight: 700 }}>{completed.length}</div>
//           <div style={{ fontSize: 13, color: "#6b7280" }}>Completed</div>
//         </div>
//       </div>

//       {lastResult && (
//         <div style={{ ...card, background: "#ecfdf5", borderColor: "#86efac", marginBottom: 14 }}>
//           <strong>Prediction upgraded{lastResult.name ? `: ${lastResult.name}` : ""} ({lastResult.year})</strong>
//           <div style={{ marginTop: 6, fontSize: 14 }}>
//             <Snapshot label="Before" tier={lastResult.before.tier}
//               source={lastResult.before.predicted_source} confidence={lastResult.before.confidence} />
//           </div>
//           <div style={{ marginTop: 2, fontSize: 14 }}>
//             <Snapshot label="After" tier={lastResult.after.tier}
//               source={lastResult.after.predicted_source} confidence={lastResult.after.confidence} />
//           </div>
//         </div>
//       )}

//       {loading && <p>Loading queue...</p>}
//       {error && <p style={{ color: "#b91c1c" }}>Error: {error}</p>}
//       {!loading && !error && items.length === 0 && (
//         <div style={card}>No readings are waiting for a lab sample.</div>
//       )}

//       {items.length > 0 && (
//         <div style={{ ...card, padding: 0, overflowX: "auto" }}>
//           <table style={{ width: "100%", borderCollapse: "collapse" }}>
//             <thead>
//               <tr>
//                 <th style={th}>Station</th>
//                 <th style={th}>Year</th>
//                 <th style={th}>Confidence</th>
//                 <th style={th}>Status</th>
//                 <th style={th}>Action</th>
//               </tr>
//             </thead>
//             <tbody>
//               {items.map((item) => (
//                 <React.Fragment key={item.id}>
//                   <tr>
//                     <td style={td}>
//                       <Link to={`/stations/${encodeURIComponent(item.station_id)}`}>
//                         {item.station_name || item.station_id}
//                       </Link>
//                     </td>
//                     <td style={td}>{item.year}</td>
//                     <td style={td}>
//                       {item.status === "completed" && item.before
//                         ? `${pct(item.before.confidence)} \u2192 ${pct(item.confidence)}`
//                         : pct(item.confidence)}
//                     </td>
//                     <td style={td}>
//                       <span style={{
//                         padding: "2px 10px", borderRadius: 999, fontSize: 12, fontWeight: 600,
//                         background: item.status === "pending" ? "#fef3c7" : "#dcfce7",
//                         color: item.status === "pending" ? "#92400e" : "#166534",
//                       }}>
//                         {item.status === "pending" ? "Pending" : "Completed"}
//                       </span>
//                     </td>
//                     <td style={td}>
//                       {item.status === "pending" ? (
//                         <button onClick={() => setOpenId(openId === item.id ? null : item.id)}>
//                           {openId === item.id ? "Close" : "Enter lab values"}
//                         </button>
//                       ) : (
//                         <button onClick={() => setOpenId(openId === item.id ? null : item.id)}>
//                           {openId === item.id ? "Hide" : "View result"}
//                         </button>
//                       )}
//                     </td>
//                   </tr>
//                   {openId === item.id && (
//                     <tr>
//                       <td colSpan={5} style={{ ...td, background: "#fff" }}>
//                         {item.status === "pending" ? (
//                           <LabForm item={item} onDone={handleDone} />
//                         ) : (
//                           <div style={{ fontSize: 14, lineHeight: 1.7 }}>
//                             {item.before && (
//                               <div>
//                                 <Snapshot label="Before" tier={item.before.tier}
//                                   source={item.before.predicted_source} confidence={item.before.confidence} />
//                               </div>
//                             )}
//                             <div>
//                               <Snapshot label="After" tier={item.tier}
//                                 source={item.predicted_source} confidence={item.confidence} />
//                             </div>
//                           </div>
//                         )}
//                       </td>
//                     </tr>
//                   )}
//                 </React.Fragment>
//               ))}
//             </tbody>
//           </table>
//         </div>
//       )}
//     </div>
//   );
// }

import React, { useState, useEffect, useCallback } from "react";
import { Link } from "react-router-dom";
import { getLabQueue, submitLabValues } from "../services/api";

const TIERS = {
  fresh_lab: { label: "Tier 1: Fresh lab", bg: "#dcfce7", fg: "#166534", border: "#86efac" },
  lab_from_history: { label: "Tier 2: Stale lab", bg: "#fef3c7", fg: "#92400e", border: "#fcd34d" },
  sensor_only: { label: "Tier 3: Sensor-only", bg: "#dbeafe", fg: "#1e40af", border: "#93c5fd" },
};

const FIELDS = [
  { key: "bod", label: "BOD", unit: "mg/L" },
  { key: "fecal_coliform", label: "Fecal coliform", unit: "MPN/100 ml" },
  { key: "total_coliform", label: "Total coliform", unit: "MPN/100 ml" },
];

const pretty = (s) =>
  s ? s.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase()) : "-";
const pct = (c) => (c == null ? "-" : `${(c * 100).toFixed(1)}%`);
const emptyForm = () =>
  Object.fromEntries(FIELDS.flatMap((f) => [[`${f.key}_min`, ""], [`${f.key}_max`, ""]]));

function errorText(err) {
  const d = err?.response?.data?.detail;
  if (Array.isArray(d)) return d.map((x) => x.msg).join("; ");
  return d || err.message || "Something went wrong";
}

/* ---- styles, modelled on the Action Center cards ---- */
const S = {
  page: { maxWidth: 1100, margin: "0 auto" },
  title: { margin: "0 0 6px", fontSize: 30, fontWeight: 800 },
  subtitle: { margin: "0 0 22px", color: "#6b7280", fontSize: 15 },
  summaryRow: { display: "flex", gap: 14, marginBottom: 28 },
  summary: (color) => ({
    background: "#fff",
    borderRadius: 12,
    borderLeft: `4px solid ${color}`,
    boxShadow: "0 1px 4px rgba(15, 23, 42, 0.10)",
    padding: "18px 26px",
    minWidth: 150,
    textAlign: "center",
  }),
  summaryNum: { fontSize: 28, fontWeight: 800, lineHeight: 1.1 },
  summaryLabel: { fontSize: 14, color: "#6b7280", marginTop: 4 },
  section: { fontSize: 19, fontWeight: 800, margin: "6px 0 14px" },
  card: (color) => ({
    background: "#fff",
    borderRadius: 12,
    borderLeft: `4px solid ${color}`,
    boxShadow: "0 1px 4px rgba(15, 23, 42, 0.10)",
    padding: "18px 22px",
    marginBottom: 16,
  }),
  topRow: { display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 12 },
  name: { fontSize: 19, fontWeight: 700, color: "#0f172a", textDecoration: "none" },
  chipRow: { display: "flex", alignItems: "center", gap: 10, marginTop: 10, flexWrap: "wrap" },
  year: { color: "#6b7280", fontSize: 14 },
  divider: { borderTop: "1px solid #eef0f3", margin: "14px 0 12px" },
  actionRow: { display: "flex", alignItems: "center", gap: 12, flexWrap: "wrap" },
  button: {
    background: "#0e7490",
    color: "#fff",
    border: "none",
    borderRadius: 8,
    padding: "9px 18px",
    fontWeight: 700,
    fontSize: 14,
    cursor: "pointer",
  },
  buttonGhost: {
    background: "#fff",
    color: "#0e7490",
    border: "1px solid #0e7490",
    borderRadius: 8,
    padding: "8px 16px",
    fontWeight: 700,
    fontSize: 14,
    cursor: "pointer",
  },
};

function Chip({ bg, fg, border, children }) {
  return (
    <span style={{
      display: "inline-block", padding: "3px 11px", borderRadius: 8, fontSize: 13,
      fontWeight: 700, background: bg, color: fg, border: border ? `1px solid ${border}` : "none",
    }}>
      {children}
    </span>
  );
}

function TierChip({ tier }) {
  const t = TIERS[tier];
  if (!t) return null;
  return <Chip bg={t.bg} fg={t.fg} border={t.border}>{t.label}</Chip>;
}

function confidenceStyle(c) {
  if (c < 0.6) return { bg: "#fee2e2", fg: "#b91c1c", accent: "#dc2626" };
  return { bg: "#fef3c7", fg: "#92400e", accent: "#d97706" };
}

function Snapshot({ label, tier, source, confidence }) {
  return (
    <div>
      <span style={{ color: "#6b7280" }}>{label}: </span>
      {TIERS[tier]?.label || "-"} &middot; <strong>{pretty(source)}</strong> ({pct(confidence)})
    </div>
  );
}

function LabForm({ item, onDone }) {
  const [form, setForm] = useState(emptyForm());
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState(null);

  const set = (k, v) => setForm((f) => ({ ...f, [k]: v }));

  const submit = async (e) => {
    e.preventDefault();
    setError(null);
    const payload = {};
    for (const f of FIELDS) {
      const lo = form[`${f.key}_min`];
      const hi = form[`${f.key}_max`];
      if (lo === "" || hi === "") {
        setError(`Enter both min and max for ${f.label}.`);
        return;
      }
      const a = Number(lo);
      const b = Number(hi);
      if (Number.isNaN(a) || Number.isNaN(b) || a < 0 || b < 0) {
        setError(`${f.label} must be a number of 0 or more.`);
        return;
      }
      if (a > b) {
        setError(`${f.label}: min cannot be greater than max.`);
        return;
      }
      payload[`${f.key}_min`] = a;
      payload[`${f.key}_max`] = b;
    }
    setSubmitting(true);
    try {
      const result = await submitLabValues(item.id, payload);
      onDone(result);
    } catch (err) {
      setError(errorText(err));
    } finally {
      setSubmitting(false);
    }
  };

  const input = { width: 96, padding: "6px 9px", border: "1px solid #d1d5db", borderRadius: 6 };

  return (
    <form onSubmit={submit} style={{ background: "#f8fafc", borderRadius: 10, padding: 16, marginTop: 14 }}>
      <p style={{ margin: "0 0 12px", fontSize: 13, color: "#4b5563" }}>
        Enter the laboratory results for this station-year (annual min and max).
      </p>
      {FIELDS.map((f) => (
        <div key={f.key} style={{ display: "flex", alignItems: "center", gap: 10, marginBottom: 9, flexWrap: "wrap" }}>
          <span style={{ width: 124, fontSize: 14, fontWeight: 600 }}>{f.label}</span>
          <input type="number" step="any" min="0" placeholder="min" style={input}
            value={form[`${f.key}_min`]} onChange={(e) => set(`${f.key}_min`, e.target.value)} />
          <input type="number" step="any" min="0" placeholder="max" style={input}
            value={form[`${f.key}_max`]} onChange={(e) => set(`${f.key}_max`, e.target.value)} />
          <span style={{ fontSize: 12, color: "#6b7280" }}>{f.unit}</span>
        </div>
      ))}
      {error && <p style={{ color: "#b91c1c", fontSize: 13, margin: "8px 0" }}>{error}</p>}
      <button type="submit" disabled={submitting} style={{ ...S.button, opacity: submitting ? 0.7 : 1, marginTop: 4 }}>
        {submitting ? "Re-running prediction..." : "Submit lab values"}
      </button>
    </form>
  );
}

function PendingCard({ item, open, onToggle, onDone }) {
  const c = confidenceStyle(item.confidence ?? 0);
  return (
    <div style={S.card(c.accent)}>
      <div style={S.topRow}>
        <Link to={`/stations/${encodeURIComponent(item.station_id)}`} style={S.name}>
          {item.station_name || item.station_id}
        </Link>
        <Chip bg={c.bg} fg={c.fg}>{pct(item.confidence)} confidence</Chip>
      </div>
      <div style={S.chipRow}>
        <TierChip tier={item.tier} />
        <span style={S.year}>Year: {item.year}</span>
      </div>
      <div style={S.divider} />
      <div style={S.actionRow}>
        <span style={{ fontSize: 14, color: "#4b5563" }}>Lab sample needed</span>
        <button onClick={onToggle} style={open ? S.buttonGhost : S.button}>
          {open ? "Close" : "Enter lab values"}
        </button>
      </div>
      {open && <LabForm item={item} onDone={onDone} />}
    </div>
  );
}

function CompletedCard({ item, open, onToggle }) {
  return (
    <div style={S.card("#16a34a")}>
      <div style={S.topRow}>
        <Link to={`/stations/${encodeURIComponent(item.station_id)}`} style={S.name}>
          {item.station_name || item.station_id}
        </Link>
        <Chip bg="#dcfce7" fg="#166534">
          {item.before ? `${pct(item.before.confidence)} \u2192 ${pct(item.confidence)}` : pct(item.confidence)}
        </Chip>
      </div>
      <div style={S.chipRow}>
        <TierChip tier={item.tier} />
        <Chip bg="#f1f5f9" fg="#334155">{pretty(item.predicted_source)}</Chip>
        <span style={S.year}>Year: {item.year}</span>
      </div>
      <div style={S.divider} />
      <div style={S.actionRow}>
        <button onClick={onToggle} style={S.buttonGhost}>{open ? "Hide" : "View result"}</button>
      </div>
      {open && (
        <div style={{ fontSize: 14, lineHeight: 1.7, marginTop: 12 }}>
          {item.before && (
            <Snapshot label="Before" tier={item.before.tier}
              source={item.before.predicted_source} confidence={item.before.confidence} />
          )}
          <Snapshot label="After" tier={item.tier} source={item.predicted_source} confidence={item.confidence} />
        </div>
      )}
    </div>
  );
}

export default function LabQueuePage() {
  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [openId, setOpenId] = useState(null);
  const [lastResult, setLastResult] = useState(null);

  const load = useCallback(() => {
    setLoading(true);
    getLabQueue()
      .then((data) => { setItems(data); setError(null); })
      .catch((err) => setError(errorText(err)))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => { load(); }, [load]);

  const pending = items.filter((i) => i.status === "pending");
  const completed = items.filter((i) => i.status === "completed");

  const handleDone = (result) => {
    setLastResult({ ...result, name: items.find((i) => i.id === result.id)?.station_name });
    setOpenId(null);
    load();
  };

  const toggle = (id) => setOpenId(openId === id ? null : id);

  return (
    <div style={S.page}>
      <h2 style={S.title}>Lab Queue</h2>
      <p style={S.subtitle}>
        Readings the model would not classify from sensors alone. Enter lab results to upgrade them.
      </p>

      <div style={S.summaryRow}>
        <div style={S.summary("#d97706")}>
          <div style={S.summaryNum}>{pending.length}</div>
          <div style={S.summaryLabel}>Pending</div>
        </div>
        <div style={S.summary("#16a34a")}>
          <div style={S.summaryNum}>{completed.length}</div>
          <div style={S.summaryLabel}>Completed</div>
        </div>
      </div>

      {lastResult && (
        <div style={{ ...S.card("#16a34a"), background: "#f0fdf4" }}>
          <strong>Prediction upgraded{lastResult.name ? `: ${lastResult.name}` : ""} ({lastResult.year})</strong>
          <div style={{ marginTop: 8, fontSize: 14, lineHeight: 1.7 }}>
            <Snapshot label="Before" tier={lastResult.before.tier}
              source={lastResult.before.predicted_source} confidence={lastResult.before.confidence} />
            <Snapshot label="After" tier={lastResult.after.tier}
              source={lastResult.after.predicted_source} confidence={lastResult.after.confidence} />
          </div>
        </div>
      )}

      {loading && <p>Loading queue...</p>}
      {error && <p style={{ color: "#b91c1c" }}>Error: {error}</p>}
      {!loading && !error && items.length === 0 && (
        <div style={S.card("#9ca3af")}>No readings are waiting for a lab sample.</div>
      )}

      {pending.length > 0 && (
        <>
          <h3 style={S.section}>Pending</h3>
          {pending.map((item) => (
            <PendingCard key={item.id} item={item} open={openId === item.id}
              onToggle={() => toggle(item.id)} onDone={handleDone} />
          ))}
        </>
      )}

      {completed.length > 0 && (
        <>
          <h3 style={{ ...S.section, marginTop: 26 }}>Completed</h3>
          {completed.map((item) => (
            <CompletedCard key={item.id} item={item} open={openId === item.id}
              onToggle={() => toggle(item.id)} />
          ))}
        </>
      )}
    </div>
  );
}