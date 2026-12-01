const fs = require("fs");
const multer = require("multer");
const path = require("path");

const uploadDirectory = path.join(__dirname, "..", "uploads", "media");
const storage = multer.diskStorage({
  destination: (req, file, callback) => {
    fs.mkdir(uploadDirectory, { recursive: true }, (error) => {
      callback(error, uploadDirectory);
    });
  },
  filename: (req, file, callback) => {
    const extension = path.extname(file.originalname).toLowerCase();
    const unique = Date.now() + "-" + Math.round(Math.random() * 1e9);
    callback(null, unique + extension);
  },
});

function createUpload(allowedExtensions, maxBytes) {
  return multer({
    storage,
    limits: { fileSize: maxBytes },
    fileFilter: (req, file, callback) => {
      const extension = path.extname(file.originalname).toLowerCase();
      if (!allowedExtensions.has(extension)) {
        return callback(
          new Error("Unsupported media file type: " + extension)
        );
      }
      callback(null, true);
    },
  }).single("file");
}

function handleUpload(upload) {
  return (req, res, next) => {
    upload(req, res, (error) => {
      if (error) {
        const status = error instanceof multer.MulterError &&
          error.code === "LIMIT_FILE_SIZE" ? 413 : 400;
        return res.status(status).json({ error: error.message });
      }
      next();
    });
  };
}

const videoUpload = handleUpload(
  createUpload(
    new Set([".mp4", ".mov", ".avi", ".mkv", ".webm"]),
    200 * 1024 * 1024
  )
);
const audioUpload = handleUpload(
  createUpload(
    new Set([".wav", ".mp3", ".m4a", ".flac", ".ogg", ".aac", ".webm"]),
    100 * 1024 * 1024
  )
);

module.exports = { videoUpload, audioUpload };
