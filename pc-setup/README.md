# PC 세팅팩 — 임대 PC 2대 (2026-12-18)

> ## ⚠ 새 스크립트 공통 규칙 (AG-20261220-OPT-TECH-01 S4 · 12/20 설치 실패 3회에서 나온 것)
> 1. **인코딩**: `-File` 로 실행되는 `.ps1` = **UTF-8 BOM**. `irm … | iex` 로 실행되는 설치기 = **BOM 없음**(BOM 이 첫 줄을 깨뜨려 파싱 실패). BOM 이 꼭 필요한 파일을 받아 실행할 땐 `irm URL -OutFile $f; powershell -File $f`.
> 2. **시간 제한**: 외부 명령은 전부 `Run`(Start-Process + `$null = $p.Handle` + `WaitForExit(ms)` + 초과 시 Kill) 으로. PS 5.1 은 핸들을 먼저 잡지 않으면 ExitCode 가 비어 성공도 실패로 보임.
> 3. **git 무대기**: `GIT_TERMINAL_PROMPT=0` · `GCM_INTERACTIVE=never` — 로그인 창 대기 = 콘솔 멈춤의 원인.
> 4. **ffmpeg 종료는 자기 것만**: 명령줄(경로·`-f concat`·`owpoly`)로 골라서. `Get-Process ffmpeg | Stop-Process` 전체 종료 금지(자동 업로드·다른 송출까지 죽음).
> 5. **대표가 넣는 명령은 한 줄**, 결과는 초록 `OK` 또는 빨간 `X + 캡처해 주세요`. 여러 줄 안내 금지.
> 6. **생존 신호**: 예약 작업은 끝날 때 `pc-setup/extras/heartbeat.py set <작업명> ok|fail --every-min <주기>` 를 남긴다. main 올리기는 우체부(`AGKUN-Postman`)에게 맡긴다(렌더 워커·주식 알림만 예외).
> 7. **콘솔 클릭 주의**: 원격 PowerShell 창을 클릭하면 '선택' 모드로 멈춘다 → `Esc`.


솔인챈트용으로 빌린 **Windows 임대 PC 2대**(리모트 원격접속)를 바로 쓸 수 있게 만든 원클릭 세팅팩.
`agkun-hub`(비공개 원본)과 공개 배포 미러(`kddo32453245-source.github.io/pc-setup/`)에 같은 내용이 올라간다.

| PC | 역할 | 폴더 | 한 줄 설치 (리모트 화면 PowerShell에 붙여넣기) |
| --- | --- | --- | --- |
| **PC 1** | AGKUN 24시간 유튜브 라이브 송출기 | `pc1-live/` | `irm https://raw.githubusercontent.com/kddo32453245-source/kddo32453245-source.github.io/main/pc-setup/pc1-live/setup-live.ps1 -UseBasicParsing \| iex` |
| **PC 2** | 클로드 코드 + 영상 렌더링 서버 (+ agkun-hub 자동 작업 워커) | `pc2-dev/` | `irm https://raw.githubusercontent.com/kddo32453245-source/kddo32453245-source.github.io/main/pc-setup/pc2-dev/setup-dev.ps1 -UseBasicParsing \| iex` |
| **PC 2** | Lowpoly Town 24시간 유튜브 라이브 송출기 (`C:\Users\Win\Lowpoly-Live`, agkun-hub 워커와 분리) | `pc2-lowpoly-live/` | `irm https://raw.githubusercontent.com/kddo32453245-source/kddo32453245-source.github.io/main/pc-setup/pc2-lowpoly-live/setup-lowpoly-live.ps1 -UseBasicParsing \| iex` |
| **PC 2** | 밤사이 지표 자동 수집기 (매일 23:30 KST → `agkun-hub/metrics/`, 공개 페이지만) | `pc2-metrics/` | `irm https://raw.githubusercontent.com/kddo32453245-source/kddo32453245-source.github.io/main/pc-setup/pc2-metrics/setup-metrics-task.ps1 -UseBasicParsing \| iex` |

## 구성

