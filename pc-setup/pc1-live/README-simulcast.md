# AGKUN 24시간 라이브 — 동시 송출 확장팩 (PC 1)

YouTube 송출은 그대로 두고, **원할 때만** YouTube + 치지직 + 트위치에 같은 영상·소리를 보내는 확장팩입니다.
영상은 **한 번만 인코딩**하고 FFmpeg `tee` muxer로 각 플랫폼에 복사해 보내므로, PC 1의 CPU 사용량은 YouTube 단독 송출과 비슷합니다. 대신 **업로드 대역폭은 플랫폼 수만큼 늘어납니다**(아래 참고).

| 파일 | 역할 |
|---|---|
| `start-24h-stream-simulcast.bat` | 동시 송출 실행 (11시간 30분마다 자동 재연결, 매 재연결 때 `playlist.txt` 다시 읽기) |
| `setup-simulcast.ps1` | 파일 받기 · 치지직/트위치 키 저장 · 바탕화면 바로가기 `AGKUN 동시송출 시작` |
| `stream_key.txt` | YouTube 키 (**필수**, 기존 파일 그대로 사용) |
| `stream_key_chzzk.txt` | 치지직 키 (없거나 비어 있으면 치지직은 빠짐) |
| `stream_key_twitch.txt` | 트위치 키 (없거나 비어 있으면 트위치는 빠짐) |
| `logs\simulcast.log` | 동시 송출 로그 |

> 🔒 **키 파일은 PC 1에만 둡니다.** 저장소·문서·채팅·스크린샷에 키를 올리지 마세요. `logs\simulcast.log`에는 오류가 날 때 FFmpeg가 송출 주소(키 포함)를 적을 수 있으니, 로그를 공유할 때는 키 부분을 지우고 공유하세요.
> 공개 표기는 **AGKUN**만 씁니다.

---

## 1. 설치 (PC 1, 1회)

`setup-live.ps1`이 이미 실행된 PC에서, PowerShell에 한 줄:

```powershell
irm https://raw.githubusercontent.com/kddo32453245-source/kddo32453245-source.github.io/main/pc-setup/pc1-live/setup-simulcast.ps1 -UseBasicParsing | iex
```

- 치지직·트위치 키를 물으면 붙여넣고 Enter (입력은 화면에 안 보입니다). **Enter만 누르면 그 플랫폼은 건너뜁니다.**
- 키를 다시 넣으려면: `... | iex` 대신 파일을 받아서 `-ResetKeys` 옵션으로 실행하거나, `%USERPROFILE%\AGKUN-Live\stream_key_chzzk.txt` 를 메모장으로 고칩니다.

### 키 발급 경로

| 플랫폼 | 경로 | 키 형식 |
|---|---|---|
| YouTube | YouTube Studio → 라이브 스트리밍 → 스트림 키 | 기존 `stream_key.txt` 그대로 |
| 치지직 | 치지직 스튜디오 → 방송 설정(방송 관리) → 스트림 키 복사 | 메뉴 이름·키 형식 **확인 필요** (스튜디오 화면 기준으로 따르세요) |
| 트위치 | 크리에이터 대시보드 → 설정 → 스트림 → 기본 스트림 키 | 보통 `live_`로 시작 (**확인 필요**) |

---

## 2. 실행 · 정지 · 켜고 끄기

| 하고 싶은 것 | 방법 |
|---|---|
| **동시 송출 켜기** | ① 유튜브 단독 송출 중이면 `AGKUN 라이브 중지` → ② 바탕화면 `AGKUN 동시송출 시작` |
| **동시 송출 끄기 (유튜브 단독으로 복귀)** | 동시 송출 창 닫기(또는 `AGKUN 라이브 중지`) → `AGKUN 24H 라이브 시작` |
| **특정 플랫폼만 잠시 빼기** | `playlist.txt`에 `simulcast_targets=youtube,chzzk` 처럼 적기 → 다음 재연결부터 반영 |
| **플랫폼을 완전히 빼기** | 해당 키 파일(`stream_key_twitch.txt` 등) 삭제 또는 내용 비우기 |

- 동시 송출 bat은 시작할 때 **이미 FFmpeg가 돌고 있으면 멈추고 안내**합니다. 같은 YouTube 키로 두 번 송출되는 것을 막기 위해서입니다.
- `AGKUN 라이브 중지`(`stop-live.bat`)가 동시 송출 창까지 멈추는지는 리허설에서 한 번 확인하세요. 창 제목은 `AGKUN 24H LIVE (SIMULCAST)`입니다. 멈추지 않으면 동시 송출 창을 직접 닫으면 됩니다.
- `-AutoStart`(로그인 때 자동 시작)는 유튜브 단독 bat을 띄웁니다. 동시 송출을 상시로 쓰려면 시작프로그램의 바로가기 대상을 `start-24h-stream-simulcast.bat`으로 바꿔야 합니다(두 개를 동시에 등록하지 마세요).

