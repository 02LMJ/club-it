# Pretendard 폰트

- 출처: https://github.com/orioncactus/pretendard (npm `pretendard@1.3.9`)
- 라이선스: SIL Open Font License 1.1 (앱에 포함·배포 가능, 폰트 파일 자체 판매 금지)
- 용량을 줄이려고 **KS X 1001 한글 2,350자 + 영문·숫자·기본 기호**만 남긴 subset 입니다 (굵기 4개, 합계 약 1.7MB).
  여기에 없는 글자(예: 똠, 햏 같은 드문 글자)는 기기 기본 폰트로 자동 대체되어 보입니다.
- 다시 만들 때: `pyftsubset Pretendard-Regular.ttf --text-file=ksx.txt --unicodes="U+0020-007E,U+3131-318E,..." --output-file=...`
