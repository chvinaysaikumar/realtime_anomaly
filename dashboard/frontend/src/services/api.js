import axios from 'axios';

// Create Axios instance
const api = axios.create({
    baseURL: import.meta.env.VITE_API_BASE_URL || '/api', // Proxy path for Vite dev server
    timeout: 30000,
    headers: {
        'Content-Type': 'application/json',
    },
});

// -------------------------
// Request Interceptor
// -------------------------
api.interceptors.request.use(
    (config) => {
        const token = localStorage.getItem('auth_token');
        if (token) {
            config.headers.Authorization = `Bearer ${token}`;
        }
        return config;
    },
    (error) => Promise.reject(error)
);

// -------------------------
// Response Interceptor
// -------------------------
api.interceptors.response.use(
    (response) => response.data,
    (error) => {
        if (error.response) {
            console.error('API Error:', error.response.data);
            if (error.response.status === 401) {
                localStorage.removeItem('auth_token');
                window.location.href = '/login';
            }
        } else if (error.request) {
            console.error('Network Error:', error.message);
        }
        return Promise.reject(error);
    }
);

// -------------------------
// Alerts API
// -------------------------
export const alertsAPI = {
    // List alerts with filters and pagination
    getAlerts: (params = {}) => {
        // Backend expects: severity, status, limit, offset, start_time, end_time
        return api.get('/alerts', { params });
    },

    // Get a single alert by ID
    getAlertById: (alertId) => api.get(`/alerts/${alertId}`),

    // Update alert (ACKNOWLEDGE, RESOLVE)
    updateAlert: (alertId, data) => api.patch(`/alerts/${alertId}`, data),

    // Get alert summary stats
    getStats: (hours = 24) => api.get('/alerts/stats/summary', { params: { hours } }),

    // Get recent critical alerts
    getCriticalAlerts: (limit = 10) => api.get('/alerts/recent/critical', { params: { limit } }),
};

// -------------------------
// Metrics API
// -------------------------
export const metricsAPI = {
    getSystemMetrics: (hours = 1) => api.get('/metrics/system', { params: { hours } }),
    getAnomalyMetrics: (hours = 24) => api.get('/metrics/anomalies', { params: { hours } }),
    getPrometheusMetrics: () => api.get('/metrics'),
};

// -------------------------
// Models API
// -------------------------
export const modelsAPI = {
    getModels: () => api.get('/models'),
    getModelDetails: (name) => api.get(`/models/${name}`),
    getModelPredictions: (name, limit = 100) =>
        api.get(`/models/${name}/predictions`, { params: { limit } }),
};

// -------------------------
// Health API
// -------------------------
export const healthAPI = {
    checkHealth: () => api.get('/health'),
    checkReady: () => api.get('/health/ready'),
    checkLive: () => api.get('/health/live'),
};

export default api;


