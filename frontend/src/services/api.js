import axios from "axios";

const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000/api";

const api = axios.create({
  baseURL: API_BASE_URL,
  timeout: 45000,
  headers: {
    "Content-Type": "application/json",
  },
});

export const checkBackend = async () => {
  const response = await api.get("/health/");
  return response.data;
};

export const getAppConfig = async () => {
  const response = await api.get("/config/");
  return response.data;
};

export const analyzeRoutes = async (payload) => {
  const response = await api.post("/analyze/", payload);
  return response.data;
};

export const getAnalysisById = async (analysisId) => {
  const response = await api.get(`/analysis/${analysisId}/`);
  return response.data;
};

export const extractApiErrorMessage = (error) => {
  const data = error?.response?.data;
  if (data) {
    if (data.errors && typeof data.errors === "object") {
      const firstField = Object.keys(data.errors)[0];
      const fieldError = data.errors[firstField];
      const text = Array.isArray(fieldError) ? fieldError[0] : fieldError;
      if (text) return `${firstField}: ${text}`;
    }
    if (typeof data.message === "string" && data.message.trim()) {
      return data.message;
    }
  }
  if (error?.code === "ECONNABORTED") {
    return "Request timed out while analyzing routes. Please try again.";
  }
  return error?.message || "Unable to complete route analysis.";
};

export default api;
