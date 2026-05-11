import { useState } from 'react';
import AlertTable from '../components/AlertTable';
import { Download } from 'lucide-react';
import { alertsAPI } from '../services/api';

const Alerts = () => {
    const [exporting, setExporting] = useState(false);

    const handleExport = async () => {
        try {
            setExporting(true);
            const data = await alertsAPI.getAlerts({ limit: 1000 });

            // Convert to CSV
            const csv = convertToCSV(data.alerts);
            const blob = new Blob([csv], { type: 'text/csv' });
            const url = window.URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = url;
            a.download = `alerts_${new Date().toISOString()}.csv`;
            a.click();
        } catch (error) {
            console.error('Export failed:', error);
        } finally {
            setExporting(false);
        }
    };

    const convertToCSV = (alerts) => {
        const headers = ['Alert ID', 'Timestamp', 'Severity', 'Title', 'Source IP', 'Destination IP', 'Status'];
        const rows = alerts.map(a => [
            a.alert_id,
            a.timestamp,
            a.severity,
            a.title,
            a.source_ip,
            a.destination_ip,
            a.status
        ]);

        return [headers, ...rows].map(row => row.join(',')).join('\n');
    };

    return (
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
            <div className="flex justify-between items-center mb-8">
                <h1 className="text-3xl font-bold text-gray-900">Alert Management</h1>
                <button
                    onClick={handleExport}
                    disabled={exporting}
                    className="inline-flex items-center px-4 py-2 border border-transparent rounded-md shadow-sm text-sm font-medium text-white bg-primary-600 hover:bg-primary-700 disabled:opacity-50"
                >
                    <Download className="w-4 h-4 mr-2" />
                    {exporting ? 'Exporting...' : 'Export CSV'}
                </button>
            </div>

            <AlertTable limit={100} autoRefresh={true} />
        </div>
    );
};

export default Alerts;

