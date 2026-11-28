# 장기 투자 체크

BTC·ETH를 1~2년 보유하는 관점에서 일봉·주봉·월봉을 확인하기 위한 무료 웹 프로젝트.

## 현재 준비된 데이터

- Coin Metrics Community API의 실제 일별 자료를 사용합니다. 거래소별 BTCUSDT 캔들이 아닌 USD 일별 기준가격입니다.
- BTC: 가격·MVRV·해시레이트·총발행액. ETH: 가격. 미지원 지표는 null입니다.
- Wilder RSI(14), EMA MACD(12,26,9), 200일 평균, MVRV에서 도출한 실현가격·NUPL, 해시레이트 30/60일 평균, 총발행액 기준 Puell을 계산합니다.
- 일요일과 월말이 지난 완결 구간만 주봉·월봉 계산에 씁니다. 기간별 RSI와 MACD는 따로 계산합니다.
- 낙폭은 제공된 이력의 일별 가격 최고치 대비 값이며 장중 최고가 대비 값이 아닙니다.
- 고래 보유량은 1,000~10,000 BTC 주소가 보유한 BTC 합계를 봅니다. BTC 도미넌스와 함께 BGeometrics가 일별로 갱신하는 원본 차트를 표시합니다. 주소 잔액 변화에는 수탁 이동과 주소의 구간 이동도 포함됩니다.
- 스테이블코인 시총은 Stablecoin Beat의 par-supply입니다. 법정화폐 연동 자산의 유통 액면가를 달러로 환산한 일별 시계열이며, 화면의 30일 변화율은 정확히 30일 전 공개 관측값이 있을 때 표시합니다.

## 데이터 갱신

프로젝트 폴더에서 `python scripts/refresh_web.py`를 실행하면 가격 및 스테이블코인 데이터를 갱신합니다. API 키와 추가 Python 패키지는 필요 없습니다. 가격 수집이 실패하면 이전 배포가 유지됩니다. 스테이블코인 수집만 실패하면 GitHub Actions는 지난 배포의 스테이블코인 자료를 유지하고 가격은 갱신합니다.

수치·달력·캐시 검증: `python scripts/test_market.py`

`market-data.json`은 수집 시각과 지표별 기준일을 담습니다. 미래의 값이나 미제공 값을 채우지 않습니다.

## 출처와 이용 조건

- https://github.com/coinmetrics/data
- https://community-api.coinmetrics.io/v4/timeseries/asset-metrics
- https://creativecommons.org/licenses/by-nc/4.0/
- IDMS Stablecoin Beat, [par-supply](https://stablecoinbeat.com/charts/market-cap/), [CC BY 4.0](https://stablecoinbeat.com/terms/). UTC 기준 완료 일자만 필터링하고 대시보드에서 변화율을 계산합니다.
- BGeometrics, [고래 주소 보유량](https://charts.bgeometrics.com/distribution_coin_whale_dark.html) 및 [BTC 도미넌스](https://charts.bgeometrics.com/bitcoin_dominance_g_dark.html). [비상업 임베드 조건](https://bgeometrics.com/terms/)을 따릅니다.

Coin Metrics Community의 비상업 이용 및 출처 표시 조건을 따릅니다. 원본 데이터를 계산·기간 집계한 값이며 다른 업체의 entity-adjusted 지표와 동일하다고 주장하지 않습니다.

## 화면 기준

사용자가 고른 두 번째 시안: 어두운 남색 배경, 민트색 가격 차트, BTC·ETH 전환, 일봉·주봉·월봉, MVRV·주봉 RSI·해시리본 요약. 모바일 우선이며 PC도 지원합니다.

## 실행

공개 대시보드는 https://tnduf1101-web.github.io/coin-market-dashboard/ 에서 열 수 있습니다. 로컬에서 실행하려면 Python 3가 설치된 PC에서 `start.cmd`를 실행하고 http://127.0.0.1:8765 를 엽니다.

처음 받은 뒤 갱신하지 않으면 저장된 스냅샷을 보여줍니다. 화면의 자료 기준일을 확인하세요. 로컬 서버 실행 자체는 데이터를 갱신하지 않습니다.

거래소 순유입과 SOPR은 아직 연결하지 않았습니다. ETH의 MVRV·실현가격·NUPL은 미제공이며 채굴 지표는 BTC에만 적용합니다.

## 무료 공개 배포

GitHub 공개 저장소의 **Settings → Pages → Source**에서 **GitHub Actions**를 선택합니다. `.github/workflows/pages.yml`이 매일 한국시간 오전 11시 17분을 기준으로 데이터를 수집하고 `web/`을 배포합니다. 기본 브랜치 변경이나 Actions 탭의 수동 실행으로도 갱신할 수 있습니다. 수집에 실패하면 이전 배포가 유지됩니다. 공개 저장소에서 활동이 60일간 없으면 GitHub가 예약 실행을 중지할 수 있습니다. 화면의 자료 기준일을 확인하고 필요하면 Actions 탭에서 워크플로를 다시 활성화하세요.

차트는 Coin Metrics 일별 USD 기준가를 사용합니다. 주·월 차트는 완료된 기간의 마지막 기준가를 연결한 선 차트입니다.

Chart.js 4.4.8 및 Bootstrap Icons 1.11.3(MIT)을 web/vendor에 포함했습니다. 소스는 일반 HTML·CSS·JavaScript이므로 빌드나 npm 설치 없이 실행합니다.
