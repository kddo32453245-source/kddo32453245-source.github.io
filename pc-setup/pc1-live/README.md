# PC 1 — AGKUN 24시간 유튜브 라이브 송출팩

> 리모트 원격 화면에서 **딱 3단계**: PowerShell 1줄 → 스트림 키 붙여넣기 → 방송 시작

## 1단계 — PowerShell 한 줄 실행

리모트 화면에서 **시작 → PowerShell** 실행(가능하면 **관리자 권한**) → 아래 한 줄을 붙여넣고 Enter:

```powershell
irm https://raw.githubusercontent.com/kddo32453245-source/kddo32453245-source.github.io/main/pc-setup/pc1-live/setup-live.ps1 -UseBasicParsing | iex
```

> ※ GitHub Pages 가 `.ps1` 파일을 `application/octet-stream` 으로 내려서, 위 한 줄은 **raw.githubusercontent.com** 주소를 쓴다. (자산 내려받기는 Pages 주소 그대로 사용)

이 한 줄이 하는 일 (3~6분):
- `winget` 으로 **OBS Studio · FFmpeg · Python 3.12** 설치
- **16:9 1080p 비 오는 밤 창가·도시 불빛 로파이 루프 영상**(24.0초 무봉제 루프 · 무음 · 텍스트/실명/워터마크 0건)과
  **AGKUN 정식 발매 전곡 순환(Content ID 30분 테스트용)**(37곡 × 30초 · 17:16 · -14.0 LUFS · AAC 160k)을
  `%USERPROFILE%\AGKUN-Live\assets\` 에 내려받기
- `%USERPROFILE%\AGKUN-Live\` 에 송출 스크립트 설치 · 바탕화면 바로가기 3개 생성
- **3분마다 라이브 설정을 확인하는 예약 작업**(`AGKUN-Live-ConfigSync`) 등록

## 2단계 — 유튜브 스트림 키 붙여넣기

- 설치 중 `stream_key` 를 물으면 **YouTube 스트림 키**를 붙여넣고 Enter.
- 스트림 키 위치: `studio.youtube.com` → **라이브(Go Live)** → **스트림 키** 복사.
  - *아직 라이브가 안 열리면*: YouTube Studio → **만들기 → 실시간 스트리밍 시작** → **'사용 설정'**
    (처음 신청하면 **24시간 승인 대기**가 걸린다)
- 나중에 바꾸려면: `%USERPROFILE%\AGKUN-Live\stream_key.txt` 파일 내용을 스트림 키 한 줄로 바꾸면 된다.
  (건너뛰었으면 첫 방송 시작 때 물어본다 — 키는 저장소·공개 미러에 절대 올리지 않는다)

## 3단계 — 방송 시작

1. 바탕화면의 **`AGKUN 24H 라이브 시작`** 더블클릭
2. 검은 창에 `[AGKUN 24H] 방송 연결 중...` 이 뜨고, YouTube Studio 라이브 화면에 방송이 잡히면 끝.
3. 정지: 바탕화면 **`AGKUN 라이브 중지`** 더블클릭 (또는 그 창을 닫거나 Ctrl+C)

- **11시간 30분(41,400초)마다 자동 재연결** → 유튜브 12시간 VOD 저장 한도 전에 30분 여유를 두고 새 라이브(VOD)를 시작한다.
  끊기거나 오류가 나도 10초 뒤 자동 재시도한다.
- 하루 종일 켜 두려면 한 번만 눌러 두면 된다. (PC 로그인 때 자동 시작을 원하면:
  `setup-live.ps1 -AutoStart` 로 다시 실행 → 시작프로그램 등록)

---

## ⚠️ 공개 전 필수 확인 (2026-12-18 GPT 전략 부장 검수 반영)

이 세팅팩의 기본 자산은 **연결·화질 검증용**이다. **공개 24시간 송출 전에 아래를 반드시 지킨다.**

1. **지금 오디오는 Content ID 30분 테스트 전용** — `assets/agkun-all-tracks-loop.m4a`(17:16)는 정식 발매 37곡을 곡당 30초씩 이어 붙인 **전곡 순환 하이라이트**다.
   30분 테스트 안에 전곡이 한 바퀴 이상(17:16) 돌아 Content ID 클레임 여부를 한 번에 확인하는 용도다 — 곡 순서·시각은 [TRACKLIST.md](./TRACKLIST.md).
   같은 파일이 하루 종일 반복되면 유튜브 반복 콘텐츠 정책에 불리하다.
   → 공개 24시간 송출 전 `audio=` 를 **풀곡 23곡 이상 순환 편성**(08:00~19:50 작업용 로파이 / 20:00~07:50 밤 발라드 2구간, 셔플)으로 교체한다.
   (지금은 **30분 테스트 송출 · 비공개 검증** 용도로만 쓴다)
2. **Content ID 사전 확인** — DistroKid Allowlist 는 영상 단위이고, 콩지뮤직 화이트리스트 정책은 별도 확인이 필요하다.
   유통사에 등록·허용 상태를 확인한 발매곡만 송출한다. 저작권 경고·라이브 제한이 뜨면 **우회하지 말고 중단**한다.
3. **30분 테스트 송출 → VOD 자동 생성·공개 확인** — 라이브 시청시간도 공개 VOD 로 전환돼야 인정된다.
   `max_seconds=1800` 으로 30분 테스트 → 라이브 VOD 가 생성·공개되는지 확인한 뒤 확대한다.
4. **11시간 30분 단위 재시작** — `max_seconds=41400`(기본). 재시작 뒤 VOD 종료 상태를 확인한다.
5. 라이브 사용 설정은 최초 신청 시 **24시간 승인 대기**가 있다(`YouTube Studio > 라이브`).

---

## OBS Studio 로 하고 싶다면 (선택)

`setup-live.ps1` 이 OBS Studio 도 함께 설치한다. 수동 구성은 3분이면 된다:

1. OBS Studio 실행 → **장면**에 **미디어 소스** 2개 추가
   - `%USERPROFILE%\AGKUN-Live\assets\rainy-night-lofi-loop-1080p.mp4` → **루프** 체크 · **음소거**
   - `%USERPROFILE%\AGKUN-Live\assets\agkun-all-tracks-loop.m4a` → **루프** 체크 (소리 담당)
2. **설정 → 방송** → 서비스: **사용자 지정(Custom)** → 서버 `rtmp://a.rtmp.youtube.com/live2` · 스트림 키: `stream_key.txt` 내용
3. **방송 시작** (12시간 한도는 OBS에서 자동 재연결되지 않으니, 장시간은 위 FFmpeg 방식 권장)

