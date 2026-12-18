# PC 2 밤사이 지표 자동 수집기 (`pc-setup/pc2-metrics/`)

2번 PC가 **매일 밤 23:30(KST)에 1회** 공개 페이지만 가볍게 읽어(로그인·쿠키·비밀값 없음)
채널·수익 지표를 `agkun-hub`의 `metrics/` 폴더에 커밋·푸시합니다.
아침 브리핑이 로그인 브라우저를 열지 않고도 밤사이 구독자·업로드·상품·헬스 상태를 볼 수 있게 하는 용도입니다.

## 1줄 설치 (2번 PC 리모트 화면 PowerShell에 붙여넣기)

```powershell
irm https://raw.githubusercontent.com/kddo32453245-source/kddo32453245-source.github.io/main/pc-setup/pc2-metrics/setup-metrics-task.ps1 -UseBasicParsing | iex
```

등록되는 예약 작업: **`AGKUN-Metrics-Collector`** — 매일 `23:30` (PC 현지 시각 = KST 확인), `AGKUN-Hub-Worker`·`Lowpoly-Live-ConfigSync`와 이름·경로가 모두 다릅니다.

- 지금 바로 1회 돌려 결과까지 보기: `irm .../setup-metrics-task.ps1 -UseBasicParsing | iex` 대신 먼저 파일을 받아 `-RunNow`:
  ```powershell
  $s = irm https://raw.githubusercontent.com/kddo32453245-source/kddo32453245-source.github.io/main/pc-setup/pc2-metrics/setup-metrics-task.ps1 -UseBasicParsing
  & ([scriptblock]::Create($s)) -RunNow
  ```
- 제거: 위 스크립트를 `-Uninstall` 로 실행 (또는 `Unregister-ScheduledTask -TaskName 'AGKUN-Metrics-Collector' -Confirm:$false`)

## 수집 항목 (전부 비로그인 공개 주소)

| 소스 | 주소 | 저장하는 값 |
| --- | --- | --- |
| YouTube `@Agkun_Kim` | `https://www.youtube.com/@Agkun_Kim` + 채널 RSS | 구독자 수 · 전체 영상 수 · 최근 업로드 15편 ID · 최신 업로드 ID·제목·시각 · 최근 3편 |
| YouTube `@LowpolyTownStories` | `https://www.youtube.com/@LowpolyTownStories` + 채널 RSS | 위와 동일 |
| Gumroad | `https://kddocean.gumroad.com` | HTTP 상태 · 공개 상품 수 · 1페이지 상품명 |
| GitHub Pages `/saju/` | `https://kddo32453245-source.github.io/saju/` | HTTP 200 헬스체크 · 응답 시간 · 크기 |
| GitHub Pages `/library/` | `https://kddo32453245-source.github.io/library/` | HTTP 200 헬스체크 · 응답 시간 · 크기 |
| 티스토리 | `https://agkun.tistory.com/rss` | 최신 글 제목·링크·날짜 · 최근 5편 |

**하지 않는 것**: 로그인·쿠키·비밀번호/토큰 사용, YouTube Studio·Gumroad 판매자·GA4 등 계정 전용 화면 접근, 실명·연락처 등 개인정보 저장.
한 소스가 실패해도 나머지는 그대로 저장되고, 실패한 소스는 `ok: false` + `error`로 표시됩니다. 6개 소스가 전부 실패하면 파일을 저장하지 않습니다.

## 저장 형식

```
agkun-hub/
  metrics/
    daily/2026-12-18.json   ← 날짜별(KST) 원본 스냅샷 (하루 1개, 덮어씀)
    latest.json             ← 오늘 스냅샷 + changes_vs_previous (전날 daily 대비 증감)
```

`latest.json` 요약 구조:

