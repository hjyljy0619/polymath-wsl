"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

export function AppNav() {
  const p = usePathname();
  const active = (href: string) => p === href || (href !== "/" && p.startsWith(href));
  return (
    <div className="px-4 mt-3">
      <div className="flex gap-2">
        <Link href="/chat" className={`tab ${active("/chat") ? "tabActive" : ""}`}>채팅</Link>
        <Link href="/insights" className={`tab ${active("/insights") ? "tabActive" : ""}`}>인사이트 / 차트</Link>
      </div>
    </div>
  );
}
