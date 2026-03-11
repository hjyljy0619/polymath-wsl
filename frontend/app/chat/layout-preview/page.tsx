'use client';

export default function ChatLayoutPreviewPage() {
  return (
    <div className="shell">
      <header className="topbar">
        <div className="brand">
          <span className="brandDot" />
          <span>Polymath Chat V2 Preview</span>
        </div>
        <div className="statusRow">
          <span className="badge badgeOk">연결 정상</span>
          <span className="badge badgeOk">모델 로드 완료</span>
          <span className="badge badgeInfo">v34 Running</span>
        </div>
      </header>

      <main className="layout">
        <section className="panel">
          <div className="panelHead">
            <div className="panelTitle">대화 메인</div>
            <span className="badge badgeInfo">Primary</span>
          </div>

          <div className="chatScroll">
            <div className="msg user">오늘 시장 핵심만 간단히 보고, 실행 가능한 대응까지 정리해줘.</div>
            <div className="msg ai">
              <strong>요약:</strong> 반도체/AI 인프라 수급이 유지되고 변동성은 중립 수준입니다.
              <br />
              <strong>대응:</strong> KR/US 7종 점검 후 Top Pick은 가속 조건 충족 시만 집행하세요.
            </div>
            <div className="msg ai">
              <strong>다음 행동 추천:</strong> v34 수동 실행 후 결과 탭에서 최신 보고서를 확인하세요.
            </div>
          </div>

          <div className="composer">
            <div className="inputRow">
              <div className="fakeInput">메시지를 입력하세요...</div>
              <button className="btn">전송</button>
            </div>
            <div className="presetRow">
              <span className="preset">오늘 뉴스</span>
              <span className="preset">뉴스+종목</span>
              <span className="preset">창발 아이디어</span>
            </div>
            <div className="nextAction">
              <span>
                <strong>다음 행동:</strong> L3 프리뷰 검증을 먼저 실행하세요.
              </span>
              <button className="actionCta">지금 실행</button>
            </div>
          </div>
        </section>

        <aside className="panel">
          <div className="tabs">
            <div className="tab active">실행</div>
            <div className="tab">결과</div>
            <div className="tab">복구</div>
          </div>

          <div className="sideBody">
            <div className="card">
              <div className="cardTitle">v34 실행</div>
              <div className="runBtns">
                <div className="runBtn">오전 실행</div>
                <div className="runBtn">오후 실행</div>
                <div className="runBtn primary">수동 실행</div>
              </div>
            </div>

            <div className="card">
              <div className="cardTitle">현재 실행 상태</div>
              <div className="stack">
                <div className="metric">
                  <span>작업 ID</span>
                  <strong>v34_manual_...</strong>
                </div>
                <div className="metric">
                  <span>상태</span>
                  <span className="badge badgeInfo">Running</span>
                </div>
                <div className="metric">
                  <span>시작 시각</span>
                  <strong>15:10:39</strong>
                </div>
              </div>
            </div>

            <div className="card">
              <div className="cardTitle">최신 결과</div>
              <div className="stack">
                <div className="metric">
                  <span>v34</span>
                  <strong>SuperScreener_...1510.xlsx</strong>
                </div>
                <div className="metric">
                  <span>DeepDive</span>
                  <strong>AI_DeepDive_...1516.json</strong>
                </div>
                <div className="metric">
                  <span>상태</span>
                  <span className="badge badgeOk">업데이트됨</span>
                </div>
              </div>
            </div>

            <div className="card">
              <div className="cardTitle">복구 바로가기</div>
              <div className="stack">
                <div className="metric">
                  <span>진단</span>
                  <span className="badge badgeWarn">확인 필요</span>
                </div>
                <div className="metric">
                  <span>안전 복구</span>
                  <span className="badge badgeOk">준비됨</span>
                </div>
                <div className="metric">
                  <span>Codex 패킷</span>
                  <span className="badge badgeInfo">분석/수정/검증</span>
                </div>
              </div>
            </div>
          </div>
        </aside>
      </main>

      <div className="advanced">
        <span className="label">고급 상세(기본 접힘)</span>
        <span>Growth Report / 상세 로그 / L3 제안 / 운영 이력</span>
      </div>

      <style jsx>{`
        .shell {
          max-width: 1440px;
          margin: 0 auto;
          display: grid;
          gap: 14px;
          padding: 20px;
          background:
            radial-gradient(1200px 600px at 12% -20%, #dbeafe 0%, transparent 60%),
            radial-gradient(800px 500px at 100% -25%, #e0e7ff 0%, transparent 52%),
            #f3f7fd;
          min-height: 100vh;
          color: #10213e;
        }

        .topbar {
          background: linear-gradient(90deg, #0b1e3a 0%, #142d54 70%, #18345f 100%);
          color: #eaf2ff;
          border-radius: 16px;
          box-shadow: 0 10px 30px rgba(11, 30, 58, 0.08);
          display: flex;
          align-items: center;
          justify-content: space-between;
          padding: 14px 18px;
          gap: 12px;
          flex-wrap: wrap;
        }

        .brand {
          display: flex;
          align-items: center;
          gap: 10px;
          font-weight: 800;
          letter-spacing: 0.2px;
        }

        .brandDot {
          width: 10px;
          height: 10px;
          border-radius: 999px;
          background: #66d9ef;
          box-shadow: 0 0 16px #66d9ef;
        }

        .statusRow {
          display: flex;
          align-items: center;
          gap: 8px;
          flex-wrap: wrap;
        }

        .badge {
          border-radius: 999px;
          padding: 6px 11px;
          font-size: 12px;
          font-weight: 700;
          border: 1px solid transparent;
          white-space: nowrap;
        }

        .badgeInfo {
          background: #e0f2fe;
          color: #0b5f8a;
          border-color: #bee4fa;
        }

        .badgeOk {
          background: #dcfce7;
          color: #166534;
          border-color: #b9efcb;
        }

        .badgeWarn {
          background: #fff4da;
          color: #8a4a00;
          border-color: #f9d48f;
        }

        .layout {
          display: grid;
          grid-template-columns: minmax(0, 1.95fr) minmax(320px, 1fr);
          gap: 14px;
          min-height: 760px;
        }

        .panel {
          background: #fff;
          border: 1px solid #d7e2f0;
          border-radius: 16px;
          box-shadow: 0 10px 30px rgba(11, 30, 58, 0.08);
          overflow: hidden;
          display: flex;
          flex-direction: column;
        }

        .panelHead {
          padding: 12px 14px;
          border-bottom: 1px solid #d7e2f0;
          display: flex;
          justify-content: space-between;
          align-items: center;
          background: linear-gradient(180deg, #ffffff 0%, #f8fbff 100%);
        }

        .panelTitle {
          font-size: 13px;
          font-weight: 800;
          color: #0b1e3a;
          letter-spacing: 0.1px;
        }

        .chatScroll {
          flex: 1;
          padding: 14px;
          overflow: auto;
          background: linear-gradient(180deg, #ffffff 0%, #f9fbff 100%);
          display: grid;
          gap: 12px;
        }

        .msg {
          max-width: 86%;
          border-radius: 14px;
          padding: 11px 12px;
          border: 1px solid #d7e2f0;
          line-height: 1.45;
          font-size: 13px;
          box-shadow: 0 4px 16px rgba(16, 33, 62, 0.06);
        }

        .msg.user {
          justify-self: end;
          background: #e8f1ff;
          border-color: #c4dafd;
        }

        .msg.ai {
          justify-self: start;
          background: #fff;
        }

        .msg.ai strong {
          color: #0b1e3a;
        }

        .composer {
          border-top: 1px solid #d7e2f0;
          padding: 12px;
          background: #f8fbff;
          display: grid;
          gap: 10px;
        }

        .inputRow {
          display: grid;
          grid-template-columns: 1fr auto;
          gap: 10px;
        }

        .fakeInput {
          height: 44px;
          border: 1px solid #d7e2f0;
          border-radius: 12px;
          background: #fff;
          color: #8a98ad;
          display: flex;
          align-items: center;
          padding: 0 12px;
          font-size: 13px;
        }

        .btn {
          height: 44px;
          border-radius: 12px;
          border: 1px solid transparent;
          background: #0b1e3a;
          color: #eef5ff;
          font-size: 13px;
          font-weight: 800;
          padding: 0 14px;
        }

        .presetRow {
          display: flex;
          gap: 8px;
          flex-wrap: wrap;
        }

        .preset {
          border: 1px solid #cad8ea;
          background: #fff;
          color: #29466d;
          border-radius: 999px;
          font-size: 12px;
          font-weight: 700;
          padding: 7px 10px;
        }

        .nextAction {
          border: 1px dashed #98b8ef;
          background: #eef4ff;
          border-radius: 12px;
          padding: 10px 11px;
          display: flex;
          justify-content: space-between;
          align-items: center;
          gap: 10px;
          font-size: 12px;
          color: #194175;
        }

        .actionCta {
          background: #2b74ff;
          color: #fff;
          border-radius: 8px;
          padding: 7px 10px;
          font-size: 11px;
          font-weight: 800;
          border: none;
        }

        .tabs {
          display: grid;
          grid-template-columns: repeat(3, 1fr);
          gap: 6px;
          padding: 10px;
          background: #f8fbff;
          border-bottom: 1px solid #d7e2f0;
        }

        .tab {
          border: 1px solid #cad8ea;
          color: #355175;
          background: #fff;
          font-size: 12px;
          font-weight: 800;
          border-radius: 10px;
          text-align: center;
          padding: 8px 0;
        }

        .tab.active {
          background: #dce9ff;
          border-color: #9fbef4;
          color: #123a72;
        }

        .sideBody {
          padding: 12px;
          display: grid;
          gap: 10px;
        }

        .card {
          border: 1px solid #d7e2f0;
          background: #fff;
          border-radius: 12px;
          padding: 10px;
          display: grid;
          gap: 8px;
        }

        .cardTitle {
          font-size: 12px;
          font-weight: 800;
          color: #0b1e3a;
        }

        .stack {
          display: grid;
          gap: 7px;
        }

        .metric {
          font-size: 12px;
          color: #29476e;
          display: flex;
          justify-content: space-between;
          gap: 8px;
        }

        .runBtns {
          display: grid;
          grid-template-columns: 1fr 1fr;
          gap: 8px;
        }

        .runBtn {
          border-radius: 10px;
          padding: 9px;
          font-size: 12px;
          font-weight: 800;
          border: 1px solid #adc7f3;
          background: #ecf4ff;
          color: #1b4f95;
          text-align: center;
        }

        .runBtn.primary {
          grid-column: 1 / -1;
          background: #173a70;
          border-color: #173a70;
          color: #eef5ff;
        }

        .advanced {
          border: 1px dashed #b8cce8;
          background: #f6faff;
          border-radius: 14px;
          padding: 12px;
          font-size: 12px;
          color: #446188;
          display: flex;
          justify-content: space-between;
          align-items: center;
          gap: 8px;
          flex-wrap: wrap;
        }

        .label {
          font-weight: 800;
          color: #1f3d67;
        }

        @media (max-width: 1080px) {
          .layout {
            grid-template-columns: 1fr;
          }
        }
      `}</style>
    </div>
  );
}
