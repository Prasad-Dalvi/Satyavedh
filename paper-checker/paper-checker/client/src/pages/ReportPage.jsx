import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { API } from "../config";
import ReportView from "../components/ReportView";

function ReportPage() {
  const { id } = useParams();
  const [report, setReport] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    fetch(API + "/reports/" + id)
      .then((res) => res.json())
      .then((data) => {
        if (data.error) {
          setError(data.error);
        } else {
          setReport(data);
        }
      })
      .catch(() => setError("Could not load the report."));
  }, [id]);

  if (error) {
    return <p className="error">{error}</p>;
  }
  if (!report) {
    return <p className="muted">Loading report...</p>;
  }

  return (
    <div>
      <div className="title-row">
        <div>
          <h1>{report.fileName}</h1>
          <p className="muted">Checked on {new Date(report.createdAt).toLocaleDateString()}</p>
        </div>
        <button className="secondary" onClick={() => window.print()}>Save as PDF</button>
      </div>
      <ReportView report={report} />
    </div>
  );
}

export default ReportPage;