## 설정 바꾸기 (또롱이 agkun-hub 에 올리면 자동 반영)

- `agkun-hub/pc-setup/pc1-live/playlist.txt` 를 고쳐 커밋·푸시하고 공개 미러(`kddo32453245-source.github.io/pc-setup/pc1-live/`)에도 같은 파일을 올린다.
- PC 1 의 예약 작업 `AGKUN-Live-ConfigSync` 가 **3분마다** `playlist.txt` 를 확인 →
  바뀌었으면 `playlist.txt` 갱신 + (필요 시) 새 영상/음악 내려받기 → 방송 중이면 FFmpeg 만 재시작
  (`start-24h-stream.bat` 이 3초 뒤 새 설정으로 자동 재연결).
- `playlist.txt` 키: `video` · `audio` · `max_seconds`(기본 41400 = 11시간 30분) · `fps` · `video_bitrate` · `audio_bitrate` · (`title`)
- `video`·`audio` 등 재시작 키의 **값**이 바뀌면 3분 동기화가 새 자산을 내려받고 방송 중 FFmpeg 를 재시작한다(재연결 3초). 주석·`title` 만 바뀌면 재시작하지 않으므로, 배경 교체는 **새 파일명 + `video=` 변경**으로 올린다

## 파일 설명

| 파일 | 하는 일 |
| --- | --- |
| `setup-live.ps1` | 원클릭 세팅 (위 1단계) |
| `start-24h-stream.bat` | FFmpeg 로 유튜브 RTMP 송출 · 11시간 30분(41,400초)마다 자동 재연결 · 끊김 시 10초 재시도 |
| `stop-live.bat` | 송출 창·ffmpeg 종료 |
| `sync-live-config.ps1` | 3분마다 `playlist.txt` 변경 확인·적용 (`-Once` 1회 / `-Loop` 반복) |
| `playlist.txt` | 라이브 설정 |
| `assets/rainy-night-lofi-loop-1080p.mp4` | 16:9 1920×1080 · 30fps · H.264 High yuv420p · 24.0초(720프레임) · 무음 · 11.2MB — **비 오는 밤 서울 고층 창가·도시 불빛 보케 로파이 루프**(2026-12-19 교체). 빗방울 흐름·보케 일렁임·커튼 미세 흔들림 i2v 10초 클립을 2초 크로스페이드로 8초 무봉제 루프로 만들고, 카메라 미세 드리프트 3구간(정지→좌우→상하)으로 이어 24.0초 완전 루프 |
| `assets/agkun-all-tracks-loop.m4a` | **AGKUN 정식 발매 전곡 순환 — Content ID 테스트용** (발매 37곡 × 30초, 17:16, 2초 크로스페이드(끝→처음 포함), -14.0 LUFS, AAC 160k 48k stereo, 21.4MB) · [TRACKLIST.md](./TRACKLIST.md) |
| `qc/sheet-loop-16x9.jpg` | 루프 영상 12컷 검수 시트 |
| `TRACKLIST.md` | 전곡 순환 수록 37곡 · 시작 시각 · 원본(마스터 구간/공식 30초 프리뷰) |

