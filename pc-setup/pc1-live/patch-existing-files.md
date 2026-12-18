# 기존 파일 최소 수정안 (pc-setup/pc1-live)

## 1) setup-live.ps1 — `$files` 배열 (172행)

동시 송출 파일도 같이 받아 두기만 합니다. 바로가기·키 입력은 `setup-simulcast.ps1`이 맡습니다.

```powershell
$files = @('start-24h-stream.bat', 'stop-live.bat', 'sync-live-config.ps1', 'playlist.txt',
           'start-24h-stream-simulcast.bat', 'README-simulcast.md',
           'assets/v5-lofi-studio-loop-1080p.mp4', 'assets/agkun-lofi-ballad-playlist-1h.m4a')
```

요약 출력(276행 아래)에 한 줄 추가(선택):

```powershell
Write-Host '  * 치지직·트위치 동시 송출: setup-simulcast.ps1 (README-simulcast.md 참고)'
```

## 2) sync-live-config.ps1 — 재시작 키 목록 (112행)

동시 송출 설정을 `playlist.txt`에서 바꿨을 때도 FFmpeg를 재시작해 반영하도록 키만 추가합니다.

```powershell
$restartKeys = @('video', 'audio', 'max_seconds', 'fps', 'video_bitrate', 'audio_bitrate',
                 'simulcast_targets', 'simulcast_recovery', 'chzzk_url', 'twitch_url')
```

**일부러 넣지 않은 것: bat 파일 자동 갱신.**
cmd는 실행 중인 bat 파일을 줄 단위로 다시 읽기 때문에, 송출 중에 `start-24h-stream*.bat`을 덮어쓰면 엉뚱한 줄부터 실행될 수 있습니다. bat 갱신은 송출을 멈춘 상태에서 `setup-simulcast.ps1`(또는 `setup-live.ps1`)을 다시 실행하는 방식으로 하세요.

## 3) README.md — 링크 추가

```markdown
## 확장: 치지직·트위치 동시 송출 (선택)

유튜브 송출은 그대로 두고, 원할 때만 유튜브 + 치지직 + 트위치에 함께 보냅니다.
→ [README-simulcast.md](./README-simulcast.md)

    irm https://raw.githubusercontent.com/kddo32453245-source/kddo32453245-source.github.io/main/pc-setup/pc1-live/setup-simulcast.ps1 -UseBasicParsing | iex
```

## 4) (권장 버그 수정) start-24h-stream.bat — 설정을 재연결 때마다 다시 읽기

지금 bat은 `playlist.txt`를 **시작할 때 한 번만** 읽고, `:loop`(96행)는 그 아래에 있습니다.
그래서 3분 동기화가 FFmpeg를 재시작해도 **예전 값으로 다시 연결**됩니다(새 영상·비트레이트가 창을 다시 열어야 반영됨).

수정: 96행 `:loop` 한 줄을 지우고, 15행 `set "VIDEO=..."` 바로 위로 옮깁니다.

```bat
rem ============================================================
...
:loop
set "VIDEO=assets\v5-lofi-studio-loop-1080p.mp4"
set "AUDIO=assets\agkun-lofi-ballad-playlist-1h.m4a"
...
```

- 키·FFmpeg 경로 확인도 매번 다시 하지만, 키가 이미 있으면 묻지 않으므로 동작은 같습니다.
- 동시 송출 bat은 처음부터 이 방식(`:load_config`를 루프마다 호출)으로 만들었습니다.
- 이 수정은 **송출을 멈춘 상태에서** 파일을 바꾸세요(위 2번 이유).

## 저장 형식

- `.bat`: UTF-8(BOM 없음) + **CRLF** 줄바꿈 (LF만 있으면 `goto`/`call :label`이 오동작할 수 있음). 저장소에 `.gitattributes`로 `*.bat text eol=crlf`를 두면 안전합니다.
- `.ps1`: 기존 파일과 같은 형식(UTF-8). `irm | iex`로 실행하면 문제없고, 로컬에서 `-File`로 실행할 때 한글이 깨지면 UTF-8 **BOM 있음**으로 저장하세요.
