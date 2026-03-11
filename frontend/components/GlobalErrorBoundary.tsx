"use client";

import React from "react";

export class GlobalErrorBoundary extends React.Component<{ children: React.ReactNode }, { hasError: boolean, error: any }> {
    constructor(props: any) {
        super(props);
        this.state = { hasError: false, error: null };
    }

    static getDerivedStateFromError(error: any) {
        return { hasError: true, error };
    }

    componentDidCatch(error: any, errorInfo: any) {
        console.error("Global Catch:", error, errorInfo);
    }

    render() {
        if (this.state.hasError) {
            return (
                <div className="fixed inset-0 z-[9999] flex flex-col items-center justify-center bg-white p-8 text-red-600">
                    <h1 className="text-3xl font-bold mb-4">치명적 오류 발생 (Global Error)</h1>
                    <p className="mb-2 text-lg text-gray-700">죄송합니다. 앱을 표시하는 도중 문제가 발생했습니다.</p>
                    <div className="bg-gray-100 p-6 rounded-xl border border-red-200 w-full max-w-2xl overflow-auto my-4">
                        <code className="text-sm font-mono break-all">
                            {String(this.state.error?.message || this.state.error)}
                        </code>
                    </div>
                    <button
                        className="px-6 py-3 bg-red-600 text-white rounded-xl font-bold hover:bg-red-700 transition-colors shadow-lg"
                        onClick={() => window.location.reload()}
                    >
                        앱 새로고침 (Retry)
                    </button>
                </div>
            );
        }

        return this.props.children;
    }
}
