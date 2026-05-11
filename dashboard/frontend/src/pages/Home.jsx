import { useState, useEffect } from 'react';
import MetricsCards from '../components/MetricsCards';
import AlertTable from '../components/AlertTable';
import TrafficGraph from '../components/TrafficGraph';
import SystemStatus from '../components/SystemStatus';
import AnomalyHeatmap from '../components/AnomalyHeatmap';
import ModelInfo from '../components/ModelInfo';
import { alertsAPI } from '../services/api';
import websocketService from '../services/websocket';

const Home = () => {
    const [stats, setStats] = useState(null);
    const [wsConnected, setWsConnected] = useState(false);

    useEffect(() => {
        loadStats();

        // Connect WebSocket for real-time updates
        if (import.meta.env.VITE_ENABLE_WEBSOCKET === 'true') {
            websocketService.connect();

            const unsubscribeConnection = websocketService.subscribe('connection', (data) => {
                setWsConnected(data.status === 'connected');
            });

            const unsubscribeMessage = websocketService.subscribe('message', handleNewAlert);

            return () => {
                unsubscribeConnection();
                unsubscribeMessage();
                websocketService.disconnect();
            };
        }
    }, []);

    const loadStats = async () => {
        try {
            const data = await alertsAPI.getStats(24);
            setStats(data);
        } catch (error) {
            console.error('Failed to load stats:', error);
        }
    };

    const handleNewAlert = (alert) => {
        console.log('New alert received:', alert);
        loadStats(); // Refresh stats on new alert
    };

    return (
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
            <div className="flex justify-between items-center mb-8">
                <h1 className="text-3xl font-bold text-gray-900">Dashboard Overview</h1>
                {wsConnected && (
                    <div className="flex items-center space-x-2 text-sm text-green-600">
                        <div className="w-2 h-2 bg-green-500 rounded-full animate-pulse"></div>
                        <span>Live Updates Active</span>
                    </div>
                )}
            </div>

            <div className="space-y-6">
                <MetricsCards stats={stats} />
                <SystemStatus />
                <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
                    <div className="lg:col-span-2">
                        <TrafficGraph hours={24} />
                    </div>
                    <ModelInfo />
                </div>
                <AnomalyHeatmap />
                <AlertTable limit={20} autoRefresh={true} />
            </div>
        </div>
    );
};

export default Home;

