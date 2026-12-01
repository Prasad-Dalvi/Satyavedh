const mongoose = require("mongoose");

const AudioReferenceSchema = new mongoose.Schema(
  {
    filename: { type: String, required: true },
    durationSeconds: { type: Number, required: true },
    featuresB64: { type: String, required: true },
    featureCount: { type: Number, required: true },
    featureBins: { type: Number, required: true },
    frameStepSeconds: { type: Number, required: true },
  },
  { timestamps: true }
);

module.exports = mongoose.model("AudioReference", AudioReferenceSchema);
