# Codex로 게임 스튜디오 사용하기

이 저장소에서 Codex와 Claude Code는 같은 `project.yaml`, 게임 기획서,
엔진 자료와 검증 스크립트를 사용합니다. Codex만 설치해도 됩니다.
다른 프로젝트에 영향을 주는 전역 설치 단계는 없습니다.

## 시작하기

Git, Bash, Python 3, [Codex CLI](https://developers.openai.com/codex/cli/)가 필요합니다.
Windows에서는 WSL 터미널에서 실행하는 방법을 권장합니다.
이미 작업 사본이 있으면 `AGENTS.md`와 `project.yaml`이 있는 폴더에서
`codex`만 실행하세요. 새로 내려받으려면 아래 명령을 실행합니다.

```bash
git clone https://github.com/siloyuki/codex-game-studios.git my-game
cd my-game
codex
```

게임을 별도 저장소에서 개발하려면 푸시 전에 `git remote -v`로 `origin`이
가리키는 곳을 확인합니다. 복제 직후의 `origin`은 이 템플릿 저장소입니다.

**새 세션의 Codex 대화창**에 아래 예시 중 한 줄을 입력합니다. 터미널 셸에
직접 입력하면 `$` 뒤의 이름이 환경변수로 해석됩니다.

| 하고 싶은 일 | Codex에 입력할 내용 |
| --- | --- |
| 처음부터 안내받기 | `$start` |
| 게임 아이디어 찾기 | `$brainstorm 조용한 바닷가에서 벌어지는 퍼즐` |
| 브라우저 게임 만들기 | `$prototype 노을이 질 때만 희귀 물고기가 나오는 낚시 게임` |
| 기존 게임을 복사해 작업하기 | `$prototype --from ./my-game/index.html` |
| 다음 작업 확인하기 | `$next-step` |
| 적용 중인 설정 확인하기 | `$project-settings modes.rigor` |
| 웹 또는 게임 엔진 설정하기 | `$setup-engine web` 또는 `$setup-engine godot 4.7` |
| QA 팀에 테스트 계획 요청하기 | `$team-qa feature: 낚시` |

원하는 게임을 한국어로 바로 설명해도 됩니다. 새 프로젝트에서 `$prototype`은
장르에 맞는 질문을 하고 기획안을 보여 줍니다. 기본 협업 모드에서는 제작을
승인한 뒤 `design/game-brief.md`와 `prototypes/<이름>/`에 결과를 작성합니다.
브라우저 게임은 그 안의 `index.html`을 열어 플레이할 수 있습니다.
커밋과 태그는 별도로 동의한 경우에만 만듭니다.

## 스킬과 역할

원본 문서에서 `/prototype`처럼 적힌 스튜디오 명령은 Codex에서
`$prototype`으로 입력합니다. `/skills`와 `/hooks`는 Codex CLI 자체의 명령입니다.
[전체 워크플로 목록](../.claude/docs/skills-reference.md)에서 이름을 확인할 수 있습니다.

- `/skills` 또는 `$`로 워크플로 75개와 이전 이름 3개를 찾습니다.
  `$help`는 `$next-step`, `$settings`는 `$project-settings`,
  `$changelog`는 `$write-changelog`로 연결됩니다.
- 원본에서 직접 실행하도록 지정한 `$dev-story`, `$story-done`, `$day-one-patch`,
  `$hotfix`, `$launch-checklist`와 이전 이름 3개는 명시적으로 선택합니다.
- 전문 역할 49개와 명령 규칙을 쓰려면 이 프로젝트의 내용을 검토하고 Codex에서
  프로젝트를 신뢰해야 합니다. 팀 작업은 설정된 `team.size`와 `review_mode`를 따릅니다.
  특정 역할이 필요하면 “`qa-lead`와 `game-designer` 역할을 각각 사용해 게임의
  첫 1분을 검토해 줘”처럼 요청합니다. 하위 에이전트를 쓸 수 없으면 해당 역할의
  문서를 직접 읽고, 독립 검토를 하지 못한 부분을 따로 표시합니다.

## 선택 사항인 로컬 훅

CLI에서 `/hooks`를 열어 [훅 정의](../.codex/hooks.json)와
[실행 코드](../tools/codex/hooks.py)를 검토하고 원하는 항목을 신뢰합니다.
신뢰하기 전에는 훅이 실행되지 않습니다. 세션 시작 훅은 다음 세션에서 확인합니다.

| 이벤트 | 하는 일 |
| --- | --- |
| `SessionStart` | 프로젝트 설정, 이전 작업 기록, 누락된 문서 확인 |
| `PreToolUse` | 셸의 커밋·푸시 검사, 패치의 보호 파일 및 레지스트리 확인 |
| `PostToolUse` | 적용된 패치의 작성 규칙, 에셋 JSON과 스킬 변경 확인 |
| `PreCompact`, `Stop` | 문맥 압축 및 세션 기록 관리 |
| `SubagentStart`, `SubagentStop` | 역할별 실행과 종료 기록 |

셸을 통해 파일을 직접 변경하면 패치 검사를 거치지 않습니다. 큰 문서의 읽기
범위와 하위 에이전트가 약속한 산출물은 [프로젝트 지침](../AGENTS.md)에 따라
확인합니다. Claude Code의 상태 표시줄, 알림, 모델 지정, 자동 워크트리 격리 및
전체 권한 목록은 Codex에 그대로 적용되지 않습니다. Codex의 모델과 권한 설정이
유지됩니다. 대화에 붙여 넣은 이미지의 원본을 보관하려면 프로젝트의
`references/`에 두면 됩니다.

## 실행 환경과 문제 해결

- **스킬이 보이지 않을 때** `.agents/`, `.codex/`, `.claude/`가 모두 있는지 확인하고
  최상위 폴더에서 새 세션을 엽니다. 다른 저장소에서 이 기능을 쓰려면 원본
  도구 및 템플릿까지 포함된 이 작업 사본을 사용합니다.
- **브라우저 실행 권한**이 제한된 Codex `:workspace` 환경에서는 Chromium이
  `Operation not permitted`로 종료될 수 있습니다. 이때는 해당 검사 명령에 한해
  실행을 승인하거나, 브라우저를 실행할 수 있는 WSL 터미널에서 같은 명령을 실행합니다.
  실행할 수 없는 항목은 `NOT ASSESSED`로 표시합니다. 샌드박스 설정은 유지합니다.
- **웹 프로젝트로 확장**하려면 Node.js와 npm이 필요합니다. `$setup-engine web`에서
  사용하는 버전은 `bash .claude/scripts/web-scaffold.sh --dry-run`으로 확인합니다.

### 브라우저 준비

브라우저 자동 검사에는 Chrome, Chromium, Edge 또는 Playwright의 Chromium
headless shell이 필요합니다. WSL에서는 리눅스용 브라우저를 사용합니다.
`bash .claude/scripts/page-shot.sh --which`로 선택된 실행 파일을 확인합니다.
다른 경로를 사용하려면 `PAGE_SHOT_BROWSER` 환경변수를 지정합니다.

브라우저나 공유 라이브러리가 없고 Node.js와 npm을 사용할 수 있다면
[Playwright 설치 방법](https://playwright.dev/docs/browsers#install-system-dependencies)에 따라
아래 명령으로 준비할 수 있습니다. 패키지를 내려받고 시스템 의존성을 설치하므로
관리자 권한이 필요할 수 있습니다. 이 명령은 자동으로 실행되지 않습니다.

```bash
npx playwright install --with-deps --only-shell chromium
```

**시스템 패키지를 설치할 수 없는 Ubuntu 24.04 환경**에서 이미
`chrome-headless-shell`이 있으면 `ldd "$(bash .claude/scripts/page-shot.sh --which)" | grep 'not found'`로
누락된 라이브러리를 확인합니다. 예를 들어 `libnspr4.so`, `libnss3.so`,
`libnssutil3.so`, `libasound.so.2`가 없으면 프로젝트 최상위 폴더에서 아래처럼 준비합니다.
APT 패키지 목록이 오래되어 다운로드에 실패하면 패키지 목록을 갱신한 뒤 다시 시도합니다.

```bash
(
  set -e
  mkdir -p .scratch/browser-libs
  work=$(mktemp -d .scratch/browser-packages.XXXXXX)
  (
    cd "$work"
    apt-get download libnspr4 libnss3 libasound2t64
    for package in *.deb; do dpkg-deb -x "$package" unpacked; done
  )
  cp -a "$work"/unpacked/usr/lib/*-linux-gnu/. .scratch/browser-libs/
)
```

라이브러리 누락으로 헤드리스 셸 실행이 실패할 때만 `.scratch/browser-libs/`를
사용합니다. 자동 화면 검사와 새 웹 프로젝트의 Playwright 검사에 적용됩니다.
이 폴더는 Git에 포함되지 않으므로 새 작업 사본에서는 다시 준비해야 합니다.

### 업데이트 및 검증

게임을 시작할 때마다 실행할 필요는 없습니다.

```bash
# 원본 스킬·역할의 메타데이터나 사전 조회 명령을 변경한 뒤에만 실행
python3 tools/codex/sync.py

# 생성된 파일이 원본과 일치하는지 읽기 전용으로 확인
python3 tools/codex/sync.py --check

# Python 3.11 이상에서 임시 프로젝트로 검사
python3 -m unittest discover -s studio-tests/codex -v
```

검사에는 모델 호출이 필요 없습니다. Codex CLI나 브라우저 또는 필수 라이브러리가
없으면 해당 검사를 건너뛰므로 결과의 `skipped` 항목도 확인합니다. 원본 절차는 `.claude/skills/`,
역할은 `.claude/agents/`에서 수정합니다. 생성기가 관리하지 않는 사용자 파일과
더 이상 쓰이지 않는 파일은 자동으로 삭제하지 않습니다.

[Codex 스킬](https://developers.openai.com/codex/skills/) ·
[하위 에이전트](https://developers.openai.com/codex/subagents/) ·
[훅과 신뢰 설정](https://developers.openai.com/codex/hooks/)
