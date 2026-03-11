# -*- coding: utf-8 -*-
"""
Polymath - 메인 실행 파일
"""

import os
import time
import subprocess
import httpx
from fastapi import FastAPI

app = FastAPI()  # FastAPI 애플리케이션 생성

class PolymathServer:
    def __init__(self):
        self.base_url = "http://localhost:8000"

    def stop_existing_servers(self):
        os.system('taskkill /F /IM polymath_backend.exe')  # 기존 서버 종료

    def clear_cache(self):
        cache_dir = "path_to_cache_directory"  # 캐시 디렉토리 경로
        for filename in os.listdir(cache_dir):
            file_path = os.path.join(cache_dir, filename)
            try:
                if os.path.isfile(file_path):
                    os.unlink(file_path)  # 파일 삭제
            except Exception as e:
                print(f"[ERROR] 캐시 삭제 실패: {str(e)}")

    def start_server(self):
        try:
            subprocess.Popen(['uvicorn', 'main:app', '--host', '0.0.0.0', '--port', '8000'])  # 서버 시작
            print("서버가 성공적으로 시작되었습니다!")
        except Exception as e:
            print(f"[ERROR] 서버 시작 중 오류 발생: {e}")

    def run(self):
        self.stop_existing_servers()
        self.clear_cache()
        time.sleep(2)  # 서버가 완전히 종료될 때까지 대기
        self.start_server()

# 메인 실행
if __name__ == "__main__":
    server = PolymathServer()
    server.run()