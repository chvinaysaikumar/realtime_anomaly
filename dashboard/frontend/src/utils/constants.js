// Severity levels
export const SEVERITY_LEVELS = {
    LOW: 'LOW',
    MEDIUM: 'MEDIUM',
    HIGH: 'HIGH',
    CRITICAL: 'CRITICAL',
};

// Severity colors
export const SEVERITY_COLORS = {
    LOW: '#10b981',
    MEDIUM: '#f59e0b',
    HIGH: '#f97316',
    CRITICAL: '#ef4444',
};

// Alert status
export const ALERT_STATUS = {
    NEW: 'NEW',
    ACKNOWLEDGED: 'ACKNOWLEDGED',
    INVESTIGATING: 'INVESTIGATING',
    RESOLVED: 'RESOLVED',
    FALSE_POSITIVE: 'FALSE_POSITIVE',
};

// Status colors
export const STATUS_COLORS = {
    NEW: '#3b82f6',
    ACKNOWLEDGED: '#f59e0b',
    INVESTIGATING: '#8b5cf6',
    RESOLVED: '#10b981',
    FALSE_POSITIVE: '#6b7280',
};

// Protocols
export const PROTOCOLS = ['TCP', 'UDP', 'HTTP', 'DNS', 'ICMP', 'OTHER'];

// Refresh intervals (ms)
export const REFRESH_INTERVALS = {
    FAST: 10000,    // 10 seconds
    NORMAL: 30000,  // 30 seconds
    SLOW: 60000,    // 1 minute
};

// API endpoints
export const API_ENDPOINTS = {
    ALERTS: '/api/alerts',
    ALERT_STATS: '/api/alerts/stats/summary',
    METRICS: '/api/metrics',
    MODELS: '/api/models',
    HEALTH: '/api/health',
};

// Chart colors
export const CHART_COLORS = [
    '#3b82f6',
    '#ef4444',
    '#10b981',
    '#f59e0b',
    '#8b5cf6',
    '#ec4899',
];

export default {
    SEVERITY_LEVELS,
    SEVERITY_COLORS,
    ALERT_STATUS,
    STATUS_COLORS,
    PROTOCOLS,
    REFRESH_INTERVALS,
    API_ENDPOINTS,
    CHART_COLORS,
};