### playlist.txt에 추가로 쓸 수 있는 값 (모두 선택)

```ini
# 동시 송출 대상 (키 파일이 있는 플랫폼 중에서 고름). youtube는 항상 포함
simulcast_targets=youtube,chzzk,twitch

# 치지직·트위치가 끊겼을 때 10초 간격으로 최대 30회 자동 재접속 (0이면 끔)
simulcast_recovery=1

# 송출 주소를 바꿔야 할 때만 (키는 절대 여기에 쓰지 않음)
# chzzk_url=rtmp://rtmp-ingest.chzzk.naver.com/live
# twitch_url=rtmp://ingest.global-contribute.live-video.net/app
```

`playlist.txt`는 저장소에 공개되므로 **키는 절대 넣지 않습니다.** 주소만 넣습니다.

---

## 3. 끊김 처리 방식

| 상황 | 동작 |
|---|---|
| 치지직 또는 트위치 연결 실패/끊김 | YouTube와 다른 플랫폼은 계속 송출. 끊긴 곳은 10초마다 재접속을 시도하고(최대 30회, 약 5분), 그래도 안 되면 다음 재연결(최대 11시간 30분 뒤 또는 YouTube 재연결 때)까지 빠짐 |
| YouTube 연결 실패/끊김 | 같은 방식으로 약 5분 재접속을 시도하고, 그래도 안 되면 FFmpeg를 끝내고 10초 뒤 **전체 재연결** |
| 41,400초 경과 | 3초 뒤 전체 재연결 (YouTube 새 VOD 시작) — 기존 bat과 같음 |
| `playlist.txt` 변경 (3분 동기화) | 동기화가 FFmpeg를 재시작 → bat이 **새 설정을 다시 읽고** 재연결 |

> 재접속(fifo) 기능은 FFmpeg 버전에 따라 동작이 다를 수 있습니다. 리허설에서 플랫폼 하나를 일부러 끊어 보고(해당 스튜디오에서 키 재발급 등) 로그를 확인하세요. 문제가 있으면 `simulcast_recovery=0`으로 끄면 단순 `onfail=ignore` 방식(끊긴 곳은 다음 재연결까지 빠짐)으로 동작합니다.

---

## 4. 플랫폼별 송출 주소 · 한도 (2026-12-18 확인 기준)

| 플랫폼 | RTMP 주소 (키 제외) | 1080p30 권장/한도 | 현재 설정(4500k + 160k) | 상태 |
|---|---|---|---|---|
| YouTube | `rtmp://a.rtmp.youtube.com/live2` | 1080p30 권장 범위(YouTube 공식 표 기준 최소 3 Mbps부터) 안 | ✅ 범위 안 | 공식 문서 확인 |
| 트위치 | `rtmp://ingest.global-contribute.live-video.net/app` (Twitch 공식 ingest 목록의 Default) | 1080p30 권장 4500k, 영상 최대 6000k 수준, 키프레임 2초, CBR | ✅ 권장값과 같음 | 주소: 공식 ingest 목록 확인 / 한도: **확인 필요**(2차 자료 기준) |
| 치지직 | `rtmp://rtmp-ingest.chzzk.naver.com/live` | 최대 비트레이트·해상도 공식 수치 **확인 필요** (국내 플랫폼 일반 상한 8000k 수준으로 알려짐) | 대체로 여유 예상 — **확인 필요** | 주소: 2차 자료 기준 **확인 필요** → 치지직 스튜디오에 표시된 '스트림 URL'과 다르면 `chzzk_url`로 교체 |

공통 인코딩: H.264 High · yuv420p · 30fps · 키프레임 2초(GOP 60) · AAC 160k 48kHz 스테레오.
동시 송출 bat은 트위치 기준에 맞추려고 **`-maxrate`를 영상 비트레이트와 같게(4500k), 버퍼를 2배(9000k)**로 둡니다. 기존 YouTube 단독 bat(최대 6000k)보다 순간 비트레이트가 덜 튑니다.

### 업로드 대역폭

| 대상 | 필요한 업로드 (대략) |
|---|---|
| YouTube만 | 약 5 Mbps |
| YouTube + 치지직 | 약 10 Mbps |
| YouTube + 치지직 + 트위치 | 약 15 Mbps |

여유를 두려면 실제 업로드 속도가 위 값의 1.5배 이상인지 PC 1에서 속도 측정으로 확인하세요.

