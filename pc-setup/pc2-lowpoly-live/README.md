# PC 2 — Lowpoly Town 24시간 유튜브 라이브 송출팩

> 리모트 원격 화면에서 **딱 3단계**: PowerShell 1줄 → 스트림 키 붙여넣기 → 방송 시작
> 설치 위치: `C:\Users\Win\Lowpoly-Live` (PC 1 `AGKUN-Live` · PC 2 `agkun-hub` 워커와 완전히 분리)

## 1단계 — PowerShell 한 줄 실행

리모트 화면에서 **시작 → PowerShell** 실행(가능하면 **관리자 권한**) → 아래 한 줄을 붙여넣고 Enter:

```powershell
irm https://raw.githubusercontent.com/kddo32453245-source/kddo32453245-source.github.io/main/pc-setup/pc2-lowpoly-live/setup-lowpoly-live.ps1 -UseBasicParsing | iex
```

> ※ GitHub Pages 가 `.ps1` 파일을 `application/octet-stream` 으로 내려서, 위 한 줄은 **raw.githubusercontent.com** 주소를 쓴다. (자산 내려받기는 Pages 주소 그대로 사용)

이 한 줄이 하는 일 (1~3분):
- FFmpeg 이 없으면 `winget` 으로 설치 (이미 있으면 그대로 씀 · PC 2 의 agkun-hub 작업은 건드리지 않음)
- **Lowpoly Town 26분 루프 합본**(Vol.1 + Vol.2 + Vol.3 재싱크 · 1280×720 30fps · 자체 오디오 포함 · 68.8MB)을
  `C:\Users\Win\Lowpoly-Live\assets\` 에 내려받기
- `C:\Users\Win\Lowpoly-Live\` 에 송출 스크립트 설치 · 바탕화면 바로가기 2개 생성
  (`Lowpoly 24H 라이브 시작` · `Lowpoly 라이브 정지`)
- **3분마다 라이브 설정을 확인하는 예약 작업**(`Lowpoly-Live-ConfigSync`) 등록

## 2단계 — Lowpoly Town 채널 스트림 키 붙여넣기

- 설치 중 `stream_key` 를 물으면 **Lowpoly Town 채널의 YouTube 스트림 키**를 붙여넣고 Enter.
  - **비우고 Enter 해도 된다** — 나중에 첫 방송 시작 때 다시 묻는다.
  - ⚠️ **AGKUN 채널 스트림 키를 넣으면 안 된다** (Lowpoly 영상이 AGKUN 채널에 송출된다).
- 스트림 키 위치: `studio.youtube.com` → **라이브(Go Live)** → **스트림 키** 복사 (Lowpoly Town 채널로 로그인한 상태)
  - *아직 라이브가 안 열리면*: YouTube Studio → **만들기 → 실시간 스트리밍 시작** → **'사용 설정'**
    (처음 신청하면 **24시간 승인 대기**가 걸린다)
- 키는 `C:\Users\Win\Lowpoly-Live\stream_key.txt` 에만 저장된다. (저장소·공개 미러에 절대 올리지 않는다)
- 나중에 바꾸려면 `stream_key.txt` 내용을 스트림 키 한 줄로 바꾸면 된다.

## 3단계 — 방송 시작

1. 바탕화면의 **`Lowpoly 24H 라이브 시작`** 더블클릭
2. 검은 창(제목 `LOWPOLY 24H LIVE`)에 `[LOWPOLY 24H] 방송 연결 중...` 이 뜨고, Lowpoly Town YouTube Studio 라이브 화면에 방송이 잡히면 끝.
3. 정지: 바탕화면 **`Lowpoly 라이브 정지`** 더블클릭 (또는 그 창을 닫거나 Ctrl+C)

- **11시간 30분(41,400초)마다 자동 재연결** → 유튜브 12시간 VOD 저장 한도 전에 30분 여유를 두고 새 라이브(VOD)를 시작한다.
  끊기거나 오류가 나도 10초 뒤 자동 재시도한다.
- 하루 종일 켜 두려면 한 번만 눌러 두면 된다. (PC 로그인 때 자동 시작을 원하면:
  `setup-lowpoly-live.ps1 -AutoStart` 로 다시 실행 → 시작프로그램 등록)

---

## PC 2 안전 — agkun-hub 워커와 공존

PC 2 에서는 `AGKUN-Hub-Worker`(클로드 코드·영상 렌더링)가 **ffmpeg 를 쓸 수 있다.** 그래서 이 세팅팩은 아래처럼 분리했다:

| 항목 | Lowpoly 라이브 | 절대 건드리지 않는 것 |
| --- | --- | --- |
| 설치 폴더 | `C:\Users\Win\Lowpoly-Live` | `C:\Users\Win\agkun-hub` · `C:\Users\Win\AGKUN-Live`(PC 1) |
| 예약 작업 | `Lowpoly-Live-ConfigSync` (3분) | `AGKUN-Hub-Worker`(PC 2) · `AGKUN-Live-ConfigSync`(PC 1) |
| 창 제목 | `LOWPOLY 24H LIVE` | `AGKUN 24H LIVE`(PC 1) |
| ffmpeg 정지 | CommandLine 에 `Lowpoly-Live` 또는 `lowpoly-town-24h-loop` 가 들어간 ffmpeg 만 종료 | agkun-hub 렌더 ffmpeg (일괄 `taskkill /IM ffmpeg.exe` 하지 않음) |

`stop-lowpoly-live.bat` 과 `sync-lowpoly-config.ps1` 은 **Lowpoly 송출 프로세스만** 정밀하게 찾아 종료한다.

---

## ⚠️ 공개 전 필수 확인

1. **Lowpoly Town 채널 라이브 사용 설정** — 최초 신청이면 24시간 승인 대기. 라이브 메뉴가 열리는지 먼저 확인.
2. **30분 테스트 송출 → VOD 자동 생성·공개 확인** — `playlist.txt` 의 `max_seconds` 를 `1800` 으로 잠시 바꿔 송출하거나,
   라이브를 비공개/일부공개로 먼저 시작해 라이브 VOD 가 정상 생성되는지 본 뒤 공개로 전환한다.
3. **권리 확인** — Vol.1~3 은 Roblox 게임 화면·자체 제작 내레이션 영상이다. 배경음악/소재 중 제3자 권리가 섞여 있지 않은지,
   기존 업로드 롱폼 3편이 문제없이 공개돼 있는지 확인한다. 저작권 경고·라이브 제한이 뜨면 **우회하지 말고 중단**한다.
4. **11시간 30분 단위 재시작** — `max_seconds=41400`(기본). 재시작 뒤 VOD 종료 상태를 확인한다.

---

## 설정 바꾸기 (또롱이 agkun-hub 에 올리면 자동 반영)

- `agkun-hub/pc-setup/pc2-lowpoly-live/playlist.txt` 를 고쳐 커밋·푸시하고 공개 미러(`kddo32453245-source.github.io/pc-setup/pc2-lowpoly-live/`)에도 같은 파일을 올린다.
- PC 2 의 예약 작업 `Lowpoly-Live-ConfigSync` 가 **3분마다** `playlist.txt` 를 확인 →
  바뀌었으면 `playlist.txt` 갱신 + (필요 시) 새 영상 내려받기 → Lowpoly 송출 중이면 해당 FFmpeg 만 재시작
  (`start-lowpoly-live.bat` 이 3초 뒤 새 설정으로 자동 재연결).
- `playlist.txt` 키: `video` · `max_seconds`(기본 41400 = 11시간 30분) · `fps` · `video_bitrate` · `maxrate` · `bufsize` · `audio_bitrate` · (`title`)

## 파일 설명

| 파일 | 하는 일 |
| --- | --- |
| `setup-lowpoly-live.ps1` | 원클릭 세팅 (위 1단계) |
| `start-lowpoly-live.bat` | FFmpeg 로 유튜브 RTMP 송출 · 11시간 30분(41,400초)마다 자동 재연결 · 끊김 시 10초 재시도 |
| `stop-lowpoly-live.bat` | Lowpoly 송출 창·ffmpeg 만 종료 (agkun-hub 렌더 ffmpeg 보호) |
| `sync-lowpoly-config.ps1` | 3분마다 `playlist.txt` 변경 확인·적용 (`-Once` 1회 / `-Loop` 반복) |
| `playlist.txt` | 라이브 설정 |
| `assets/lowpoly-town-24h-loop-720p30.mp4` | Lowpoly Town 롱폼 Vol.1 + Vol.2 + Vol.3(재싱크) 루프 합본 — 1280×720 · 30fps · H.264 High yuv420p · 26:27(1587.4s, 47,615프레임) · AAC 64k 48k stereo · 68,807,577 B(약 68.8MB) · 볼륨 -16 LUFS 기준 정렬 |
| `qc/sheet-loop-720p30.jpg` | 루프 합본 검수 시트 (9컷) |

### 루프 합본 구성

| 구간 | 원본 | 길이 |
| --- | --- | --- |
| 0:00 ~ 8:36 | Lowpoly Town Vol.1 (`roblox-pilot/out/longform_vol1.mp4`, 1080p30) | 515.9s |
| 8:36 ~ 17:46 | Lowpoly Town Vol.2 (`lowpoly-vol2-1216/out/lowpoly_town_vol2.mp4`, 1080p30) | 549.9s |
| 17:46 ~ 26:27 | Lowpoly Town Vol.3 재싱크 (`muse-batch-1216/vol3_longform_3d_resync_upload.mp4`, 720p24) | 521.5s |

- 세 편을 720p30 으로 통일 재인코딩(CRF 31, Vol.3 은 CRF 34) 후 이어 붙임 · 끝나면 0:00 으로 무한 반복
- 영상 안에 자체 오디오가 들어 있어 입력 1개(`video`)만 씀

## 송출 스펙 (YouTube 권장 기준 · 720p)

- 영상 1280×720 · 30fps · H.264 High yuv420p · 2,000 kbps (max 2,500k · 버퍼 5,000k) · 키프레임 2초(GOP 60)
- 오디오 AAC 128k · 48 kHz stereo
- 서버 `rtmp://a.rtmp.youtube.com/live2/<스트림 키>` (FFmpeg `-f flv`)
- 1회 연결 최대 41,400초(11시간 30분) → 자동 재연결

## 문제 해결

| 증상 | 해결 |
| --- | --- |
| `[오류] ffmpeg 를 찾을 수 없습니다` | 새 PowerShell 창을 열고 시작하거나 `setup-lowpoly-live.ps1` 을 다시 실행 (`ffmpeg_path.txt` 생성) |
| `[오류] 루프 영상이 없습니다` | `setup-lowpoly-live.ps1` 다시 실행 (자산 내려받기) |
| Lowpoly Town Studio 에 라이브가 안 보임 | Lowpoly Town 채널 스트림 키인지 확인 · 채널 라이브 사용 설정(최초 24시간 대기) 확인 |
| PC 가 절전으로 꺼짐 | 관리자 PowerShell: `powercfg /change standby-timeout-ac 0` · `powercfg /change hibernate-timeout-ac 0` |
| 로그 확인 | `C:\Users\Win\Lowpoly-Live\logs\live.log` · `sync.log` |
| 예약 작업 확인 | `Get-ScheduledTask -TaskName 'Lowpoly-Live-ConfigSync'` |
| 설정 강제 반영 | `powershell -NoProfile -ExecutionPolicy Bypass -File "C:\Users\Win\Lowpoly-Live\sync-lowpoly-config.ps1" -Once` |
