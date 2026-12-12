import React, { useState } from "react";
import { useParams, Link } from "react-router-dom";
import PredictionCard from "../components/PredictionCard";
//import ShapChart from "../components/ShapChart";
import TrendChart from "../components/TrendChart";
import { useStationHistory } from "../hooks/useStationData";
import { explainSample } from "../services/api";
import ShapWaterfall from "../components/ShapWaterfall";
import CategoryRangeTable from "../components/CategoryRangeTable";
import TreatmentRecommendations from "../components/TreatmentRecommendations";
import AnomalyBanner from "../components/AnomalyBanner";

export default function StationDetail() {
  const { stationId } = useParams();
  const { history, loading, error } = useStationHistory(stationId);
  const [explanation, setExplanation] = useState(null);
  const [explaining, setExplaining] = useState(false);
  const [explainError, setExplainError] = useState(null);

  // history is ordered newest-first (see routes_history.py), so [0] is
  // the latest real reading for this station -- no more dummy values.
  const latest = history && history.length > 0 ? history[0] : null;

  // Older readings of this station that the model could not classify and that
  // are still waiting for a lab sample (the latest one is shown by the card).
  const pendingOlder = (history || []).filter(
    (h) => h.lab_status === "pending" && h !== latest
  );

  const handleExplainLatest = async () => {
    if (!latest) return;
    setExplaining(true);
    setExplainError(null);
    try {
      const result = await explainSample({
        station_id: latest.station_id,
        year: latest.year,
        ph_min: latest.ph_min, ph_max: latest.ph_max,
        dissolved_oxygen_min: latest.dissolved_oxygen_min, dissolved_oxygen_max: latest.dissolved_oxygen_max,
        bod_min: latest.bod_min, bod_max: latest.bod_max,
        conductivity_min: latest.conductivity_min, conductivity_max: latest.conductivity_max,
        nitrate_min: latest.nitrate_min, nitrate_max: latest.nitrate_max,
        fecal_coliform_min: latest.fecal_coliform_min, fecal_coliform_max: latest.fecal_coliform_max,
        total_coliform_min: latest.total_coliform_min, total_coliform_max: latest.total_coliform_max,
        temperature_min: latest.temperature_min, temperature_max: latest.temperature_max,
      });
      setExplanation(result);
    } catch (err) {
      const detail = err?.response?.data?.detail || err.message;
      setExplainError(detail);
      console.error(err);
    } finally {
      setExplaining(false);
    }
  };

  return (
    <div className="station-detail-page">
      <Link to="/" className="back-link">&larr; Back to Dashboard</Link>
      <h2>{latest?.station_name || `Station: ${stationId}`}</h2>

      {loading && <p>Loading history...</p>}
      {error && <p className="status-error">Error: {error}</p>}

      <AnomalyBanner reading={latest} />

      {latest && <PredictionCard prediction={latest} />}

      {pendingOlder.length > 0 && (
        <div
          style={{
            background: "#fffbeb",
            border: "1px solid #fcd34d",
            borderRadius: 8,
            padding: "10px 14px",
            margin: "12px 0",
            fontSize: 14,
          }}
        >
          {pendingOlder.length === 1
            ? `An earlier reading (${pendingOlder[0].year}) is`
            : `${pendingOlder.length} earlier readings (${pendingOlder
                .map((h) => h.year)
                .join(", ")}) are`}{" "}
          still waiting for a lab sample. <Link to="/lab-queue">Open Lab Queue &rarr;</Link>
        </div>
      )}

      <button onClick={handleExplainLatest} disabled={explaining || !latest}>
        {explaining ? "Explaining..." : "Explain Latest Prediction"}
      </button>

      {explainError && <p className="status-error">Error: {explainError}</p>}

      {explanation && (
  <>
    <ShapWaterfall waterfall={explanation.waterfall} predictedSource={explanation.predicted_source} narrative={explanation.narrative} />
    <CategoryRangeTable
      categoryRanges={explanation.category_ranges}
      sampleValues={explanation.sample_values}
      predictedSource={explanation.predicted_source}
    />
    <TreatmentRecommendations recommendations={explanation.recommendations} />
  </>
)}

      <TrendChart history={history} />
    </div>
  );
}