### ⚠️ 공개 전에 직접 확인할 것 (확인 필요)

1. **트위치 + 한국**: 트위치는 2024-02-27부로 한국 사업을 종료했고, 한국을 거주 국가로 둔 스트리머는 수익화가 막혔습니다. **한국 계정으로 송출 자체가 가능한지, PC 1(임대 PC)의 위치에서 송출이 되는지 확인 필요.** 그래서 리허설은 트위치를 마지막에 붙입니다.
2. **24시간 사전 녹화 루프 송출 정책**: 각 플랫폼이 사전 녹화·반복 콘텐츠의 상시 라이브를 허용하는지, 표기(예: 재방송/녹화 표시)가 필요한지 **확인 필요**.
3. **동시 송출 허용 여부**: 각 플랫폼 파트너/제휴 약관의 동시 송출 조항 **확인 필요**.
4. **음원 권리**: 기존 README의 '공개 전 필수 확인'(23곡 이상 순환, Content ID·유통사 Allowlist)은 치지직·트위치에도 똑같이 적용됩니다. 트위치는 음악 저작권 신고(DMCA) 처리가 엄격한 편이므로 유통사 쪽 설정을 먼저 확인하세요.

---

## 5. 리허설 순서 (권장)

1. **YouTube + 치지직 2곳**
   - `stream_key_twitch.txt`는 만들지 않거나, `playlist.txt`에 `simulcast_targets=youtube,chzzk`
   - YouTube는 비공개/일부공개 방송, 치지직은 테스트용 방송 설정으로 시작
   - 확인: 두 스튜디오 모두 라이브 표시 · 소리 · 30분 이상 끊김 없음 · 작업 관리자 CPU가 단독 송출과 비슷한지
2. **치지직만 끊어 보기**: 치지직 스튜디오에서 방송 종료 또는 키 재발급 → YouTube가 계속되는지, `logs\simulcast.log`에 재접속 시도가 찍히는지
3. **트위치 추가**: 위가 정상이면 트위치 키 저장(또는 `simulcast_targets`에 `twitch` 추가) → 다음 재연결 때 3곳 송출
   - 트위치는 Twitch Inspector로 연결 상태를 확인할 수 있습니다(**확인 필요**: 현재 메뉴 위치)
4. 이상 없으면 공개 전환은 위 '공개 전에 직접 확인할 것'을 마친 뒤에 합니다.

---

## 6. 흔한 문제

| 증상 | 확인할 것 |
|---|---|
| 창이 바로 "이미 FFmpeg 송출이 돌고 있습니다"로 멈춤 | 유튜브 단독 송출 창이 떠 있음 → `AGKUN 라이브 중지` 후 다시 실행 |
| YouTube만 뜨고 치지직이 안 뜸 | 키 파일 이름(`stream_key_chzzk.txt`) · 키 내용 · `simulcast_targets` · 치지직 스튜디오의 스트림 URL과 `chzzk_url` 비교 |
| 로그에 `Connection refused` / `Input/output error` 반복 | 해당 플랫폼 주소·키 오류이거나 방화벽. 키를 다시 복사해 저장 |
| 화면이 깨지거나 끊김 (모든 플랫폼) | 업로드 대역폭 부족 → `video_bitrate=3500k` 등으로 낮추거나 플랫폼 수 줄이기 |
| 한글이 깨지거나 bat이 이상하게 동작 | bat 파일이 **UTF-8(BOM 없음) + CRLF**로 저장됐는지 확인. 메모장에서 다른 형식으로 저장하면 깨질 수 있음 |
| 트위치만 계속 실패 | 위 '트위치 + 한국' 항목 확인. 서버를 바꾸려면 Twitch 공식 ingest 목록의 다른 주소를 `twitch_url`에 |
| 키를 바꿨는데 반영이 안 됨 | 키 파일은 **재연결 때마다** 다시 읽습니다. 바로 반영하려면 창을 닫고 다시 시작 |

---

## 7. 되돌리기 (확장팩 제거)

1. 동시 송출 창 닫기
2. 바탕화면 `AGKUN 동시송출 시작` 바로가기 삭제
3. `%USERPROFILE%\AGKUN-Live`에서 `start-24h-stream-simulcast.bat`, `README-simulcast.md`, `stream_key_chzzk.txt`, `stream_key_twitch.txt`, `logs\simulcast.log` 삭제
4. `AGKUN 24H 라이브 시작`으로 YouTube 단독 송출 재개

기존 YouTube 송출 파일·예약 작업은 확장팩이 건드리지 않으므로 그대로 동작합니다.
