# 쿠팡 파트너스 쇼츠 반자동 제작 프로그램

상품 정보와 이미지를 넣으면 `shorts.mp4`와 복붙용 텍스트를 만들어 줍니다.
**업로드 기능은 없습니다.** 결과물을 직접 검수한 뒤 올리세요.

## 실행 방법 (Windows)

1. [Python 3.11 이상](https://www.python.org/downloads/) 설치 (설치 화면에서 **Add python.exe to PATH** 체크)
2. PowerShell에서 `winget install --id Gyan.FFmpeg -e` 실행
3. 이 폴더의 `run.bat` 더블클릭 (처음 한 번은 패키지 설치로 몇 분 걸림)
4. 브라우저에 열린 화면에서 ① 입력 → ② 대본 확인 → ③ 결과 순서로 진행
5. `output/YYYYMMDD_상품명/` 폴더의 결과물을 검수하고 직접 업로드

수동 실행: `pip install -r requirements.txt` 후 `python -m streamlit run app.py`

## 폴더 구조

```
shorts-maker/
├─ app.py              화면 (Streamlit)
├─ run.bat             Windows 실행 파일
├─ requirements.txt
├─ core/
│  ├─ script.py        훅 스타일, 초안, 표현 점검, Claude 대본(선택)
│  ├─ info.py          upload_info.txt / script.txt, 대가성 문구 강제 삽입
│  ├─ tts.py           edge-tts 음성
│  ├─ captions.py      스타일별 자막 디자인
│  ├─ render.py        FFmpeg 영상 합성
│  ├─ fonts.py         한글 폰트 탐색·검증
│  └─ projects.py      작업 저장·불러오기
├─ fonts/              (선택) 직접 쓸 한글 폰트
├─ tests/
└─ output/             결과물 (git에 올라가지 않음)
```

## 알아둘 점

- 음성 생성(edge-tts)은 인터넷이 필요하며, 대본 문장이 Microsoft 서버로 전송됩니다.
- 영상 길이는 25~45초로 자동 조절됩니다. 조절 범위를 넘으면 대본 수정 안내가 나옵니다.
- 기존 작업을 불러와 다시 만들면 같은 폴더의 결과를 덮어씁니다.
- Claude 자동 대본은 API 키가 있을 때만 켜집니다(유료). 키는 파일에 저장하지 않습니다.
  다른 모델을 쓰려면 환경변수 `CLAUDE_MODEL`을 지정하세요.
- 표현 점검은 정해진 규칙으로 찾는 보조 기능입니다. 경고가 없어도 직접 확인해야 합니다.
