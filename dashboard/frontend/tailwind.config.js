/** @type {import('tailwindcss').Config} */
export default {
    content: [
        "./index.html",
        // >>> FIX IS HERE <<<
        "./src/**/*.{js,ts,jsx,tsx}",
    ],
    theme: {
        extend: {
            colors: {
                primary: {
                    50: '#eff6ff',
                    100: '#dbeafe',
                    500: '#3b82f6',
                    600: '#2563eb',
                    700: '#1d4ed8',
                },
                severity: {
                    low: '#10b981',
                    medium: '#f59e0b',
                    high: '#f97316',
                    critical: '#ef4444',
                }
            },
        },
    },
    plugins: [],
}
