import re

def verify_cot_logic():
    # Use a mock response that simulates the new CoT format
    mock_response = """
    [논리적 추론]
    1. 사용자의 인사("안녕")를 감지함.
    2. 과거 대화 맥락 없음.
    3. 친근하게 인사로 답해야 함.

    [최종 답변]
    안녕하세요! 오늘도 도와드릴까요?
    """
    
    # Check if we can identify the CoT section versus the Final Answer
    cot_pattern = r"\[논리적 추론\](.*?)\[최종 답변\]"
    match = re.search(cot_pattern, mock_response, re.DOTALL)
    
    print("="*50)
    print("TESTING CoT PARSING")
    print("="*50)
    
    if match:
        print("[PASS] CoT Section Identified:")
        print(match.group(1).strip())
        
        # Verify the rest is the answer
        final_answer = mock_response.split("[최종 답변]")[1].strip()
        print("\n[PASS] Final Answer Identified:")
        print(final_answer)
    else:
        print("[FAIL] Could not parse CoT format.")

if __name__ == "__main__":
    verify_cot_logic()
