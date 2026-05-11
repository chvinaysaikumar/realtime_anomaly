import { useState, useEffect } from 'react';
import { Brain, TrendingUp } from 'lucide-react';
import { modelsAPI } from '../services/api';

const ModelInfo = () => {
    const [models, setModels] = useState([]);

    useEffect(() => {
        loadModels();
    }, []);

    const loadModels = async () => {
        try {
            const data = await modelsAPI.getModels();
            setModels(data.models || []);
        } catch (error) {
            console.error('Failed to load models:', error);
        }
    };

    return (
        <div className="bg-white shadow rounded-lg p-6">
            <h2 className="text-lg font-semibold text-gray-900 mb-4 flex items-center">
                <Brain className="w-5 h-5 mr-2" />
                ML Models
            </h2>
            <div className="space-y-4">
                {models.map((model) => (
                    <div key={model.model_name} className="border border-gray-200 rounded-lg p-4">
                        <div className="flex justify-between items-start mb-2">
                            <div>
                                <h3 className="font-medium text-gray-900">{model.model_name}</h3>
                                <p className="text-sm text-gray-500">v{model.model_version}</p>
                            </div>
                            <span className={`px-2 py-1 rounded text-xs ${model.is_active ? 'bg-green-100 text-green-800' : 'bg-gray-100 text-gray-800'}`}>
                {model.is_active ? 'Active' : 'Inactive'}
              </span>
                        </div>
                        <div className="grid grid-cols-2 gap-2 text-sm">
                            <div>
                                <p className="text-gray-500">Accuracy</p>
                                <p className="font-medium">{(model.metrics.accuracy * 100).toFixed(1)}%</p>
                            </div>
                            <div>
                                <p className="text-gray-500">F1 Score</p>
                                <p className="font-medium">{(model.metrics.f1_score * 100).toFixed(1)}%</p>
                            </div>
                        </div>
                    </div>
                ))}
            </div>
        </div>
    );
};

export default ModelInfo;

