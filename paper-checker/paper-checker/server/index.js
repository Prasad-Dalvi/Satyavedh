require("dotenv").config();
const express = require("express");
const cors = require("cors");
const multer = require("multer");
const mongoose = require("mongoose");

const app = express();
app.use(cors());

// multer keeps the uploaded file in memory. Files up to 20 MB are allowed.
const upload = multer({ storage: multer.memoryStorage(), limits: { fileSize: 20 * 1024 * 1024 } });

const reportSchema = new mongoose.Schema({
  fileName: String,
  result: Object,
  createdAt: { type: Date, default: Date.now },
});
const Report = mongoose.model("Report", reportSchema);

// Upload a file (PDF, DOCX or TXT) -> send it to Python -> save the result -> send it back
app.post("/api/analyze", upload.single("file"), async function (req, res) {
  try {
    if (!req.file) {
      return res.status(400).json({ error: "Please upload a file or paste some text." });
    }

    const formData = new FormData();
    formData.append("file", new Blob([req.file.buffer]), req.file.originalname);

    const pythonResponse = await fetch(process.env.PYTHON_URL + "/analyze", {
      method: "POST",
      body: formData,
    });
    if (!pythonResponse.ok) {
      let message = "The Python service returned an error.";
      try {
        const errorData = await pythonResponse.json();
        if (errorData.error) message = errorData.error;
      } catch (e) {}
      return res.status(400).json({ error: message });
    }
    const result = await pythonResponse.json();

    const saved = await Report.create({ fileName: req.file.originalname, result: result });
    res.json({ id: saved._id, fileName: saved.fileName, result: result });
  } catch (error) {
    console.log(error);
    res.status(500).json({ error: "Something went wrong: " + error.message });
  }
});

// List past reports (newest first)
app.get("/api/reports", async function (req, res) {
  try {
    const reports = await Report.find({}, "fileName createdAt").sort({ createdAt: -1 }).limit(50);
    res.json(reports);
  } catch (error) {
    res.status(500).json({ error: error.message });
  }
});

// Open an old report
app.get("/api/reports/:id", async function (req, res) {
  try {
    const report = await Report.findById(req.params.id);
    if (!report) return res.status(404).json({ error: "Report not found." });
    res.json(report);
  } catch (error) {
    res.status(500).json({ error: error.message });
  }
});

// Delete a report
app.delete("/api/reports/:id", async function (req, res) {
  try {
    await Report.findByIdAndDelete(req.params.id);
    res.json({ deleted: true });
  } catch (error) {
    res.status(500).json({ error: error.message });
  }
});

const PORT = process.env.PORT || 5000;
mongoose
  .connect(process.env.MONGO_URL)
  .then(function () {
    console.log("MongoDB connected");
    app.listen(PORT, function () {
      console.log("Server running on port " + PORT);
    });
  })
  .catch(function (error) {
    console.log("MongoDB connection failed:", error.message);
  });