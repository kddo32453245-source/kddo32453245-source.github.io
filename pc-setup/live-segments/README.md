# live-segments — 라이브 새 콘텐츠 자동 추가 (조각 + 목록 방식)

> 계획: `plans/2026-12-20-rental-pc-utilization-review.md` §7 (AG-20261220-PC-02 v3)
> 상태: **초안 v2 (12/20 17:10 GPT 검수 반영) — 로컬 시험 통과, PC 배포 전.** 대표 채팅 승인("오키 진행시켜", 2026-12-20 15:16) 받음 → 또롱이 비공개 30분 테스트 후 전환.
> 공개 미러 복사 시 **`allow.txt`·음원·영상 파일은 올리지 않는다** (스크립트 3개만).

## v2 변경 (GPT 검수 보류 사유 반영)

| 지적 | 조치 |
|---|---|
| 예전 3분 sync가 ffmpeg 전부 강제 종료 → 새 송출·build도 죽음 | ① 조각 송출 bat이 시작할 때 예전 sync 예약(`AGKUN-Live-ConfigSync` / `Lowpoly-Live-ConfigSync`)을 **자동으로 끔** ② PC 1 `sync-live-config.ps1`도 수정 — 유튜브 rtmp 송출 중 조각 송출·Lowpoly가 아닌 ffmpeg만 재시작(자동 업로드 등 다른 ffmpeg 보호) |
| allow.txt 갱신 경로 없음 | `segments.cfg`의 `allow_src=`로 원본을 지정하면 build 때마다 받아서 갱신(실패 시 기존 유지). AGKUN = 공개 미러 `pc-setup/live-segments/agkun-allow.txt`(발매곡 제목, 공개 정보) 또는 PC 2 `agkun-masters\allow.txt` · Lowpoly = PC 2 `agkun-hub\pc-setup\live-segments\lowpoly-allow.txt`(또롱이 공개 직후 한 줄 추가) |
| Lowpoly watch에 쇼츠 섞임 | `min_seconds=120`(짧은 영상 제외) + 이름 제외 기본값(`_upload`·`agkun-hook`·`.part`) |
| 시간대 2구간 vs 셔플 충돌 | 2구간은 **보류**(단일 셔플 목록). 필요하면 구간별 폴더·목록 2개로 따로 설계 |
| 오디오 이음매 DTS 중복 | 60초 시험: 이음매마다 오디오 패킷 1~2개 타임스탬프 겹침 → ffmpeg가 송출 중 자동 보정(경고만), 결과 파일 디코딩 오류 0. **영상 길이를 프레임 단위로 맞추는 보정은 시험해 보니 오히려 늘어서 되돌림.** → 공개 전 **비공개 2시간 송출 1회**를 필수로 추가(30분×2회에서 상향) |

## 무엇이 바뀌나

| | 지금 | 바뀐 뒤 |
|---|---|---|
| 소스 | 통파일 1개 (17분 음원 / 26분 합본) | 곡·회차 1개 = 조각 1개 |
| 송출 | 매 프레임 실시간 재인코딩 (CPU 큼) | `-c copy` (CPU 거의 0 → 게임에 여유) |
| 새 콘텐츠 | 통파일 전체를 다시 만들어 교체 | 그 1개만 인코딩 → 다음 재연결 때 자동 포함 |
| 순서 | 항상 같은 순서 반복 | 재연결마다 섞음, 바퀴 이음매에 같은 곡 연속 방지 |

## 폴더 (PC마다 1개)

```
%USERPROFILE%\AGKUN-Live-Seg\       (PC 1, profile=agkun)
%USERPROFILE%\Lowpoly-Live-Seg\     (PC 2, profile=lowpoly)
  live_segments.py
  start-live-segments.bat
  segments.cfg          profile·bg·watch·max_seconds
  allow.txt             송출 허용 목록 (파일 이름, 확장자 제외, 한 줄에 하나)
  stream_key.txt        기존 설치 폴더에서 복사 (저장소·미러에 절대 올리지 않음)
  incoming\             새 음원·영상을 넣는 곳
  segments\  state\  logs\  concat.txt   (자동 생성)
```

## 자동 추가 규칙

