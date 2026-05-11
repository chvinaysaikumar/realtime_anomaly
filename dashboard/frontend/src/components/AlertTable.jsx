import { useState, useEffect } from 'react';
import { AlertTriangle, CheckCircle, Clock, XCircle } from 'lucide-react';
import { alertsAPI } from '../services/api';
import { formatDate, formatRelativeTime, truncate } from '../utils/formatters';
import { SEVERITY_COLORS, STATUS_COLORS } from '../utils/constants';

const AlertTable = ({ limit = 50, autoRefresh = true }) => {
    const [alerts, setAlerts] = useState([]);
    const [loading, setLoading] = useState(true);
    const [selectedAlert, setSelectedAlert] = useState(null);
    const [filter, setFilter] = useState({ severity: '', status: '' });

    useEffect(() => {
        loadAlerts();

        if (autoRefresh) {
            const interval = setInterval(loadAlerts, 30000); // Refresh every 30s
            return () => clearInterval(interval);
        }
    }, [filter, limit, autoRefresh]);

    const loadAlerts = async () => {
        try {
            setLoading(true);
            const params = {
                limit,
                ...filter,
            };
            const data = await alertsAPI.getAlerts(params);
            setAlerts(data.alerts || []);
        } catch (error) {
            console.error('Failed to load alerts:', error);
        } finally {
            setLoading(false);
        }
    };

    const handleAcknowledge = async (alertId) => {
        try {
            await alertsAPI.updateAlert(alertId, {
                status: 'ACKNOWLEDGED',
                acknowledged_by: 'admin',
            });
            loadAlerts();
        } catch (error) {
            console.error('Failed to acknowledge alert:', error);
        }
    };

    const handleResolve = async (alertId) => {
        try {
            await alertsAPI.updateAlert(alertId, {
                status: 'RESOLVED',
                resolved_by: 'admin',
                resolution_notes: 'Resolved from dashboard',
            });
            loadAlerts();
        } catch (error) {
            console.error('Failed to resolve alert:', error);
        }
    };

    const getSeverityBadge = (severity) => {
        const icons = {
            LOW: Clock,
            MEDIUM: AlertTriangle,
            HIGH: AlertTriangle,
            CRITICAL: XCircle,
        };
        const Icon = icons[severity] || AlertTriangle;

        return (
            <span
                className="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium"
                style={{
                    backgroundColor: SEVERITY_COLORS[severity] + '20',
                    color: SEVERITY_COLORS[severity],
                }}
            >
        <Icon className="w-3 h-3 mr-1" />
                {severity}
      </span>
        );
    };

    const getStatusBadge = (status) => {
        const icons = {
            NEW: Clock,
            ACKNOWLEDGED: CheckCircle,
            RESOLVED: CheckCircle,
        };
        const Icon = icons[status] || Clock;

        return (
            <span
                className="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium"
                style={{
                    backgroundColor: STATUS_COLORS[status] + '20',
                    color: STATUS_COLORS[status],
                }}
            >
        <Icon className="w-3 h-3 mr-1" />
                {status}
      </span>
        );
    };

    if (loading && alerts.length === 0) {
        return (
            <div className="bg-white shadow rounded-lg p-8 text-center">
                <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-primary-600 mx-auto"></div>
                <p className="mt-4 text-gray-600">Loading alerts...</p>
            </div>
        );
    }

    return (
        <div className="bg-white shadow rounded-lg">
            <div className="px-6 py-4 border-b border-gray-200 flex justify-between items-center">
                <h2 className="text-lg font-semibold text-gray-900">Recent Alerts</h2>
                <div className="flex space-x-4">
                    <select
                        value={filter.severity}
                        onChange={(e) => setFilter({ ...filter, severity: e.target.value })}
                        className="rounded-md border-gray-300 shadow-sm focus:border-primary-500 focus:ring-primary-500"
                    >
                        <option value="">All Severities</option>
                        <option value="LOW">Low</option>
                        <option value="MEDIUM">Medium</option>
                        <option value="HIGH">High</option>
                        <option value="CRITICAL">Critical</option>
                    </select>
                    <select
                        value={filter.status}
                        onChange={(e) => setFilter({ ...filter, status: e.target.value })}
                        className="rounded-md border-gray-300 shadow-sm focus:border-primary-500 focus:ring-primary-500"
                    >
                        <option value="">All Statuses</option>
                        <option value="NEW">New</option>
                        <option value="ACKNOWLEDGED">Acknowledged</option>
                        <option value="RESOLVED">Resolved</option>
                    </select>
                </div>
            </div>

            <div className="overflow-x-auto">
                <table className="min-w-full divide-y divide-gray-200">
                    <thead className="bg-gray-50">
                    <tr>
                        <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
                            Severity
                        </th>
                        <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
                            Title
                        </th>
                        <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
                            Source IP
                        </th>
                        <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
                            Protocol
                        </th>
                        <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
                            Time
                        </th>
                        <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
                            Status
                        </th>
                        <th className="px-6 py-3 text-right text-xs font-medium text-gray-500 uppercase tracking-wider">
                            Actions
                        </th>
                    </tr>
                    </thead>
                    <tbody className="bg-white divide-y divide-gray-200">
                    {alerts.length === 0 ? (
                        <tr>
                            <td colSpan="7" className="px-6 py-8 text-center text-gray-500">
                                No alerts found
                            </td>
                        </tr>
                    ) : (
                        alerts.map((alert) => (
                            <tr
                                key={alert.alert_id}
                                className="hover:bg-gray-50 cursor-pointer"
                                onClick={() => setSelectedAlert(alert)}
                            >
                                <td className="px-6 py-4 whitespace-nowrap">
                                    {getSeverityBadge(alert.severity)}
                                </td>
                                <td className="px-6 py-4">
                                    <div className="text-sm font-medium text-gray-900">
                                        {truncate(alert.title, 60)}
                                    </div>
                                </td>
                                <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-500">
                                    {alert.source_ip || 'N/A'}
                                </td>
                                <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-500">
                                    {alert.protocol || 'N/A'}
                                </td>
                                <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-500">
                                    {formatRelativeTime(alert.timestamp)}
                                </td>
                                <td className="px-6 py-4 whitespace-nowrap">
                                    {getStatusBadge(alert.status)}
                                </td>
                                <td className="px-6 py-4 whitespace-nowrap text-right text-sm font-medium">
                                    {alert.status === 'NEW' && (
                                        <button
                                            onClick={(e) => {
                                                e.stopPropagation();
                                                handleAcknowledge(alert.alert_id);
                                            }}
                                            className="text-primary-600 hover:text-primary-900 mr-3"
                                        >
                                            Acknowledge
                                        </button>
                                    )}
                                    {(alert.status === 'NEW' || alert.status === 'ACKNOWLEDGED') && (
                                        <button
                                            onClick={(e) => {
                                                e.stopPropagation();
                                                handleResolve(alert.alert_id);
                                            }}
                                            className="text-green-600 hover:text-green-900"
                                        >
                                            Resolve
                                        </button>
                                    )}
                                </td>
                            </tr>
                        ))
                    )}
                    </tbody>
                </table>
            </div>

            {/* Alert Details Modal */}
            {selectedAlert && (
                <div
                    className="fixed inset-0 bg-gray-500 bg-opacity-75 flex items-center justify-center p-4 z-50"
                    onClick={() => setSelectedAlert(null)}
                >
                    <div
                        className="bg-white rounded-lg max-w-3xl w-full max-h-screen overflow-y-auto"
                        onClick={(e) => e.stopPropagation()}
                    >
                        <div className="px-6 py-4 border-b border-gray-200">
                            <h3 className="text-lg font-semibold">Alert Details</h3>
                        </div>
                        <div className="px-6 py-4 space-y-4">
                            <div>
                                <label className="text-sm font-medium text-gray-500">Title</label>
                                <p className="mt-1 text-sm text-gray-900">{selectedAlert.title}</p>
                            </div>
                            <div>
                                <label className="text-sm font-medium text-gray-500">Description</label>
                                <p className="mt-1 text-sm text-gray-900">{selectedAlert.description}</p>
                            </div>
                            <div className="grid grid-cols-2 gap-4">
                                <div>
                                    <label className="text-sm font-medium text-gray-500">Source IP</label>
                                    <p className="mt-1 text-sm text-gray-900">{selectedAlert.source_ip}</p>
                                </div>
                                <div>
                                    <label className="text-sm font-medium text-gray-500">Destination IP</label>
                                    <p className="mt-1 text-sm text-gray-900">{selectedAlert.destination_ip}</p>
                                </div>
                            </div>
                            <div>
                                <label className="text-sm font-medium text-gray-500">Timestamp</label>
                                <p className="mt-1 text-sm text-gray-900">{formatDate(selectedAlert.timestamp)}</p>
                            </div>
                        </div>
                        <div className="px-6 py-4 border-t border-gray-200 flex justify-end">
                            <button
                                onClick={() => setSelectedAlert(null)}
                                className="px-4 py-2 bg-gray-100 text-gray-700 rounded-md hover:bg-gray-200"
                            >
                                Close
                            </button>
                        </div>
                    </div>
                </div>
            )}
        </div>
    );
};

export default AlertTable;


