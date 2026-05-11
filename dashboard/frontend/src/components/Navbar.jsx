import { Link, useLocation } from 'react-router-dom';
import { Shield, Activity, BarChart3, Settings } from 'lucide-react';

const Navbar = () => {
    const location = useLocation();

    const isActive = (path) => {
        return location.pathname === path;
    };

    const navLinks = [
        { path: '/', label: 'Dashboard', icon: Activity },
        { path: '/alerts', label: 'Alerts', icon: Shield },
        { path: '/metrics', label: 'Metrics', icon: BarChart3 },
        { path: '/settings', label: 'Settings', icon: Settings },
    ];

    return (
        <nav className="bg-white shadow-lg">
            <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
                <div className="flex justify-between h-16">
                    <div className="flex">
                        <div className="flex-shrink-0 flex items-center">
                            <Shield className="h-8 w-8 text-primary-600" />
                            <span className="ml-2 text-xl font-bold text-gray-900">
                Anomaly Detection
              </span>
                        </div>

                        <div className="hidden sm:ml-6 sm:flex sm:space-x-8">
                            {navLinks.map(({ path, label, icon: Icon }) => (
                                <Link
                                    key={path}
                                    to={path}
                                    className={`inline-flex items-center px-1 pt-1 border-b-2 text-sm font-medium ${
                                        isActive(path)
                                            ? 'border-primary-500 text-gray-900'
                                            : 'border-transparent text-gray-500 hover:border-gray-300 hover:text-gray-700'
                                    }`}
                                >
                                    <Icon className="h-4 w-4 mr-2" />
                                    {label}
                                </Link>
                            ))}
                        </div>
                    </div>

                    <div className="flex items-center">
                        <div className="flex items-center space-x-2">
                            <div className="h-2 w-2 bg-green-500 rounded-full animate-pulse"></div>
                            <span className="text-sm text-gray-600">System Online</span>
                        </div>
                    </div>
                </div>
            </div>
        </nav>
    );
};

export default Navbar;

