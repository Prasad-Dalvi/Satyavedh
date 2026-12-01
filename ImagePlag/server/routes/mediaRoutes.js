const express = require("express");
const router = express.Router();
const { videoUpload, audioUpload } = require("../middleware/mediaUpload");
const media = require("../controllers/mediaController");

router.post("/video/analyze", videoUpload, media.analyzeVideo);
router.post("/audio/analyze", audioUpload, media.analyzeAudio);
router.post("/audio/references", audioUpload, media.registerAudioReference);
router.get("/audio/references", media.listAudioReferences);
router.delete("/audio/references/:id", media.deleteAudioReference);

module.exports = router;
