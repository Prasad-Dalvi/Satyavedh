import axios from "axios";

// All-in-one container (HF Spaces): the client is served BY the same
// Express server that serves the API, so requests can be relative -- no
// separate URL needed. Locally (vite dev server on :3000, Express on :5000)
// we still need the explicit localhost URL.
export const SERVER_ROOT = import.meta.env.VITE_API_BASE_URL || (import.meta.env.PROD ? "" : "http://localhost:5000");
const API_BASE_URL = `${SERVER_ROOT}/api`;

export const uploadImage = async (file, uploaderName) => {
  const formData = new FormData();
  formData.append("image", file);
  formData.append("uploaderName", uploaderName || "anonymous");

  const response = await axios.post(`${API_BASE_URL}/images/upload`, formData, {
    headers: { "Content-Type": "multipart/form-data" },
  });
  return response.data;
};

export const listImages = async () => {
  const response = await axios.get(`${API_BASE_URL}/images`);
  return response.data;
};

export const analyzeVideo = async (file, mode) => {
  const formData = new FormData();
  formData.append("file", file);
  formData.append("mode", mode);
  const response = await axios.post(`${API_BASE_URL}/media/video/analyze`, formData);
  return response.data;
};

export const analyzeAudio = async (file) => {
  const formData = new FormData();
  formData.append("file", file);
  const response = await axios.post(`${API_BASE_URL}/media/audio/analyze`, formData);
  return response.data;
};

export const registerAudioReference = async (file) => {
  const formData = new FormData();
  formData.append("file", file);
  const response = await axios.post(
    `${API_BASE_URL}/media/audio/references`,
    formData
  );
  return response.data;
};

export const listAudioReferences = async () => {
  const response = await axios.get(`${API_BASE_URL}/media/audio/references`);
  return response.data;
};

export const deleteAudioReference = async (referenceId) => {
  const response = await axios.delete(
    `${API_BASE_URL}/media/audio/references/${referenceId}`
  );
  return response.data;
};
