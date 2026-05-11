import { useState, useEffect } from 'react';
import {
    LineChart,
    Line,
    AreaChart,
    Area,
    XAxis,
    YAxis,
    CartesianGrid,
    Tooltip,
    Legend,
    ResponsiveContainer,
} from 'recharts';
import { metricsAPI } from '../services/api';
import { format, parseISO } from 'date-fns';

const TrafficGraph = ({ hours = 24 }) => {
    const [data, setData] = useState([]);
    const [loading, setLoading] = useState(true);
    const [chartType, setChartType] = useState('line'); // 'line' or 'area'

    useEffect(() => {
        loadData();
        const interval = setInterval(loadData, 60000); // Refresh every minute
        return () => clearInterval(interval);
    }, [hours]);

    const loadData = async () => {
        try {
            setLoading(true);
            const metrics = await metricsAPI.getAnomalyMetrics(hours);

            // Format data for chart
            const formatted = (metrics.timeline || []).map((item) => ({
                time: format(parseISO(item.hour), 'HH:mm'),
                fullTime: item.hour,
                count: item.count,
            }));

            setData(formatted);
        } catch (error) {
            console.error('Failed to load traffic data:', error);
        } finally {
            setLoading(false);
        }
    };

    const CustomTooltip = ({ active, payload }) => {
        if (active && payload && payload.length) {
            return (
                <div className="bg-white p-3 border border-gray-200 rounded shadow-lg">
                    <p className="text-sm font-medium text-gray-900">
                        {format(parseISO(payload[0].payload.fullTime), 'PPpp')}
                    </p>
                    <p className="text-sm text-gray-600">
                        Anomalies: <span className="font-semibold">{payload[0].value}</span>
                    </p>
                </div>
            );
        }
        return null;
    };

    if (loading) {
        return (
            <div className="bg-white shadow rounded-lg p-6">
                <div className="animate-pulse">
                    <div className="h-4 bg-gray-200 rounded w-1/4 mb-4"></div>
                    <div className="h-64 bg-gray-200 rounded"></div>
                </div>
            </div>
        );
    }

    return (
        <div className="bg-white shadow rounded-lg p-6">
            <div className="flex justify-between items-center mb-4">
                <h2 className="text-lg font-semibold text-gray-900">Anomaly Timeline</h2>
                <div className="flex space-x-2">
                    <button
                        onClick={() => setChartType('line')}
                        className={`px-3 py-1 text-sm rounded ${
                            chartType === 'line'
                                ? 'bg-primary-600 text-white'
                                : 'bg-gray-100 text-gray-700 hover:bg-gray-200'
                        }`}
                    >
                        Line
                    </button>
                    <button
                        onClick={() => setChartType('area')}
                        className={`px-3 py-1 text-sm rounded ${
                            chartType === 'area'
                                ? 'bg-primary-600 text-white'
                                : 'bg-gray-100 text-gray-700 hover:bg-gray-200'
                        }`}
                    >
                        Area
                    </button>
                </div>
            </div>

            {data.length === 0 ? (
                <div className="h-64 flex items-center justify-center text-gray-500">
                    No data available for the selected time range
                </div>
            ) : (
                <ResponsiveContainer width="100%" height={300}>
                    {chartType === 'line' ? (
                        <LineChart data={data} margin={{ top: 5, right: 30, left: 20, bottom: 5 }}>
                            <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f0" />
                            <XAxis
                                dataKey="time"
                                stroke="#6b7280"
                                style={{ fontSize: '12px' }}
                            />
                            <YAxis stroke="#6b7280" style={{ fontSize: '12px' }} />
                            <Tooltip content={<CustomTooltip />} />
                            <Legend />
                            <Line
                                type="monotone"
                                dataKey="count"
                                stroke="#3b82f6"
                                strokeWidth={2}
                                dot={{ r: 4 }}
                                activeDot={{ r: 6 }}
                                name="Anomalies"
                            />
                        </LineChart>
                    ) : (
                        <AreaChart data={data} margin={{ top: 5, right: 30, left: 20, bottom: 5 }}>
                            <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f0" />
                            <XAxis
                                dataKey="time"
                                stroke="#6b7280"
                                style={{ fontSize: '12px' }}
                            />
                            <YAxis stroke="#6b7280" style={{ fontSize: '12px' }} />
                            <Tooltip content={<CustomTooltip />} />
                            <Legend />
                            <Area
                                type="monotone"
                                dataKey="count"
                                stroke="#3b82f6"
                                fill="#3b82f6"
                                fillOpacity={0.3}
                                strokeWidth={2}
                                name="Anomalies"
                            />
                        </AreaChart>
                    )}
                </ResponsiveContainer>
            )}

            <div className="mt-4 flex justify-between text-sm text-gray-600">
                <div>
                    <span className="font-medium">Total Anomalies:</span>{' '}
                    {data.reduce((sum, item) => sum + item.count, 0)}
                </div>
                <div>
                    <span className="font-medium">Time Range:</span> Last {hours} hours
                </div>
            </div>
        </div>
    );
};

export default TrafficGraph;