```json
{
  "schema": "agkun-metrics-v1",
  "date": "2026-12-18",
  "collected_at": "2026-12-18T23:30:05+09:00",
  "collected_at_utc": "2026-12-18T14:30:05Z",
  "collector": "pc2-metrics/collect-metrics.py",
  "duration_ms": 2825,
  "summary": { "sources_total": 6, "sources_ok": 6, "all_ok": true, "failed": [] },
  "youtube": {
    "Agkun_Kim": {
      "ok": true, "handle": "@Agkun_Kim", "channel_id": "UC…", "title": "AGKUN",
      "subscribers": 24, "video_count": 76, "recent_upload_count": 15,
      "latest_upload": { "id": "…", "title": "…", "published": "…", "url": "…" },
      "recent_uploads": [ { "id": "…", "title": "…", "published": "…", "url": "…" } ]
    },
    "LowpolyTownStories": { }
  },
  "gumroad": { "ok": true, "http_status": 200, "product_count": 15, "listed_on_page": 9, "product_names": [] },
  "github_pages": {
    "saju":    { "ok": true, "http_status": 200, "elapsed_ms": 40, "bytes": 74161 },
    "library": { "ok": true, "http_status": 200, "elapsed_ms": 31, "bytes": 14266 }
  },
  "tistory": { "ok": true, "item_count": 10, "latest_post": { "title": "…", "url": "…", "published": "…" }, "recent_posts": [] },
  "changes_vs_previous": {
    "previous_date": "2026-12-17",
    "youtube_Agkun_Kim": { "subscribers_delta": 0, "video_count_delta": 1, "new_upload_count": 1, "new_upload_ids": [] },
    "gumroad": { "product_count_delta": 0, "http_status_changed": false },
    "github_pages": { "status_changed": [] },
    "tistory": { "item_count_delta": 0, "new_post_count": 0, "new_post_titles": [] }
  }
}
```

## 수동 실행 · 확인

```powershell
# 수집만 하고 JSON 미리보기 (파일 저장 안 함)
python "$env:USERPROFILE\agkun-hub\pc-setup\pc2-metrics\collect-metrics.py" --dry-run

# 수집 → 커밋 → 푸시 1회 실행 (예약 작업이 부르는 것과 같은 실행기)
powershell -NoProfile -ExecutionPolicy Bypass -File "$env:USERPROFILE\agkun-hub\pc-setup\pc2-metrics\run-metrics-collector.ps1"

# 예약 작업 상태 · 마지막 실행 결과
Get-ScheduledTask -TaskName 'AGKUN-Metrics-Collector' | Get-ScheduledTaskInfo

# 최근 로그 20줄
Get-Content "$env:USERPROFILE\agkun-hub\pc-setup\pc2-metrics\logs\collector.log" -Tail 20 -Encoding UTF8
```

## 구성 파일

| 파일 | 역할 |
| --- | --- |
| `collect-metrics.py` | 공개 페이지 수집 → `metrics/daily/YYYY-MM-DD.json` · `metrics/latest.json` 저장. 표준 라이브러리만 사용(Python 3.10+). `--dry-run` 지원 |
| `run-metrics-collector.ps1` | 1회 실행기: `git pull --rebase` → 파이썬 수집 → `git add metrics/` → `git commit` → `git push`(최대 3회 재시도). 모든 git 호출에 숨김 실행·하드 타임아웃, `GIT_TERMINAL_PROMPT=0`·`GCM_INTERACTIVE=never`·`GIT_MERGE_AUTOEDIT=no` 설정. 로그는 `logs/collector.log`(gitignore) |
| `setup-metrics-task.ps1` | 예약 작업 `AGKUN-Metrics-Collector` 등록(매일 23:30). `-RunNow` / `-Uninstall` / `-NoTask` / `-Time` 옵션 |
| `README.md` | 이 문서 |

## 안전 규칙

- 수집 결과는 **공개 정보만** 담습니다. 비밀번호·쿠키·토큰·계정 전용 값·개인정보는 읽지도 저장하지도 않습니다.
- 커밋은 `metrics/` 폴더만 스테이징합니다(`git add -- metrics`, `git commit -- metrics`). 다른 작업 파일은 건드리지 않습니다.
- `git push`가 거절되면 `git pull --rebase --autostash` 후 다시 시도하고, 충돌이 나면 `git rebase --abort` 뒤 다음 회차로 넘깁니다(강제 푸시·`reset --hard` 없음).
- 작업 시간 제한 20분, 수집 프로세스 300초, git 호출마다 30~300초 하드 타임아웃.
- 공개 배포 미러(`kddo32453245-source.github.io/pc-setup/pc2-metrics/`)에도 같은 파일이 올라가며, 비밀값은 없습니다.
