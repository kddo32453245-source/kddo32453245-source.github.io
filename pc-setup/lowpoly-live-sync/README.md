# lowpoly-live-sync — `@LowpolyTownStories` 24H 라이브 신작 자동 합류 (PC 2 전용)

`@Agkun_Kim` 24H 라이브(`master` 음원 + `allow.txt` + `live_segments.py`)와 **같은 안전 구조**로,
`@LowpolyTownStories` 24H 라이브에 **새 `Roblox Studio 30fps` 쇼츠가 공개되면 자동으로 합류**하게 한다.

- **PC 2 전용 · 독립 폴더 `C:\agkun-live-lowpoly\`** — 기존 `@Agkun_Kim` 라이브(`AGKUN-Live-Seg` · `agkun-allow.txt`) ·
  업로더 · `agkun-hub` 파일은 **읽기만** 한다 (수정 0).
- 예약 작업 2개: `AGKUN-Lowpoly-LiveSync` (30분마다) · `AGKUN-Lowpoly-Live24H` (로그온 자동 시작 / 수동 실행)
- 송출은 **`ffmpeg -c copy`** 고정 (미리 만든 조각을 그대로 밀어 넣음 · CPU 1~2% → `blender-mv-auto` · `roblox-auto` 와 동시 실행 안전)
- **스트림 키는 이 PC 의 `C:\agkun-live-lowpoly\stream_key.txt` 에만** 둔다. Git · 공개 미러 · 로그 어디에도 남기지 않는다.
  `sync_lowpoly_live.py` 는 스트림 키를 읽지도 쓰지도 않는다(송출 bat 만 읽는다).

## 1. 설치 (PC 2 PowerShell, 한 줄)

```powershell
irm https://raw.githubusercontent.com/kddo32453245-source/kddo32453245-source.github.io/main/pc-setup/lowpoly-live-sync/setup-lowpoly-live-sync.ps1 -UseBasicParsing | iex
```

하는 일: `C:\agkun-live-lowpoly\` 생성 → 스크립트 내려받기 → `config.json`(agkun-hub 경로 자동 감지 · `max_seconds=41400`)
→ 스트림 키 한 번 물음(비워도 됨) → 예약 작업 2개 등록 → **첫 sync 즉시 실행**(공개된 신작 조각 인코딩 · 1편 30초 안팎).

## 2. 송출 시작 · PC 1 정지 순서

> ⚠️ **같은 스트림 키를 두 PC 에서 동시에 쓰면 안 된다** (한쪽이 끊기며 서로 밀어낼 수 있음).

1. **PC 1 Lowpoly 라이브 정지** (PC 1 바탕화면 `Lowpoly 라이브 정지` 또는 송출 창 닫기)
2. PC 2 에서 한 줄: `schtasks /Run /TN "AGKUN-Lowpoly-Live24H"`  (또는 바탕화면 `Lowpoly 24H LIVE start (PC2)`)
3. Lowpoly Town YouTube Studio → 라이브 → **스트림 상태(드롭 프레임 0)** 를 **1시간** 확인 (그 사이 `blender-mv-auto` · `roblox-auto` 가 돌아도 끊김 0)
4. 정지: `schtasks /End /TN "AGKUN-Lowpoly-Live24H"` 또는 `C:\agkun-live-lowpoly\stop-lowpoly-live24h.bat`

- **PC 1 을 아직 끄지 않고 먼저 1시간 점검**하려면: YouTube Studio 에서 **테스트 스트림 키**를 따로 만들어
  `C:\agkun-live-lowpoly\stream_key.txt` 에 넣고 → 2) 시작 → 1시간 드롭 프레임 0 확인 → 정지 →
  `stream_key.txt` 를 본 라이브 키로 바꾸고 → 1) PC 1 정지 → 2) 다시 시작.
- 첫 연결이 잘 되면 11시간 30분(41400초)마다 자동 재연결하며, **그때마다 새 `playlist.txt` 를 읽어** 새 조각이 합류한다.
  급하면 창을 껐다 다시 켜면(= `stop` → `schtasks /Run`) 바로 새 목록으로 시작한다.

## 3. 동작 (30분마다 `sync`)

| 단계 | 하는 일 |
| --- | --- |
| ① 스캔 | `agkun-hub\upload_done\*.result.json` · `roblox-done\rb-*.json` (읽기만) |
| ② 자동 추가 | `@LowpolyTownStories`(`channel: lowpoly`) 업로드 **성공(status ok) + 공개 완료(공개 시각 지남)** 건을 `lowpoly-allow.txt` 에 자동 추가.<br>· `auto_since`(2027-01-02 00:00 KST) 이전 옛 작품은 추가하지 않음 · 한 번 허용했던 key 는 되살리지 않음(목록에서 빼면 그대로 제외)<br>· **하드 블랙리스트 `candle` · `mirror` · `r2` · `r3` · `chicken`** → allow 에 적혀 있어도 절대 제외 |
| ③ 조각 인코딩 | 공개된 허용작의 9:16 숏츠(1080×1920) → **1920×1080 30fps H.264 High + AAC 48k stereo** 조각 1개.<br>기본 `blur` = 가운데 9:16 원본 + 좌우는 같은 화면 확대·블러 (`--layout letterbox` 가능)<br>`segments\<key>.<sha8>.mp4` · 낮은 우선순위(nice/BELOW_NORMAL) · 스레드 2 · `-g 60` CBR 3000k |
| ④ playlist 교체 | `playlist.txt`(ffconcat)를 같은 폴더 임시 파일에 쓰고 **`os.replace` 원자적 교체** → 송출 중인 ffmpeg 는 끊기지 않고 **다음 재연결(다음 바퀴)** 때 새 목록을 그대로 `-c copy` 로 흘린다.<br>같은 조각 집합이면 내용이 같아 재작성하지 않음 · 조각이 없으면 **기존 playlist 를 덮어쓰지 않음** |

- **미공개 유출 0**: 예약 시각 전(`publish_at > now`) 인 숏츠는 조각으로 만들지 않는다. 공개 시각이 지나면 다음 30분 회차에 자동 합류.
- **allow 에 없는 작품은 절대 편입 0** · **블랙리스트 토큰 하드 차단**.

## 4. 영상 원본을 찾는 순서 (`resolve_source`)

1. `C:\agkun-live-lowpoly\incoming\<key>.mp4` (또는 `<upload id>.mp4`) — 손으로 넣는 곳
2. `<agkun-hub>\lowpoly-live-media\<key>.mp4` — 저장소에 올라온 공개 숏츠 원본(메인 저장소 · 비공개)
3. `<agkun-hub>\jobs\out\<key>.mp4` — 옛 롱폼 파이프라인 산출물
4. `%USERPROFILE%\agkun-yt-inbox\inbox\<upload id>\video.mp4` — 업로더가 쓰고 아직 안 지워진 사본

> `yt-inbox` 브랜치는 업로드가 끝나면 자동 정리되므로, 새 숏츠는 공개 뒤 **`lowpoly-live-media\<key>.mp4`** 에 두거나
> PC 2 `C:\agkun-live-lowpoly\incoming\` 에 넣으면 된다.

## 5. 파일

```
C:\agkun-live-lowpoly\
  sync_lowpoly_live.py        scan → 자동 추가 → 조각 인코딩 → playlist 원자적 교체
  start-lowpoly-live24h.bat   24H 송출 (ffmpeg -re -f concat -i playlist.txt -c copy → rtmp)
  stop-lowpoly-live24h.bat    이 라이브만 정지 (경로로만 찾아 종료 · 다른 ffmpeg 안 건드림)
  lowpoly-allow.txt           송출 허용 목록 (초기 5편 + 자동 추가분)   ← 허용 목록 원본의 씨앗은 저장소 main
  stream_key.txt              Lowpoly 스트림 키 (이 PC 에만 · Git 금지)
  config.json                 {"hub": "...", "max_seconds": 41400}
  max_seconds.txt             41400
  playlist.txt                ffconcat 목록 (sync 가 원자적으로 교체)
  segments\<key>.<sha8>.mp4    1920×1080 30fps 조각
  incoming\                   원본 영상을 손으로 넣는 곳
  state\sync.json · live_sync.lock   상태 · 락(AGKUN 라이브와 별개 파일)
  logs\sync.log · live.log
