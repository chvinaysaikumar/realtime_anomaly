import { useState } from 'react';
import { Save } from 'lucide-react';

const Settings = () => {
    const [settings, setSettings] = useState({
        refreshInterval: 30000,
        enableNotifications: true,
        enableWebSocket: true,
        alertThreshold: 'MEDIUM',
    });

    const handleSave = () => {
        localStorage.setItem('dashboard_settings', JSON.stringify(settings));
        alert('Settings saved successfully!');
    };

    return (
        <div className="max-w-3xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
            <h1 className="text-3xl font-bold text-gray-900 mb-8">Settings</h1>

            <div className="bg-white shadow rounded-lg">
                <div className="px-6 py-4 border-b border-gray-200">
                    <h2 className="text-lg font-semibold">Dashboard Configuration</h2>
                </div>

                <div className="px-6 py-4 space-y-6">
                    <div>
                        <label className="block text-sm font-medium text-gray-700 mb-2">
                            Refresh Interval (seconds)
                        </label>
                        <input
                            type="number"
                            value={settings.refreshInterval / 1000}
                            onChange={(e) => setSettings({ ...settings, refreshInterval: e.target.value * 1000 })}
                            className="w-full rounded-md border-gray-300 shadow-sm focus:border-primary-500 focus:ring-primary-500"
                        />
                    </div>

                    <div>
                        <label className="flex items-center">
                            <input
                                type="checkbox"
                                checked={settings.enableNotifications}
                                onChange={(e) => setSettings({ ...settings, enableNotifications: e.target.checked })}
                                className="rounded border-gray-300 text-primary-600 shadow-sm focus:border-primary-500 focus:ring-primary-500"
                            />
                            <span className="ml-2 text-sm text-gray-700">Enable Notifications</span>
                        </label>
                    </div>

                    <div>
                        <label className="flex items-center">
                            <input
                                type="checkbox"
                                checked={settings.enableWebSocket}
                                onChange={(e) => setSettings({ ...settings, enableWebSocket: e.target.checked })}
                                className="rounded border-gray-300 text-primary-600 shadow-sm focus:border-primary-500 focus:ring-primary-500"
                            />
                            <span className="ml-2 text-sm text-gray-700">Enable Real-time Updates (WebSocket)</span>
                        </label>
                    </div>

                    <div>
                        <label className="block text-sm font-medium text-gray-700 mb-2">
                            Alert Threshold
                        </label>
                        <select
                            value={settings.alertThreshold}
                            onChange={(e) => setSettings({ ...settings, alertThreshold: e.target.value })}
                            className="w-full rounded-md border-gray-300 shadow-sm focus:border-primary-500 focus:ring-primary-500"
                        >
                            <option value="LOW">Low</option>
                            <option value="MEDIUM">Medium</option>
                            <option value="HIGH">High</option>
                            <option value="CRITICAL">Critical</option>
                        </select>
                    </div>
                </div>

                <div className="px-6 py-4 border-t border-gray-200 flex justify-end">
                    <button
                        onClick={handleSave}
                        className="inline-flex items-center px-4 py-2 border border-transparent rounded-md shadow-sm text-sm font-medium text-white bg-primary-600 hover:bg-primary-700"
                    >
                        <Save className="w-4 h-4 mr-2" />
                        Save Settings
                    </button>
                </div>
            </div>
        </div>
    );
};

export default Settings;