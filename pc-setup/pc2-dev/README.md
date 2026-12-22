# PC 2 — 클로드 코드 + 영상 렌더링 전용 서버팩

> 리모트 원격 화면에서 **PowerShell 1줄** → (1회) GitHub 로그인 → 끝. 이후엔 `jobs/pending/` 에 지시서만 올리면 자동 처리.

## 1단계 — PowerShell 한 줄 실행

리모트 화면에서 **시작 → PowerShell** 실행(가능하면 **관리자 권한**) → 아래 한 줄을 붙여넣고 Enter:

```powershell
irm https://raw.githubusercontent.com/kddo32453245-source/kddo32453245-source.github.io/main/pc-setup/pc2-dev/setup-dev.ps1 -UseBasicParsing | iex
```

> ※ GitHub Pages 가 `.ps1` 파일을 `application/octet-stream` 으로 내려서, 위 한 줄은 **raw.githubusercontent.com** 주소를 쓴다. (자산 내려받기는 Pages 주소 그대로 사용)

이 한 줄이 하는 일 (5~10분):
- `winget` 으로 **Git · Node.js LTS · Python 3.12 · FFmpeg · GitHub CLI(gh)** 설치
- `npm install -g @anthropic-ai/claude-code`  →  **클로드 코드 CLI**
- (처음 1회) `gh auth login --web` — 브라우저에서 GitHub 로그인(8자리 코드 붙여넣기)
- 비공개 저장소 **`agkun-hub`** 를 `%USERPROFILE%\agkun-hub` 에 복제 (이미 있으면 `git pull`)
- `pip install pillow numpy` (렌더러 필수 패키지) · 폰트 내장(`pc-setup/pc2-dev/fonts/`)
- **자동 작업 워커**를 작업 스케줄러에 등록 → **3분마다** `agkun-hub` 를 pull 해서 `jobs/pending/` 을 처리

## 2단계 — 클로드 코드 로그인 (처음 1회)

새 PowerShell 창에서:

```powershell
cd $HOME\agkun-hub
claude
```

- 처음 실행하면 로그인 화면이 뜬다 → **Claude Pro 구독 계정**(앱에서 쓰는 그 계정)으로 로그인 (브라우저 1회).
- 로그인 후 `/status` 로 계정 확인.

## 3단계 — 플러그인 등록 2줄 (codex-plugin-cc)

`claude` 안에서 아래 두 줄을 차례로 입력:

```
/plugin marketplace add openai/codex-plugin-cc
/plugin install codex@openai-codex
```

- 이어서 `/reload-plugins` → `/codex:setup` 이 뜨면 안내대로 `!codex login` (ChatGPT 계정).
- 이제 `claude` 안에서 `/codex:review` · `/codex:adversarial-review` 로 GPT 검수를 바로 부를 수 있다.
- `agkun-hub/.claude/skills/` 의 스킬 33종(`/shorts-v5`, `/lowpoly`, `/yt-script`, `/ig-reel`, `/claude-youtube`, `/javascript-animation` …)과
  안전 훅(`.claude/hooks/check_agkun_safety.py`)은 저장소에 들어 있어 `agkun-hub` 에서 `claude` 를 열면 그대로 쓸 수 있다.

## 렌더러 바로 돌리는 법 (또롱이 만든 공용 렌더러)

`renderers/` 폴더의 두 렌더러는 **JSON 계획서 하나면 MP4 + 검수 시트 + 기계 검증**이 나온다. (자세히: `renderers/README.md`)

```powershell
cd $HOME\agkun-hub

# AGKUN 쇼츠 v5 (1080×1920 · 30fps · H.264 High · AAC 192k · -14 LUFS)
python renderers\render_agkun_v5.py --plan renderers\schemas\agkun-v5-plan.example.json --out jobs\out\test-agkun.mp4

# Lowpoly Town 쇼츠 (EP.18 구조 고정)
python renderers\render_lowpoly.py  --plan renderers\schemas\lowpoly-plan.example.json  --out jobs\out\test-lowpoly.mp4
```

- 폰트는 자동이다: 계획서에 폰트가 없거나 이 PC에 없으면 `pc-setup/pc2-dev/fonts/NotoSansKR-VF.ttf`(v5) ·
  `InterBlack.ttf`(Lowpoly) 를 쓴다. 직접 지정: `--font C:\...\NotoSansKR-VF.ttf`
- 결과: `--out` MP4 와 같은 폴더의 `qc\sheet.jpg`(눈 검수 시트) · `qc\verify.json`(`ok`·`critical_ok`).
- 계획서 안 상대경로는 `base_dir` 기준(저장소 루트 권장). 예시 계획서의 `work/...` 경로는 이 PC에 없으므로
  실제 작업에선 계획서의 `audio`·`asset_dirs` 를 `jobs/assets/<id>/` 로 바꿔 쓴다.
