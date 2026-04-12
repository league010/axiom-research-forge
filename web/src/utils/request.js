import axios from "axios";

axios.defaults.headers.post["Content-Type"] = "application/json";

const service = axios.create({
  baseURL: "",
});

service.defaults.timeout = 5 * 60 * 1000;

service.interceptors.request.use(
  (config) => config,
  (error) => Promise.reject(error)
);

service.interceptors.response.use(
  (response) => response.data,
  (error) => Promise.reject(error)
);

export default service;