```
pc-setup/
  pc1-live/
    setup-live.ps1          PC 1 원클릭 세팅 (winget: OBS Studio·FFmpeg·Python → 파일 내려받기 → 바로가기 → 3분 동기화 예약)
    start-24h-stream.bat    실제 송출 (FFmpeg, playlist.txt 설정 읽음 · 11시간 30분(41,400초)마다 자동 재연결)
    stop-live.bat           라이브 정지
    sync-live-config.ps1    3분마다 playlist.txt 변경 확인 → 자산 갱신 · 방송 재시작
    playlist.txt            라이브 설정 (영상·오디오·max_seconds 등)  ← 바뀌면 PC 1 이 자동 반영
    assets/
      rainy-night-lofi-loop-1080p.mp4  16:9 1920×1080 · 30fps · 24.0초 무봉제 루프 · 무음 — 비 오는 밤 창가·도시 불빛 로파이 (텍스트·실명·워터마크 0건)
      agkun-all-tracks-loop.m4a AGKUN 정식 발매 전곡 순환 — Content ID 테스트용 (발매 37곡 × 30초 · 17:16 · -14.0 LUFS · 21.4MB)
    qc/sheet-loop-16x9.jpg  루프 영상 검수 시트 (12컷)
    README.md               3단계 초간단 가이드
  pc2-dev/
    setup-dev.ps1           PC 2 원클릭 세팅 (winget: Git·Node LTS·Python 3.12·FFmpeg·gh → claude-code → agkun-hub 복제 → pip → 워커 예약)
    watch-agkun-hub.ps1     3분마다 git pull → jobs/pending/ 검증·처리(화이트리스트 렌더 2종만) → jobs/done/ → commit/push
    fonts/                  렌더러용 폰트 (NotoSansKR-VF.ttf · InterBlack.ttf)
    README.md               클로드 로그인 · /plugin 2줄 · 렌더러 실행법 · 워커
  pc2-lowpoly-live/
    setup-lowpoly-live.ps1  PC 2 Lowpoly 라이브 원클릭 세팅 (FFmpeg 확인 → 자산·스크립트 내려받기 → 스트림 키 → 바로가기 → 3분 동기화 예약)
    start-lowpoly-live.bat  Lowpoly Town 26분 루프 합본 송출 (FFmpeg, 11시간 30분(41,400초)마다 자동 재연결 · 창 제목 LOWPOLY 24H LIVE)
    stop-lowpoly-live.bat   Lowpoly 송출 프로세스만 정밀 종료 (agkun-hub 렌더 ffmpeg 보호)
    sync-lowpoly-config.ps1 3분마다 playlist.txt 확인 → 자산 갱신 · Lowpoly FFmpeg 만 재시작
    playlist.txt            Lowpoly 라이브 설정 (영상·max_seconds·비트레이트)
    assets/lowpoly-town-24h-loop-720p30.mp4  Vol.1+Vol.2+Vol.3(재싱크) 720p30 루프 합본 26:27(68.8MB, 자체 오디오)
    qc/sheet-loop-720p30.jpg  루프 합본 검수 시트 (9컷)
    README.md               3단계 가이드 · PC 2 agkun-hub 워커와 공존 규칙
  pc2-metrics/
    setup-metrics-task.ps1  PC 2 지표 수집 예약 작업 등록 (AGKUN-Metrics-Collector — 매일 23:30 KST · -RunNow/-Uninstall)
    run-metrics-collector.ps1 1회 실행기 (git pull --rebase → collect-metrics.py → git add metrics/ → commit → push · 하드 타임아웃)
    collect-metrics.py      공개 페이지 수집 (YouTube 2채널·Gumroad·GitHub Pages 2개·티스토리 RSS) → metrics/daily/YYYY-MM-DD.json · latest.json
    README.md               1줄 설치 · 수집 항목 · JSON 형식 · 안전 규칙
  jobs/ (저장소 루트)        자동 작업 큐(pending → running → done) — jobs/README.md 참고
```

## 공개 미러

`kddo32453245-source.github.io` 저장소의 `pc-setup/` 폴더에 이 폴더를 그대로 미러링한다.
(임대 PC 는 GitHub 로그인 전이라 비공개 저장소에 못 들어가므로, 설치 스크립트·자산은 공개 미러에서 받는다.
 비밀값은 미러에 없다 — 스트림 키는 PC 1 로컬 `stream_key.txt` 에만 저장)

- PC 1 설치 주소: `https://kddo32453245-source.github.io/pc-setup/pc1-live/`
- PC 2 설치 주소: `https://kddo32453245-source.github.io/pc-setup/pc2-dev/`
- PC 2 Lowpoly 라이브 설치 주소: `https://kddo32453245-source.github.io/pc-setup/pc2-lowpoly-live/`
- PC 2 밤사이 지표 수집기 설치 주소: `https://kddo32453245-source.github.io/pc-setup/pc2-metrics/`

## 바뀐 설정은 이렇게 반영된다

| 바꿀 것 | 어디를 고치나 | PC 에 반영되는 시점 |
| --- | --- | --- |
| PC 1 라이브 영상·음악·재연결 주기 | `pc-setup/pc1-live/playlist.txt` (+ 새 자산은 `pc1-live/assets/`) → 커밋·푸시 → 공개 미러에도 복사 | PC 1 의 3분 동기화 작업이 확인 → 자산 내려받고 방송 중이면 FFmpeg 재시작(3초 뒤 자동 재연결) |
| PC 2 렌더 작업 | `agkun-hub/jobs/pending/<id>.json` + `jobs/assets/<asset_id>/plan.json`(+자산) → 커밋·푸시 | PC 2 의 `AGKUN-Hub-Worker` 가 3분 안에 검증·실행 → 결과를 `jobs/done/` 에 푸시 |
| PC 2 Lowpoly 라이브 영상·설정 | `pc-setup/pc2-lowpoly-live/playlist.txt` (+ 새 자산은 `pc2-lowpoly-live/assets/`) → 커밋·푸시 → 공개 미러에도 복사 | PC 2 의 `Lowpoly-Live-ConfigSync` 가 3분 안에 확인 → 자산 내려받고, Lowpoly 송출 중이면 해당 FFmpeg 만 재시작(agkun-hub 렌더는 안 건드림) |
| PC 2 밤사이 지표 수집 | `pc-setup/pc2-metrics/` (코드·수집 항목은 `pc2-metrics/README.md`) → 커밋·푸시 → 공개 미러에도 복사 | PC 2 의 `AGKUN-Metrics-Collector` 가 매일 23:30 KST 에 수집 → `metrics/daily/YYYY-MM-DD.json` · `metrics/latest.json` 을 자동 커밋·푸시 |