- 안전 차단: 화면 문구에 실명·홍보 문구(`AGKUN`·`발매`·`https`·`구독` 등)가 있으면 MP4 를 만들기 전에 exit 2로 멈춘다.

## 자동 작업 워커 (3분마다)

`setup-dev.ps1` 이 등록하는 작업: **`AGKUN-Hub-Worker`** (로그인 시 + 3분마다 반복)
→ `%USERPROFILE%\agkun-hub\pc-setup\pc2-dev\watch-agkun-hub.ps1 -Once`

```
3분마다 (전역 락 jobs/work/.worker.lock — 한 번에 한 인스턴스만)
  1. git pull --rebase  (agkun-hub)
  2. jobs/pending/*.json 을 이름순으로: pending → running (원자적 이동) → 엄격 검증 → 실행
       허용 type 2종만 (화이트리스트):
         render_agkun_v5 : renderers/render_agkun_v5.py --plan jobs/assets/<asset_id>/plan.json --out jobs/out/<id>.mp4 --qc-dir jobs/out/<id>.qc
         render_lowpoly  : renderers/render_lowpoly.py  --plan jobs/assets/<asset_id>/plan.json --out jobs/out/<id>.mp4 --qc-dir jobs/out/<id>.qc
       그 외 type·허용 밖 필드·경로 탈출(..)·외부 URL 은 실행하지 않고 status: rejected
       (claude_task 자동 실행은 없음 — claude -p 가 필요하면 대표 승인 뒤 사람이 직접 실행)
  3. running → done 으로 옮기고 jobs/done/<id>.result.json(해시·검증 요약) + 출력물을
     git add / commit / push   (실패하면 pull --rebase 후 3회 재시도)
```

**보안 규칙 (2026-12-18 GPT 부장 검수 반영 — 지시서 JSON 에 넣을 수 있는 것)**
- 허용 필드: `id` · `type` · `asset_id` · `timeout_min`(1~120) · `output`(`jobs/out/<이름>.mp4`만) · `output_profile`(`default`) · `note`
- 경로·명령·인자·URL 필드(`plan_file` · `extra_args` · `downloads` · `command` 등)는 **없다**. 넣으면 `rejected`.
- 계획서는 `jobs/assets/<asset_id>/plan.json` 고정 위치에서만 읽고, 계획서 안 경로가 저장소 밖이면 `rejected`.
- `job_id` = `^[a-zA-Z0-9_-]{4,64}$` (파일명과 일치해야 함) · `asset_id` = `^[a-zA-Z0-9_-]{1,48}$`
- `Invoke-Expression` 미사용 · 실행 파일·계획서·지시서 SHA-256 과 `head_commit` 을 결과 JSON·로그에 기록.

- 지시서 형식·예시: **`jobs/README.md`** · `jobs/examples/` (예시는 `id`·`type`·`asset_id`·`timeout_min`·`output` 만)
- 결과 확인: `jobs/done/<id>.result.json`(`status`·`verify_ok`·`stdout_tail`), `jobs/out/<id>.qc/sheet.jpg`
- 로그: `%USERPROFILE%\agkun-hub\pc-setup\pc2-dev\logs\worker.log`
- 수동 1회: `powershell -NoProfile -ExecutionPolicy Bypass -File "$HOME\agkun-hub\pc-setup\pc2-dev\watch-agkun-hub.ps1" -Once`
- 끄기: `Unregister-ScheduledTask -TaskName 'AGKUN-Hub-Worker' -Confirm:$false`

## 문제 해결

| 증상 | 해결 |
| --- | --- |
| `claude : 명령을 찾을 수 없음` | 새 PowerShell 창을 연다 (PATH 반영) · 안 되면 `npm install -g @anthropic-ai/claude-code` 다시 실행 |
| `git pull` 이 인증 오류 | `gh auth login --web` → `gh auth setup-git` 다시 실행 |
| 렌더러가 폰트를 못 찾음 | `--font "$HOME\agkun-hub\pc-setup\pc2-dev\fonts\NotoSansKR-VF.ttf"` 를 붙여 실행 |
| workers 작업이 안 돎 | `Get-ScheduledTask -TaskName 'AGKUN-Hub-Worker'` 로 상태 확인 → `Start-ScheduledTask -TaskName 'AGKUN-Hub-Worker'` 로 즉시 실행 |
| git push 실패 | 로그 `worker.log` 확인 · `gh auth status` 확인 (토큰 만료 시 `gh auth login --web`) |
| 예약 작업 등록 실패 | `setup-dev.ps1` 이 시작프로그램(`AGKUN-Hub-Worker.lnk`)에 대신 등록한다 |

## 옵션

- `setup-dev.ps1 -NoTask` : 워커 예약 작업 등록 안 함
- `setup-dev.ps1 -SkipWinget` : 프로그램 설치 건너뛰기
- `setup-dev.ps1 -RepoDir 'D:\agkun-hub'` : 저장소 복제 위치 변경
