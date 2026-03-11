"use client";

import { useState } from "react";

export function TopBar() {
  const [privacy, setPrivacy] = useState(true);

  return (
    <div className="px-4 pt-4">
      <div className="card px-4 py-3 flex items-center gap-4">
        <div className="text-xl font-bold">Polymath Pro</div>

        <div className="flex-1 btn px-3 py-2 text-sm text-[color:var(--muted)]">
          Ctrl+K  명령어 / 검색 (파일, 실행기록, 프롬프트, 채팅)
        </div>

        <div className="flex flex-wrap gap-2 items-center justify-end">
          <span className="pill pillFast">빠른응답: Groq</span>
          <span className="pill pillReason">추론: DeepSeek</span>
          <span className="pill pillVerify">검증: 로컬</span>
          <span className="pill pillSynth">종합: Gemini</span>
          <button
            className="pill pillPrivacy hover:opacity-90"
            onClick={() => setPrivacy(v => !v)}
            title="프라이버시 모드 (원격 제공자에게 데이터 익명화/메모리 비활성화)"
          >
            프라이버시
          </button>
        </div>
      </div>
    </div>
  );
}
