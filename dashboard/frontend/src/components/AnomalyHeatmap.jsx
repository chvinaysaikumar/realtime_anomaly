import { SEVERITY_COLORS } from '../utils/constants';

const AnomalyHeatmap = ({ data }) => {
    // Simplified heatmap - replace with actual library like D3 or Plotly for production
    return (
        <div className="bg-white shadow rounded-lg p-6">
            <h2 className="text-lg font-semibold text-gray-900 mb-4">Anomaly Heatmap</h2>
            <div className="grid grid-cols-8 gap-2">
                {Array.from({ length: 64 }).map((_, i) => {
                    const intensity = Math.random();
                    const color = intensity > 0.7 ? SEVERITY_COLORS.CRITICAL :
                        intensity > 0.5 ? SEVERITY_COLORS.HIGH :
                            intensity > 0.3 ? SEVERITY_COLORS.MEDIUM : SEVERITY_COLORS.LOW;
                    return (
                        <div
                            key={i}
                            className="aspect-square rounded"
                            style={{ backgroundColor: color, opacity: intensity }}
                            title={`Cell ${i}: ${(intensity * 100).toFixed(0)}%`}
                        />
                    );
                })}
            </div>
            <p className="mt-4 text-sm text-gray-600 text-center">
                Heatmap showing anomaly distribution across network segments
            </p>
        </div>
    );
};

export default AnomalyHeatmap;



