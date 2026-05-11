const DFAStateViewer = ({ protocol = 'TCP' }) => {
    const states = {
        TCP: ['CLOSED', 'LISTEN', 'SYN_SENT', 'SYN_RECEIVED', 'ESTABLISHED', 'FIN_WAIT', 'CLOSE_WAIT', 'TIME_WAIT'],
        UDP: ['INIT', 'ACTIVE', 'CLOSED'],
        HTTP: ['IDLE', 'REQUEST_SENT', 'SUCCESS', 'REDIRECT', 'ERROR'],
    };

    return (
        <div className="bg-white shadow rounded-lg p-6">
            <h2 className="text-lg font-semibold text-gray-900 mb-4">DFA State Machine - {protocol}</h2>
            <div className="flex flex-wrap gap-3">
                {(states[protocol] || states.TCP).map((state, index) => (
                    <div key={state} className="relative">
                        <div className="px-4 py-2 border-2 border-primary-500 rounded-lg bg-primary-50">
                            <p className="text-sm font-medium text-primary-900">{state}</p>
                        </div>
                        {index < states[protocol].length - 1 && (
                            <div className="absolute top-1/2 -right-6 w-6 h-0.5 bg-primary-500"></div>
                        )}
                    </div>
                ))}
            </div>
        </div>
    );
};

export default DFAStateViewer;