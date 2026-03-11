"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";

export default function Home() {
    const router = useRouter();

    useEffect(() => {
        router.push("/chat");
    }, [router]);

    return (
        <div className="flex h-screen w-full items-center justify-center bg-[#f5f5f0] text-[#2b2826]">
            <div className="text-center">
                <h1 className="text-xl font-semibold">Polymath Pro</h1>
                <p className="mt-2 opacity-70">Loading Interface...</p>
            </div>
        </div>
    );
}
