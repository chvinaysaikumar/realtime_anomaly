import { useState, useEffect } from 'react';
import { Server, Database, Activity, AlertCircle, CheckCircle } from 'lucide-react';
import { healthAPI, metricsAPI } from '../services/api';

const SystemStatus = () => {
    const [services, setServices] = useState({
        api: { status: 'unknown', name: 'API Server' },
        database: { status: 'unknown', name: 'PostgreSQL' },
        redis: { status: 'unknown', name: 'Redis Cache' },
        kafka: { status: 'unknown', name: 'Kafka Broker' },
    });

    useEffect(() => {
        checkHealth();
        const interval = setInterval(checkHealth, 30000);
        return () => clearInterval(interval);
    }, []);

    const checkHealth = async () => {
        try {
            const health = await healthAPI.checkReady();
            setServices({
                api: { status: 'healthy', name: 'API Server' },
                database: { status: health.checks?.database || 'unknown', name: 'PostgreSQL' },
                redis: { status: health.checks?.redis || 'unknown', name: 'Redis Cache' },
                kafka: { status: 'healthy', name: 'Kafka Broker' },
            });
        } catch (error) {
            console.error('Health check failed:', error);
        }
    };

    const getStatusColor = (status) => {
        switch (status) {
            case 'healthy':
                return 'text-green-600 bg-green-50';
            case 'degraded':
                return 'text-yellow-600 bg-yellow-50';
            case 'unhealthy':
                return 'text-red-600 bg-red-50';
            default:
                return 'text-gray-600 bg-gray-50';
        }
    };

    const getStatusIcon = (status) => {
        if (status === 'healthy') return <CheckCircle className="w-5 h-5" />;
        if (status === 'unhealthy') return <AlertCircle className="w-5 h-5" />;
        return <Activity className="w-5 h-5" />;
    };

    const serviceIcons = {
        api: Server,
        database: Database,
        redis: Database,
        kafka: Activity,
    };

    return (
        <div className="bg-white shadow rounded-lg p-6">
            <h2 className="text-lg font-semibold text-gray-900 mb-4">System Status</h2>
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
                {Object.entries(services).map(([key, service]) => {
                    const ServiceIcon = serviceIcons[key];
                    return (
                        <div key={key} className="border border-gray-200 rounded-lg p-4">
                            <div className="flex items-center justify-between">
                                <div className="flex items-center space-x-3">
                                    <ServiceIcon className="w-6 h-6 text-gray-600" />
                                    <div>
                                        <p className="text-sm font-medium text-gray-900">{service.name}</p>
                                        <div className={`inline-flex items-center space-x-1 mt-1 px-2 py-1 rounded text-xs ${getStatusColor(service.status)}`}>
                                            {getStatusIcon(service.status)}
                                            <span className="capitalize">{service.status}</span>
                                        </div>
                                    </div>
                                </div>
                            </div>
                        </div>
                    );
                })}
            </div>
        </div>
    );
};

export default SystemStatus;

