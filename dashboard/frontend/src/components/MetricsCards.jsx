import { AlertTriangle, Activity, TrendingUp, Shield } from 'lucide-react';
import { formatNumber } from '../utils/formatters';

const MetricCard = ({ title, value, icon: Icon, trend, color = 'blue' }) => {
    const colorClasses = {
        blue: 'bg-blue-50 text-blue-600',
        red: 'bg-red-50 text-red-600',
        green: 'bg-green-50 text-green-600',
        yellow: 'bg-yellow-50 text-yellow-600',
    };

    return (
        <div className="bg-white rounded-lg shadow p-6">
            <div className="flex items-center justify-between">
                <div>
                    <p className="text-sm font-medium text-gray-600">{title}</p>
                    <p className="text-3xl font-bold text-gray-900 mt-2">
                        {formatNumber(value)}
                    </p>
                    {trend && (
                        <p className="text-sm text-gray-500 mt-2">
              <span className={trend > 0 ? 'text-green-600' : 'text-red-600'}>
                {trend > 0 ? '+' : ''}{trend}%
              </span>
                            {' '}from last hour
                        </p>
                    )}
                </div>
                <div className={`p-3 rounded-full ${colorClasses[color]}`}>
                    <Icon className="h-8 w-8" />
                </div>
            </div>
        </div>
    );
};

const MetricsCards = ({ stats }) => {
    return (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6">
            <MetricCard
                title="Total Alerts"
                value={stats?.total_alerts || 0}
                icon={AlertTriangle}
                trend={12}
                color="red"
            />
            <MetricCard
                title="Active Flows"
                value={stats?.active_flows || 0}
                icon={Activity}
                trend={-5}
                color="blue"
            />
            <MetricCard
                title="Detection Rate"
                value={`${(stats?.detection_rate || 0).toFixed(1)}%`}
                icon={TrendingUp}
                trend={8}
                color="green"
            />
            <MetricCard
                title="System Health"
                value="100%"
                icon={Shield}
                color="green"
            />
        </div>
    );
};

export default MetricsCards;