```

## 6. 상태 보기 · 문제 해결

```powershell
python C:\agkun-live-lowpoly\sync_lowpoly_live.py --base C:\agkun-live-lowpoly status
```

| 증상 | 확인 |
| --- | --- |
| `[WAIT] xx — 공개 예약 …` | 아직 공개 전 → 그 시각이 지나면 다음 sync 에서 조각 생성·합류 |
| `[no_so] xx — 영상 파일 없음` | `lowpoly-live-media\<key>.mp4` 또는 `C:\agkun-live-lowpoly\incoming\` 에 원본을 둔다 |
| `[BLOCK] xx — 하드 블랙리스트` | 폐기 건 → allow 에 있어도 절대 송출 안 함 |
| sync 가 자꾸 건너뜀 | `state\live_sync.lock` (40분 지나면 자동으로 이어감) |
| 라이브가 안 붙음 | `logs\live.log` · `stream_key.txt`(Lowpoly Town 채널 키인지 · AGKUN 키 아님) · ffmpeg PATH |
| `AGKUN-Lowpoly-LiveSync` 멈춤 | `schtasks /Query /TN AGKUN-Lowpoly-LiveSync /V /FO LIST` |

## 7. 자가 점검

```powershell
python C:\agkun-live-lowpoly\test_lowpoly_live_sync.py    # 또는 저장소 pc-setup/lowpoly-live-sync/test_lowpoly_live_sync.py
```

규칙(블랙리스트 · 공개 게이트 · 자동 추가) · 인코딩 규격(1920×1080 30fps H.264 + AAC 48k stereo) ·
`playlist.txt` 원자적 교체(`os.replace`) · 실제 `-c copy` 이어 읽기 · 중복 방지 · 락 · 상태 출력을 실제 ffmpeg 로 검증한다.
