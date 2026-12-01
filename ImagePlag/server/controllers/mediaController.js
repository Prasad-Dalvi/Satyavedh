const fs = require("fs");
const path = require("path");
const axios = require("axios");
const FormData = require("form-data");
const AudioReference = require("../models/AudioReference");
const Image = require("../models/Image");

const PYTHON_SERVICE_URL =
  process.env.PYTHON_SERVICE_URL || "http://localhost:8000";
const MAX_IMAGE_REFERENCES = 200;
const MAX_AUDIO_REFERENCES = 50;

function appendFile(form, file) {
  form.append("file", fs.createReadStream(file.path), {
    filename: path.basename(file.originalname),
    contentType: file.mimetype,
  });
}

async function postFile(endpoint, file, fields) {
  const form = new FormData();
  appendFile(form, file);
  Object.entries(fields).forEach(([name, value]) => form.append(name, value));
  const response = await axios.post(
    `${PYTHON_SERVICE_URL}${endpoint}`,
    form,
    {
      headers: form.getHeaders(),
      maxBodyLength: Infinity,
      maxContentLength: Infinity,
      timeout: 600000,
    }
  );
  return response.data;
}

async function removeTemporaryFile(file) {
  if (!file) return;
  try {
    await fs.promises.unlink(file.path);
  } catch (error) {
    if (error.code !== "ENOENT") throw error;
  }
}

function sendError(res, error, context) {
  const message =
    error.response?.data?.detail ||
    error.response?.data?.error ||
    error.message ||
    "Media analysis failed";
  console.error(`${context}: ${message}`);
  const status = error.response?.status;
  res.status(status >= 400 && status < 500 ? status : 500).json({ error: message });
}

function audioReferencePayload(reference) {
  return {
    filename: reference.filename,
    feature_count: reference.featureCount,
    feature_bins: reference.featureBins,
    frame_step_seconds: reference.frameStepSeconds,
    features_b64: reference.featuresB64,
  };
}

exports.analyzeVideo = async (req, res) => {
  const file = req.file;
  try {
    if (!file) return res.status(400).json({ error: "Select a video file." });
    const mode = req.body.mode;
    if (!["visual", "audio", "both"].includes(mode)) {
      return res.status(400).json({ error: "Choose visual, audio, or both." });
    }

    let imageReferences = [];
    if (mode === "visual" || mode === "both") {
      imageReferences = await Image.find({})
        .select("filename phash embedding")
        .sort({ createdAt: -1 })
        .limit(MAX_IMAGE_REFERENCES)
        .lean();
    }

    let audioReferences = [];
    if (mode === "audio" || mode === "both") {
      audioReferences = await AudioReference.find({})
        .sort({ createdAt: -1 })
        .limit(MAX_AUDIO_REFERENCES)
        .lean();
    }

    const result = await postFile("/media/video/analyze", file, {
      mode,
      image_references: JSON.stringify(imageReferences),
      audio_references: JSON.stringify(
        audioReferences.map(audioReferencePayload)
      ),
    });
    res.json({
      ...result,
      reference_limits: {
        image_references_checked: imageReferences.length,
        audio_references_checked: audioReferences.length,
      },
    });
  } catch (error) {
    sendError(res, error, "Video analysis failed");
  } finally {
    await removeTemporaryFile(file);
  }
};

exports.analyzeAudio = async (req, res) => {
  const file = req.file;
  try {
    if (!file) return res.status(400).json({ error: "Select an audio file." });
    const audioReferences = await AudioReference.find({})
      .sort({ createdAt: -1 })
      .limit(MAX_AUDIO_REFERENCES)
      .lean();
    const result = await postFile("/media/audio/analyze", file, {
      audio_references: JSON.stringify(
        audioReferences.map(audioReferencePayload)
      ),
    });
    res.json({
      ...result,
      reference_limits: {
        audio_references_checked: audioReferences.length,
      },
    });
  } catch (error) {
    sendError(res, error, "Audio analysis failed");
  } finally {
    await removeTemporaryFile(file);
  }
};

exports.registerAudioReference = async (req, res) => {
  const file = req.file;
  try {
    if (!file) {
      return res.status(400).json({ error: "Select an audio reference file." });
    }
    const existingCount = await AudioReference.countDocuments();
    if (existingCount >= MAX_AUDIO_REFERENCES) {
      return res.status(400).json({
        error: `The local reference library is limited to ${MAX_AUDIO_REFERENCES} recordings.`,
      });
    }

    const fingerprint = await postFile("/media/audio/fingerprint", file, {});
    const reference = await AudioReference.create({
      filename: path.basename(file.originalname),
      durationSeconds: fingerprint.duration_seconds,
      featuresB64: fingerprint.features_b64,
      featureCount: fingerprint.feature_count,
      featureBins: fingerprint.feature_bins,
      frameStepSeconds: fingerprint.frame_step_seconds,
    });
    res.status(201).json({
      id: reference._id,
      filename: reference.filename,
      durationSeconds: reference.durationSeconds,
      createdAt: reference.createdAt,
    });
  } catch (error) {
    sendError(res, error, "Audio reference registration failed");
  } finally {
    await removeTemporaryFile(file);
  }
};

exports.listAudioReferences = async (req, res) => {
  try {
    const references = await AudioReference.find({})
      .select("filename durationSeconds createdAt")
      .sort({ createdAt: -1 })
      .limit(MAX_AUDIO_REFERENCES)
      .lean();
    res.json(references);
  } catch (error) {
    sendError(res, error, "Could not list audio references");
  }
};

exports.deleteAudioReference = async (req, res) => {
  try {
    const deleted = await AudioReference.findByIdAndDelete(req.params.id);
    if (!deleted) return res.status(404).json({ error: "Audio reference not found." });
    res.json({ deleted: true });
  } catch (error) {
    sendError(res, error, "Could not delete audio reference");
  }
};
