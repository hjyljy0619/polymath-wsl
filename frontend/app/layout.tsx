import "./globals.css";
import type { Metadata } from "next";
import { BackendReady } from "@/components/BackendReady";
import { GlobalErrorBoundary } from "@/components/GlobalErrorBoundary";

export const metadata: Metadata = {
  title: "Polymath Pro",
  description: "Polymath Pro UI (Chat + Insights)",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="ko">
      <body>
        <GlobalErrorBoundary>
          <BackendReady>{children}</BackendReady>
        </GlobalErrorBoundary>
      </body>
    </html>
  );
}