- **allow.txt에 이름이 있는 파일만** 조각이 된다. 미발매 곡·미공개 회차는 폴더에 있어도 건너뜀.
  - AGKUN: 발매 완료 + Content ID 확인된 곡만 또롱이 한 줄 추가.
  - Lowpoly: 유튜브 공개 완료된 롱폼·합본만 추가.
- allow.txt에서 줄을 지우면 다음 재연결부터 **송출 제외**(조각 파일은 남김 → 다시 넣으면 바로 복귀).
- 복사 중인 파일 보호: 마지막 수정 후 2분 지난 파일만 처리.
- Lowpoly는 `watch=`에 PC 2 워커 출력 폴더(`agkun-hub\jobs\out`)를 지정하면, 워커가 렌더한 롱폼이 allow.txt에 오르는 순간 자동으로 들어간다(폴더로 복사할 필요 없음).
- 반영 시점: 조각은 재연결 직후 백그라운드에서 만들어지고, **그다음 재연결**(최대 11시간 30분 뒤)부터 송출. 급하면 송출 창을 닫았다 다시 열면 바로 반영.

## segments.cfg 예시

```
# PC 1 (AGKUN) — 음원은 incoming\ 에 수동으로 넣어야 함
profile=agkun
bg=assets\rainy-night-lofi-loop-1080p.mp4
allow_src=https://raw.githubusercontent.com/kddo32453245-source/kddo32453245-source.github.io/main/pc-setup/live-segments/agkun-allow.txt
max_seconds=41400
```
```
# PC 2 (AGKUN, 완전 자동안) — masters 브랜치에 올린 음원을 그대로 씀
profile=agkun
bg=assets\rainy-night-lofi-loop-1080p.mp4
watch=C:\Users\Win\agkun-masters\incoming
allow_src=C:\Users\Win\agkun-masters\allow.txt
max_seconds=41400
```
```
# PC 2 (Lowpoly)
profile=lowpoly
watch=C:\Users\Win\agkun-hub\jobs\out
allow_src=C:\Users\Win\agkun-hub\pc-setup\live-segments\lowpoly-allow.txt
min_seconds=120
max_seconds=41400
```

## 전환 순서 (또롱)

1. 새 폴더 만들고 스크립트 2개·cfg·allow.txt 배치, 기존 폴더의 `stream_key.txt`·배경 영상 복사.
2. AGKUN: 마스터 보유 발매곡 풀곡을 `incoming\`에 넣고 allow.txt 작성 → `python live_segments.py --base . build --profile agkun --bg assets\rainy-night-lofi-loop-1080p.mp4` 1회 (곡당 수십 초~1분대, 낮은 우선순위).
3. `status`로 조각 수·한 바퀴 길이 확인 → 23곡 이상, 한 바퀴 1시간 이상인지.
4. **테스트 스트림 키(비공개 방송)**로 30분 송출 1회 + **2시간 송출 1회** → 곡 이음매 끊김·소리 튐·VOD 생성·게임 렉·유튜브 스튜디오 경고 확인.
5. 통과하면 기존 송출 창 정지 → `start-live-segments.bat` 실행(예전 sync 예약은 bat이 자동으로 끔). 되돌릴 땐 `schtasks /Change /TN "AGKUN-Live-ConfigSync" /ENABLE` 후 기존 bat 실행.
6. 문제 생기면: 새 창 닫고 기존 `start-24h-stream.bat` / `start-lowpoly-live.bat` 다시 실행(그대로 남아 있음).

## 로컬 시험 결과 (2026-12-20, Linux ffmpeg 6.1)

- AGKUN 프로필: 음원 3개 중 allow.txt에 있는 2개만 조각화, 미허용 1개 건너뜀 ✅
- concat + `-c copy` 20초 송출(flv 파일): 영상 DTS 연속, 이음매 끊김 없음 ✅ / 오디오는 조각 경계마다 패킷 1개 DTS 중복(AAC 프레임 경계) — 재생엔 영향 없을 것으로 보이나 **YouTube 30분 테스트에서 경고 여부 확인 필요**
- Lowpoly 프로필: 1080p 입력 → 1280×720 30fps 조각, `watch` 폴더 감지, 미허용 파일 건너뜀 ✅
- allow.txt에서 뺀 곡 → `송출 제외` 처리, 조각 파일 유지 ✅
- Windows 실제 환경(배치 파일·`/low` 우선순위·경로 한글)은 **미시험** → 4단계에서 확인.
