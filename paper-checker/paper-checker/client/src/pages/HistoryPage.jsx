import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { API } from "../config";

function HistoryPage() {
  const [reports, setReports] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    fetch(API + "/reports")
      .then((res) => res.json())
      .then((data) => {
        setReports(data);
        setLoading(false);
      })
      .catch(() => setLoading(false));
  }, []);

  async function handleDelete(id) {
    if (!window.confirm("Delete this report?")) {
      return;
    }
    await fetch(API + "/reports/" + id, { method: "DELETE" });
    setReports(reports.filter((r) => r._id !== id));
  }

  return (
    <div>
      <h1>Past reports</h1>
      {loading && <p className="muted">Loading...</p>}
      {!loading && reports.length === 0 && (
        <p className="muted">No reports yet. Check a paper and it will appear here.</p>
      )}
      <ul className="history">
        {reports.map((r) => (
          <li key={r._id}>
            <Link to={"/report/" + r._id}>{r.fileName}</Link>
            <span className="row-end">
              <span className="muted">{new Date(r.createdAt).toLocaleDateString()}</span>
              <button className="link-button" onClick={() => handleDelete(r._id)}>Delete</button>
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}

export default HistoryPage;