## 송출 스펙 (YouTube 권장 기준)

- 영상 1920×1080 · 30fps · H.264 High yuv420p · 4,500 kbps (max 6,000k) · 키프레임 2초(GOP 60)
- 오디오 AAC 160k · 48 kHz stereo
- 서버 `rtmp://a.rtmp.youtube.com/live2/<스트림 키>` (FFmpeg `-f flv`)
- 1회 연결 최대 41,400초(11시간 30분) → 자동 재연결

## 문제 해결

| 증상 | 해결 |
| --- | --- |
| `[오류] ffmpeg 를 찾을 수 없습니다` | 새 PowerShell 창을 열고 시작하거나 `setup-live.ps1` 을 다시 실행 (`ffmpeg_path.txt` 생성) |
| `[오류] 루프 영상이 없습니다` | `setup-live.ps1` 다시 실행 (자산 내려받기) |
| YouTube Studio 에 라이브가 안 보임 | 스트림 키 확인 · 채널 라이브 사용 설정(최초 24시간 대기) 확인 |
| PC 가 절전으로 꺼짐 | 관리자 PowerShell: `powercfg /change standby-timeout-ac 0` · `powercfg /change hibernate-timeout-ac 0` |
| 로그 확인 | `%USERPROFILE%\AGKUN-Live\logs\live.log` · `sync.log` |
| 예약 작업 확인 | `Get-ScheduledTask -TaskName 'AGKUN-Live-ConfigSync'` |
| 설정 강제 반영 | `powershell -NoProfile -ExecutionPolicy Bypass -File "$env:USERPROFILE\AGKUN-Live\sync-live-config.ps1" -Once` |

---

## 확장: 치지직·트위치 동시 송출 (선택)

유튜브 송출은 그대로 두고, 원할 때만 유튜브 + 치지직 + 트위치에 함께 보냅니다.
→ [README-simulcast.md](./README-simulcast.md) · 기존 파일 수정 기록: [patch-existing-files.md](./patch-existing-files.md)

```powershell
irm https://raw.githubusercontent.com/kddo32453245-source/kddo32453245-source.github.io/main/pc-setup/pc1-live/setup-simulcast.ps1 -UseBasicParsing | iex
```
