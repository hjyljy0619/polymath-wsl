"use client";

import { TopBar } from "@/components/TopBar";
import { AppNav } from "@/components/AppNav";

export function BackendReady({ children }: { children: React.ReactNode }) {
  // v36 patch request: Removed blocking backend check ("백엔드 서버 시작 중...")
  // Render immediately.
  return (
    <>
      <TopBar />
      <AppNav />
      <main className="px-4 pb-8">
        <div style={{ display: 'none' }}>v36-force-update</div>
        {children}
      </main>
    </>
  );
}
