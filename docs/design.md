# 디자인 가이드

로데아트센터 홈페이지의 차분한 공연장 톤(네이비·아이보리·골드)을 이어받아, 업무용 화면에서 오래 봐도 피로하지 않도록 구성했습니다.

## 추천 컬러

| 역할 | 이름 | HEX | 사용처 |
|---|---|---|---|
| Primary | Navy | `#24394B` | 사이드바, 주요 버튼, 차트 1순위 |
| Background | Ivory | `#F7F5EF` | 콘텐츠 배경 |
| Accent | Gold | `#B39A6B` | 강조 라벨, 매출 막대, 선택 상태 |
| Secondary | Forest | `#506E62` | 예약 추이 선, 긍정 지표, 보조 차트 |
| Text | Charcoal | `#292929` | 본문 텍스트 |

- 카드: 흰색(`#FFFFFF`) + 아주 옅은 테두리, 배경 Ivory 위에 배치
- 상태 색: 성공 Forest, 경고 Gold 계열, 오류는 채도를 낮춘 Brick(`#9A4634`, 배경 `#F6E7E3`) — 빨강·초록 원색은 쓰지 않음
- 차트 팔레트 순서: Navy → Gold → Forest → Sage(`#8FA99E`) → Sand(`#CDB991`) → Slate Blue(`#5B7389`)
- 대비: Navy 위 흰 글자, Ivory 위 Charcoal 글자 모두 WCAG AA 이상

## 타이포그래피

- 본문: Pretendard (한글 가독성)
- 로고·섹션 영문 라벨: 세리프(로고 "RODE") + 넓은 자간 대문자 라벨 ("BUSINESS OVERVIEW")
- 숫자 KPI: Pretendard SemiBold, tabular figures

Tailwind 토큰은 `frontend/tailwind.config.js` 의 `navy / ivory / gold / forest / charcoal` 스케일에 정의되어 있습니다.
